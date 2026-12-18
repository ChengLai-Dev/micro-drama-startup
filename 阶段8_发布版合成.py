# -*- coding: utf-8 -*-
# 阶段8 发布版合成（通用：读 EDL + 分析\ASS样式.json 的 release/bgm + 中间产物\O字幕定位.json / O台词行.json）
#   去原字幕母带 + 单轨 ASS（N 解说 + O 原声台词）+ BGM（按配置铺乐/停乐）+ 封装 x264
# 用法: python 阶段8_发布版合成.py --drama-dir 工作区\<剧名> [--clean ...] [--out ...] [--skip-mux]
#      未传 --out 时自动版本化为 中间产物\发布版_无字幕_成品_V{N}.mp4（不覆盖旧版本）；--clean 默认取 发布版_去字幕_视频_V{N} 最大版本
# 口径: N/O 全片单轨 ASS；O 台词显示区间两种模式：
#   frame_ranges（默认，新剧）：中间产物\O字幕定位.json 给出每条字幕的源帧区间 [start,end]；
#   detect_runs（旧剧兼容）：clean 母带 vs 原片帧差找 O 段可见字幕区间 + 中间产物\O台词行.json 语义断行；
# BGM 开停/电平：分析\ASS样式.json bgm.stop_o_ids 为空 = 全片开启；非空 = 仅列出的高潮 O 段（且原片自带 BGM）停乐，其余开启。
import argparse
import json
import math
import os
import re
import subprocess
import sys
import wave

import cv2
import numpy as np
from PIL import ImageFont

REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
if os.path.join(REPO_ROOT, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(REPO_ROOT, "tools"))
from 剧配置 import (resolve_drama_dir, load_profile, find_repo_root,
                    resolve_drama_path, resolve_cli_out, next_versioned_path,
                    latest_versioned_master, resolve_fps, resolve_source_path)  # noqa: E402

try:
    REPO_ROOT = find_repo_root()
except SystemExit:
    pass

SR = 48000


def tc(t):
    if t < 0:
        t = 0
    cs = int(round(t * 100))
    return "%d:%02d:%02d.%02d" % (cs // 360000, (cs // 6000) % 60, (cs // 100) % 60, cs % 100)


def load_style(drama_dir):
    p = os.path.join(drama_dir, "分析", "ASS样式.json")
    if not os.path.isfile(p):
        raise SystemExit("[阶段8] 缺少该剧字幕/发布配置 %s（需含 release 与 bgm 段）" % p)
    cfg = json.load(open(p, encoding="utf-8"))
    if not isinstance(cfg.get("release"), dict):
        raise SystemExit("[阶段8] %s 缺 release 段" % p)
    return cfg["release"], cfg.get("bgm") or {}


def ass_head(st, width, height):
    return """[Script Info]
ScriptType: v4.00+
PlayResX: %d
PlayResY: %d
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,%s,%s,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,0,2,60,60,%s,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" % (width, height, st.get("font_name", "Microsoft YaHei"), st["ass_fs"], st["margin_v"])


def split_n_text(text, font, max_w, keep_space):
    parts = []
    for tok in text.split():
        if font.getlength(tok) <= max_w:
            parts.append(tok)
        else:
            cur = ""
            for ch in tok:
                if cur and font.getlength(cur + ch) > max_w:
                    parts.append(cur)
                    cur = ch
                else:
                    cur += ch
            if cur:
                parts.append(cur)
    lines, cur = [], ""
    for tok in parts:
        cand = tok if not cur else (cur + (" " if keep_space else "") + tok)
        if cur and font.getlength(cand) > max_w:
            lines.append(cur)
            cur = tok
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines or [""]


def split_o_text_plain(text, font, max_w):
    """旧 frame_ranges 模式：无标点语义、按实测宽逐字折行（不保留空格）。"""
    if font.getlength(text) <= max_w:
        return [text]
    parts, cur = [], ""
    for ch in text:
        if cur and font.getlength(cur + ch) > max_w:
            parts.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        parts.append(cur)
    return parts


def split_o_text_semantic(text, font, max_w):
    """detect_runs 模式的语义断行：优先在标点/空格处折行。"""
    s = text.strip()
    lines, cur = [], ""
    for ch in s:
        cand = (cur + ch).strip()
        if cur.strip() and font.getlength(cand) > max_w:
            if ch in "，。；！？、…":
                cur = cur + ch
                lines.append(cur.strip())
                cur = ""
            else:
                lines.append(cur.strip())
                cur = "" if ch == " " else ch
        else:
            cur = cur + ch
    if cur.strip():
        lines.append(cur.strip())
    return [x for x in lines if x]


def _o_cmp(s):
    return re.sub(r"[\s，。；！？、…]", "", s or "")


def source_path_for(profile, ep):
    p = profile["sources"].get(ep)
    if p and os.path.isfile(p):
        return p
    return resolve_source_path(os.path.join(profile["drama_dir"], "原片"),
                               profile["source_pattern"], ep)


def detect_o_runs(edl, clean_path, profile, det):
    """旧 detect_runs 模式：clean 母带 vs 原片同帧字幕带差异，找 O 段原片字幕可见区间 [rel_start,rel_end)。

    检测不到可见字幕时只接受 EDL 里的 entry_audit/exit_audit 显式帧号；
    两者都没有就报错——不再静默兜底成「整段上字幕」（那会产出错误成片）。
    """
    if not clean_path:
        raise SystemExit("[阶段8] detect_runs 模式需要 clean 母带（--clean）")
    y0, y1 = int(det.get("band_y0", 0)), int(det.get("band_y1", 0))
    if y1 <= y0:
        raise SystemExit("[阶段8] release.o_detect 缺 band_y0/band_y1（或 band_y1<=band_y0）：%s" % det)
    wt = int(det.get("white_thresh", 185))
    sm = int(det.get("sat_max", 60))
    dmin = int(det.get("diff_min", 22))
    min_px = int(det.get("min_px", 120))
    min_run = int(det.get("min_run_frames", 3))
    cache, out = {}, {}
    cap_clean = cv2.VideoCapture(clean_path)
    if not cap_clean.isOpened():
        raise SystemExit("[阶段8] clean 母带打不开: %s" % clean_path)
    for s in edl["segments"]:
        if s["type"] != "O":
            continue
        ep = int(s["source"]["ep"])
        S, E, F = int(s["source"]["start_frame"]), int(s["source"]["end_frame_excl"]), int(s["frames"])
        src = source_path_for(profile, ep)
        if ep not in cache:
            cap = cv2.VideoCapture(src)
            if not cap.isOpened():
                raise SystemExit("[阶段8] 原片打不开: %s" % src)
            cache[ep] = cap
        cap_src = cache[ep]
        cnt = [0] * F
        cap_clean.set(cv2.CAP_PROP_POS_FRAMES, int(s["out_start_frame"]))
        cap_src.set(cv2.CAP_PROP_POS_FRAMES, S)
        read_fail = 0
        for k in range(F):
            ok1, cf = cap_clean.read()
            ok2, sf = cap_src.read()
            if not (ok1 and ok2):
                read_fail += 1
                continue
            band_c = cf[y0:y1]
            band_s = sf[y0:y1]
            diff = np.abs(band_c.astype(np.int16) - band_s.astype(np.int16)).max(axis=2)
            mn = band_s.min(axis=2)
            mx = band_s.max(axis=2)
            white = (mn > wt) & ((mx - mn) < sm)
            sub = white & (diff > dmin)
            cnt[k] = int(sub.sum())
        if read_fail == F:
            raise SystemExit("[阶段8] %s 逐帧读取全部失败（clean=%s / 原片=%s，起始帧 %d/%d）"
                             % (s["id"], clean_path, src, int(s["out_start_frame"]), S))
        vis = [c >= min_px for c in cnt]
        for k in range(1, F - 1):
            if not vis[k] and vis[k - 1] and vis[k + 1]:
                vis[k] = True
        runs = []
        k = 0
        while k < F:
            if vis[k]:
                a = k
                while k < F and vis[k]:
                    k += 1
                if k - a >= min_run:
                    runs.append([a, k])
            else:
                k += 1
        runs_source = "detect"
        if not runs:
            ea = s.get("entry_audit", {}) or {}
            xa = s.get("exit_audit", {}) or {}
            sf = ea.get("subtitle_frame")
            ef = xa.get("subtitle_off_frame", xa.get("subtitle_last_frame"))
            if sf is not None and ef is not None:
                a = max(0, int(sf) - S)
                b = min(F, int(ef) - S + 1)
                if b > a:
                    runs = [[a, b]]
                    runs_source = "audit"
        if not runs:
            raise SystemExit(
                "[阶段8] %s 检测不到可见字幕区间，且 EDL 无 entry_audit/exit_audit 帧号可回退。\n"
                "  请复核 release.o_detect 标定（band_y0/band_y1/white_thresh/min_px）或改用 frame_ranges 模式。"
                % s["id"])
        out[s["id"]] = {"ep": ep, "src": [S, E], "out_start": int(s["out_start_frame"]), "frames": F,
                        "runs": runs, "runs_source": runs_source,
                        "visible_frame_counts": cnt, "text": s["text"]}
    for c in cache.values():
        c.release()
    cap_clean.release()
    return out


def load_o_data(drama_dir, st):
    mode = st.get("o_mode", "frame_ranges")
    if mode == "frame_ranges":
        rel = st.get("o_subtitles_file", "中间产物/O字幕定位.json")
        p = rel if os.path.isabs(rel) else os.path.join(drama_dir, rel)
        if not os.path.isfile(p):
            raise SystemExit("[阶段8] O 字幕定位数据不存在: %s（frame_ranges 模式需该文件，可用阶段4/字幕检测产出）" % p)
        data = json.load(open(p, encoding="utf-8"))
        subs = data.get("subtitles", data) if isinstance(data, dict) else {}
        return mode, subs, None
    if mode == "detect_runs":
        rel = st.get("o_lines_file", "中间产物/O台词行.json")
        p = rel if os.path.isabs(rel) else os.path.join(drama_dir, rel)
        lines = {}
        if os.path.isfile(p):
            data = json.load(open(p, encoding="utf-8"))
            lines = data.get("lines", data) if isinstance(data, dict) else {}
        return mode, {}, lines
    raise SystemExit("[阶段8] 未知 o_mode: %s" % mode)


def build_release_ass(edl, st, drama_dir, tmp_dir, fps, width, height, clean_path, profile):
    font_path = os.path.join(drama_dir, st["font_file"])
    if not os.path.isfile(font_path):
        raise SystemExit("[阶段8] 字体文件不存在: %s" % font_path)
    font = ImageFont.truetype(font_path, int(st["font_px"]))
    max_w = float(st["max_w"])
    keep_space = bool(st.get("keep_space", False))
    mode, o_subs, o_lines = load_o_data(drama_dir, st)
    events, o_events = [], []
    # N 事件
    for s in edl["segments"]:
        if s["type"] != "N":
            continue
        t0 = s["out_start_frame"] / fps
        seg_end = t0 + s["frames"] / fps
        start = t0 + float(st["ass_start_offset_s"])
        end = min(seg_end - float(st.get("ass_end_safe_s", 0.02)),
                  t0 + float(st["tts_lead_s"]) + float(s["trim_s"]) + float(st["ass_tail_pad_s"]))
        if end <= start:
            print("[阶段8] 警告：%s 字幕时长非正（start=%.3f end=%.3f），已夹到 0.02s；请复核 EDL 与 ASS样式 时序参数"
                  % (s["id"], start, end), flush=True)
            end = start + 0.02
        parts = split_n_text(s["text"], font, max_w, keep_space)
        weights = [max(1, len(p.replace(" ", ""))) for p in parts]
        tot = sum(weights)
        acc = 0
        ndp = int(st.get("n_round_dp", 2))
        for part, w in zip(parts, weights):
            ps = start + (end - start) * acc / tot
            acc += w
            pe = start + (end - start) * acc / tot
            events.append({"id": s["id"], "kind": "N", "start": round(ps, ndp), "end": round(pe, ndp), "text": part})

    o_runs = None
    if mode == "frame_ranges":
        # 新剧：O字幕定位.json 给每条字幕源帧区间 [start,end]（绝对源帧，含端点）
        for s in edl["segments"]:
            if s["type"] != "O":
                continue
            S, E = int(s["source"]["start_frame"]), int(s["source"]["end_frame_excl"])
            out0 = int(s["out_start_frame"])
            lines = o_subs.get(s["id"]) if isinstance(o_subs, dict) else None
            if not lines:
                raise SystemExit(
                    "[阶段8] O 字幕定位数据里没有 %s 的字幕条目（frame_ranges 模式每段 O 都要有 [text,start,end]）"
                    % s["id"])
            for item in lines:
                if not isinstance(item, (list, tuple)) or len(item) < 3:
                    raise SystemExit("[阶段8] %s 字幕条目格式应为 [text,start,end]，收到: %r" % (s["id"], item))
                text, a, b = str(item[0]), int(item[1]), int(item[2])
                if a > b:
                    raise SystemExit("[阶段8] %s 字幕帧区间首尾颠倒 [%d,%d]" % (s["id"], a, b))
                if a < S or b >= E:
                    raise SystemExit("%s subtitle frames [%d,%d] out of O range [%d,%d)" % (s["id"], a, b, S, E))
                parts = split_o_text_plain(text, font, max_w)
                t_a = (out0 + (a - S)) / fps
                t_b = (out0 + (b + 1 - S)) / fps
                wsum = sum(max(1, len(p)) for p in parts)
                acc = 0
                for p in parts:
                    w = max(1, len(p))
                    ps = t_a + (t_b - t_a) * acc / wsum
                    acc += w
                    pe = t_a + (t_b - t_a) * acc / wsum
                    ev = {"id": s["id"], "kind": "O", "start": round(ps, 3), "end": round(pe, 3), "text": p}
                    events.append(ev)
                    o_events.append(ev)
    else:
        # 旧剧兼容：detect_runs + 语义断行
        det = st.get("o_detect") or {}
        o_runs = detect_o_runs(edl, clean_path, profile, det)
        for s in edl["segments"]:
            if s["type"] != "O":
                continue
            info = o_runs[s["id"]]
            runs = info["runs"]
            lines = o_lines.get(s["id"]) if isinstance(o_lines, dict) else None
            if not lines or _o_cmp("".join(lines)) != _o_cmp(s["text"]):
                lines = split_o_text_semantic(s["text"], font, max_w)
            for ln in lines:
                if font.getlength(ln) > max_w:
                    lines = sum([split_o_text_semantic(x, font, max_w) for x in lines], [])
                    break
            vis_total = sum((b - a) / fps for a, b in runs)
            wts = [max(1, len(x.replace(" ", ""))) for x in lines]
            tw = sum(wts)

            def map_vis(vt):
                acc = 0.0
                for a, b in runs:
                    dur = (b - a) / fps
                    if vt <= acc + dur + 1e-9:
                        return (s["out_start_frame"] + a) / fps + max(0.0, vt - acc)
                    acc += dur
                return (s["out_start_frame"] + runs[-1][1]) / fps
            cur = 0.0
            for ln, w in zip(lines, wts):
                dur = vis_total * w / tw
                ps = map_vis(cur)
                cur += dur
                pe = map_vis(min(cur, vis_total))
                if pe <= ps + 0.01:
                    pe = ps + 0.01
                ev = {"id": s["id"], "kind": "O", "start": round(ps, 2), "end": round(pe, 2), "text": ln}
                events.append(ev)
                o_events.append(ev)

    events.sort(key=lambda x: (x["start"], x["kind"]))
    overlaps = []
    for a, b in zip(events[:-1], events[1:]):
        if b["start"] < a["end"] - 0.011:
            overlaps.append([a, b])
    # ASS 文本先返回给调用方，等重叠/超宽/空格校验通过后再落盘，避免留下与任何成片都不对应的 sub_release.ass
    ass_body = ass_head(st, width, height) + "".join(
        "Dialogue: 0,%s,%s,Default,,0,0,0,,%s\n" % (tc(e["start"]), tc(e["end"]), e["text"]) for e in events)
    return events, o_events, overlaps, o_runs, ass_body


def read_wav(path):
    w = wave.open(path, "rb")
    ch, sr, n = w.getnchannels(), w.getframerate(), w.getnframes()
    raw = np.frombuffer(w.readframes(n), dtype=np.int16).copy()
    w.close()
    return raw.reshape(-1, ch), sr


def write_wav(path, x_i16, sr=48000):
    w = wave.open(path, "wb")
    w.setnchannels(x_i16.shape[1])
    w.setsampwidth(2)
    w.setframerate(sr)
    w.writeframes(x_i16.astype(np.int16).tobytes())
    w.close()


def decode_bgm(path):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"],
                       capture_output=True)
    if r.returncode != 0:
        raise RuntimeError("bgm decode fail: " + path)
    return np.frombuffer(r.stdout, dtype=np.float32).reshape(-1, 2).copy()


def rms_db(x):
    x = x.astype(np.float64).reshape(-1)
    if len(x) == 0:
        return -120.0
    return 20.0 * math.log10(float(np.sqrt(np.mean(x * x))) + 1e-12)


def _active_gain(main, target_rms):
    mono = main.mean(axis=1)
    frame = SR // 2
    nfr = len(mono) // frame
    if nfr > 0:
        fr_db = np.array([rms_db(mono[k * frame:(k + 1) * frame]) for k in range(nfr)])
        active_mask = fr_db > -45.0
        active_audio = np.concatenate([main[k * frame:(k + 1) * frame] for k in range(nfr) if active_mask[k]],
                                      axis=0) if active_mask.any() else main
    else:
        active_audio = main
    src_active_db = rms_db(active_audio)
    gain_db = target_rms - src_active_db
    return gain_db, 10.0 ** (gain_db / 20.0), src_active_db


def mix_bgm(edl, bed_wav, bgm_path, mix_wav, stem_wav, report_json, fps, bgm_cfg):
    bed, sr = read_wav(bed_wav)
    if sr != SR:
        raise RuntimeError("bed sr != 48000")
    total = int(round(int(edl["total_frames"]) * SR / fps))
    if len(bed) != total:
        raise RuntimeError("bed samples %d != %d" % (len(bed), total))
    end_t = int(edl["total_frames"]) / fps
    bgm_start = float(bgm_cfg.get("start_offset_s", 0.0))
    target_rms = float(bgm_cfg.get("target_rms_dbfs", -28.0))
    stop_ids = list(bgm_cfg.get("stop_o_ids") or [])
    fade_in = float(bgm_cfg.get("fade_in_s", 0.5))
    fade_out = float(bgm_cfg.get("fade_out_s", 0.3))
    stop_edge = float(bgm_cfg.get("stop_edge_fade_s", 0.5))
    src = decode_bgm(bgm_path)
    o_segs = [s for s in edl["segments"] if s["type"] == "O"]
    o_final = o_segs[-1] if o_segs else None

    if len(stop_ids) > 1:
        raise SystemExit("[阶段8] bgm.stop_o_ids 目前只支持单个停乐 O 段，收到 %s；多段停乐需先扩展混音逻辑" % stop_ids)
    if not stop_ids:
        # 全片 BGM 开启（旧 囤货 模式）
        ms0 = int(round(bgm_start * SR))
        n_film = int(round(end_t * SR))
        if ms0 + n_film > len(src):
            raise RuntimeError("BGM too short: need %.1fs from %.1fs, src=%.1fs" % (end_t, bgm_start, len(src) / SR))
        main = src[ms0:ms0 + n_film]
        gain_db, gain, src_active_db = _active_gain(main, target_rms)
        stem = main.astype(np.float64) * gain
        fi = int(fade_in * SR)
        if fi > 0:
            fi = min(fi, len(stem))
            stem[:fi] *= np.linspace(0, 1, fi)[:, None]
        fo = int(fade_out * SR)
        if fo > 0:
            fo = min(fo, len(stem))
            stem[-fo:] *= np.linspace(1, 0, fo)[:, None]
        stem_active = round(rms_db(stem[int(0.6 * SR):int(max(0.6, end_t - 0.6) * SR)]), 2)
        o_rows = []
        for s in o_segs:
            a_i = int(round(s["out_start_frame"] / fps * SR))
            b_i = int(round((s["out_start_frame"] + s["frames"]) / fps * SR))
            o_rows.append({"id": s["id"], "out_s": [round(a_i / SR, 2), round(b_i / SR, 2)],
                           "bgm_rms_dbfs": round(rms_db(stem[a_i:b_i]), 2), "bgm_on": True,
                           "rms_dbfs": round(rms_db(stem[a_i:b_i]), 2)})
        stop_qual = {"stop_o_ids": [], "note": "未声明停乐段：按配置全片 BGM 开启（O 段原片全电平，BGM 同时在）"}
        final_o_on = True
        final_o_max, final_o_rms, stop_max = 0, 0.0, 0
    else:
        # 仅列出的高潮 O 段停乐（旧 月薪 模式）
        o_climax = next((s for s in o_segs if s["id"] in stop_ids), None)
        if o_climax is None:
            raise SystemExit("[阶段8] bgm.stop_o_ids=%s 在 EDL O 段中找不到" % stop_ids)
        c0 = o_climax["out_start_frame"] / fps
        c1 = (o_climax["out_start_frame"] + o_climax["frames"]) / fps
        f0 = (o_final["out_start_frame"] / fps) if o_final else end_t
        ms0 = int(round(bgm_start * SR))
        m_len = int(round(c0 * SR))
        if ms0 >= len(src):
            raise SystemExit("[阶段8] BGM 起点 %.1fs 超出 BGM 时长 %.1fs" % (bgm_start, len(src) / SR))
        if len(src) - ms0 < m_len:
            raise SystemExit("[阶段8] BGM 偏短：停乐前需要 %.1fs，BGM 从 %.1fs 起只有 %.1fs（不再静默补零）"
                             % (m_len / SR, bgm_start, (len(src) - ms0) / SR))
        main_src_len = min(len(src) - ms0, m_len)
        main_src = src[ms0:ms0 + main_src_len]
        gain_db, gain, src_active_db = _active_gain(main_src, target_rms)
        stem = np.zeros((total, 2), dtype=np.float64)
        take = max(0, min(m_len, len(src) - ms0, total))
        stem[:take] = src[ms0:ms0 + take] * gain
        fi = min(int(fade_in * SR), take)
        if fi > 0:
            stem[:fi] *= np.linspace(0, 1, fi)[:, None]
        fo = min(int(stop_edge * SR), take)
        if fo > 0:
            stem[take - fo:take] *= np.linspace(1, 0, fo)[:, None]
        a_s, b_s = int(round(c0 * SR)), min(total, int(round(c1 * SR)))
        stem[a_s:b_s] = 0.0
        # 停乐结束到片尾：从 bgm_start 起重新铺乐
        tail_s = int(round(c1 * SR))
        tail_len = max(0, total - tail_s)
        if tail_len > 0:
            if len(src) - ms0 < tail_len:
                raise SystemExit("[阶段8] BGM 偏短：停乐后到片尾需要 %.1fs，BGM 从 %.1fs 起只有 %.1fs（不再静默补零）"
                                 % (tail_len / SR, bgm_start, (len(src) - ms0) / SR))
            n = min(tail_len, len(src) - ms0)
            seg = np.zeros((tail_len, 2), dtype=np.float32)
            if n > 0:
                seg[:n] = (src[ms0:ms0 + n] * gain).astype(np.float32)
            fi2 = min(tail_len, int(fade_in * SR))
            if fi2 > 0:
                seg[:fi2] *= np.linspace(0, 1, fi2, dtype=np.float32)[:, None]
            fo2 = min(tail_len, int(fade_out * SR))
            if fo2 > 0:
                seg[-fo2:] *= np.linspace(1, 0, fo2, dtype=np.float32)[:, None]
            stem[tail_s:tail_s + tail_len] = seg
        stem_active = round(rms_db(stem[int(0.6 * SR):int(max(0.6, c0 - 0.6) * SR)]), 2)
        o_rows = []
        for s in o_segs:
            a_i = int(round(s["out_start_frame"] / fps * SR))
            b_i = int(round((s["out_start_frame"] + s["frames"]) / fps * SR))
            sl = stem[a_i:b_i]
            mx = int(np.max(np.abs(sl)) * 32768.0) if len(sl) else 0
            o_rows.append({"id": s["id"], "out_s": [round(a_i / SR, 2), round(b_i / SR, 2)],
                           "max_abs_i16": mx, "rms_dbfs": round(rms_db(sl), 2),
                           "bgm_on": s["id"] not in stop_ids,
                           "bgm_rms_dbfs": round(rms_db(sl), 2)})
        stem_i16_tmp = np.clip(np.round(stem * 32768.0), -32768, 32767).astype(np.int16)
        stop_max = int(np.max(np.abs(stem_i16_tmp[a_s:b_s]))) if b_s > a_s else 0
        f_s = int(round(f0 * SR))
        final_o_max = int(np.max(np.abs(stem_i16_tmp[f_s:]))) if total > f_s else 0
        final_o_rms = round(rms_db(stem[f_s:]), 2) if total > f_s else -120.0
        final_o_on = bool(final_o_max > 1 and final_o_rms > -70.0)
        stop_qual = {"stop_o_ids": stop_ids, "climax": bgm_cfg.get("climax", ""),
                     "original_has_bgm": bgm_cfg.get("original_has_bgm"),
                     "basis": bgm_cfg.get("basis", "")}

    stem_i16 = np.clip(np.round(stem * 32768.0), -32768, 32767).astype(np.int16)
    mix_f = bed.astype(np.float64) + stem * 32768.0
    peak_raw = float(np.max(np.abs(mix_f))) if mix_f.size else 0.0
    clip_raw = int(np.sum(np.abs(mix_f) > 32767.0))
    if peak_raw > 32700.0:
        mix_f *= 32700.0 / peak_raw
    clip_count = int(np.sum(np.abs(mix_f) > 32767.0))
    mix_i16 = np.clip(np.round(mix_f), -32768, 32767).astype(np.int16)
    write_wav(mix_wav, mix_i16)
    write_wav(stem_wav, stem_i16)
    report = {
        "bgm_path": bgm_path, "bgm_source_duration_s": round(len(src) / SR, 3),
        "bgm_start_offset_s": bgm_start, "bed": bed_wav, "total_frames": edl["total_frames"],
        "film_duration_s": round(end_t, 3), "target_rms_dbfs": target_rms,
        "source_active_rms_db": round(src_active_db, 2), "gain_db": round(gain_db, 2),
        "bgm_active_rms_after_gain_db": stem_active,
        "bgm_rule": "默认全片 BGM 开启；仅当 O 段同时满足「高潮片段＋该段原片原本已有 BGM」才关我们的 BGM（配置 bgm.stop_o_ids）",
        "stop_qualification": stop_qual,
        "final_o_id": o_final["id"] if o_final else None, "final_o_bgm_on": final_o_on,
        "o_stem_checks": o_rows,
        "mix_peak_raw": round(peak_raw, 1), "clip_count": clip_raw,
        "clip_count_after_normalize": clip_count,
        "mix_rms_dbfs": round(rms_db(mix_i16.astype(np.float64) / 32768.0), 2),
        "mix_stem_saved": stem_wav, "mix_saved": mix_wav,
    }
    if stop_ids:
        report.update({
            "main_range_s": [0.0, round(c0, 2)], "climax_o_id": o_climax["id"],
            "stop_range_s": [round(c0, 2), round(c1, 2)],
            "final_o_range_s": [round(f0, 2), round(end_t, 2)],
            "final_o_stem_rms_dbfs": final_o_rms,
            "stem_stop_max_abs_i16": stop_max, "stem_final_o_max_abs_i16": final_o_max,
        })
    else:
        report.update({"stop_range_s": None, "climax_o_id": None})
    with open(report_json, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description="阶段8 发布版合成（通用：EDL + ASS样式.json + O 字幕数据）")
    ap.add_argument("--drama-dir", default=None, help="剧工作区（默认 DRAMA_DIR / 当前剧）")
    ap.add_argument("--edl", default=None, help="EDL（默认 <剧>\\中间产物\\EDL_决策.json）")
    ap.add_argument("--clean", default=None, help="去字幕母带（默认 <剧>\\中间产物\\发布版_去字幕_视频*.mp4 最新或指定）")
    ap.add_argument("--bed", default=None, help="阶段5 成片音轨 wav（默认 <剧>\\中间产物\\成片音轨.wav）")
    ap.add_argument("--bgm", default=None, help="BGM 路径（默认取 ASS样式.json bgm.path）")
    ap.add_argument("--out", default=None, help="输出 mp4（默认自增版本 中间产物\\发布版_无字幕_成品_V{N}.mp4）")
    ap.add_argument("--skip-mux", action="store_true")
    args = ap.parse_args(argv)
    drama_dir = resolve_drama_dir(args.drama_dir, script_file=__file__, repo_root=REPO_ROOT)
    profile = load_profile(drama_dir)
    tmp_dir = os.path.join(drama_dir, "中间产物")
    os.makedirs(tmp_dir, exist_ok=True)
    edl_path = resolve_drama_path(drama_dir, args.edl) if args.edl else os.path.join(tmp_dir, "EDL_决策.json")
    if not os.path.isfile(edl_path):
        raise SystemExit("[阶段8] EDL 不存在: %s" % edl_path)
    edl = json.load(open(edl_path, encoding="utf-8"))
    fps = resolve_fps(edl=edl, profile=profile)
    width, height = int(profile["width"] or 0), int(profile["height"] or 0)
    if width <= 0 or height <= 0:
        raise SystemExit("[阶段8] 剧规格宽高未知（%dx%d）：补 分析\\素材清单.json 或确认原片可 ffprobe" % (width, height))
    # 混帧率保护：EDL 用单一 fps 换算源帧↔时间
    bad_fps = []
    for sg in edl["segments"]:
        ep = int(sg["source"]["ep"])
        ep_fps = profile["ep_info"].get(ep, {}).get("fps")
        if ep_fps and abs(float(ep_fps) - fps) > 0.01 and ep not in bad_fps:
            bad_fps.append(ep)
    if bad_fps:
        raise SystemExit("[阶段8] 以下集 fps 与 EDL fps=%.3f 不一致，帧↔时间换算会错位：%s" % (fps, sorted(bad_fps)))
    st, bgm_cfg = load_style(drama_dir)
    rqc = {}
    qcfg_path = os.path.join(drama_dir, "分析", "质检配置.json")
    if os.path.isfile(qcfg_path):
        try:
            rqc = json.load(open(qcfg_path, encoding="utf-8")).get("release_qc") or {}
        except (OSError, ValueError) as e:
            print("[阶段8] WARN 质检配置读取失败，按无 release_qc 处理: %s (%s)" % (qcfg_path, e), flush=True)
            rqc = {}
    clean = resolve_drama_path(drama_dir, args.clean) if args.clean else latest_versioned_master(drama_dir)
    if not clean or not os.path.exists(clean):
        raise SystemExit("[阶段8] clean 母带不存在: %s（--clean 指定）" % clean)
    clean = os.path.abspath(clean)
    bed_wav = resolve_drama_path(drama_dir, args.bed) if args.bed else os.path.join(tmp_dir, "成片音轨.wav")
    if not os.path.exists(bed_wav):
        raise SystemExit("[阶段8] 成片音轨不存在: %s（先跑 阶段5_合成.py）" % bed_wav)
    bgm_path = args.bgm or bgm_cfg.get("path")
    if not bgm_path:
        raise SystemExit("[阶段8] 未指定 BGM：--bgm 或 ASS样式.json bgm.path")
    bgm_path = resolve_drama_path(drama_dir, bgm_path)
    if not os.path.exists(bgm_path):
        raise SystemExit("[阶段8] BGM 不存在: %s" % bgm_path)
    if args.out:
        out = resolve_cli_out(drama_dir, args.out, tmp_dir)
    else:
        out = next_versioned_path(tmp_dir, "发布版_无字幕_成品_", ".mp4")
    os.makedirs(os.path.dirname(out), exist_ok=True)

    events, o_events, overlaps, o_runs, ass_body = build_release_ass(
        edl, st, drama_dir, tmp_dir, fps, width, height, clean, profile)
    if overlaps:
        raise SystemExit("ASS events overlap: %d" % len(overlaps))
    max_w = float(st["max_w"])
    font = ImageFont.truetype(os.path.join(drama_dir, st["font_file"]), int(st["font_px"]))
    wide = [e for e in events if font.getlength(e["text"]) > max_w + 0.01]
    if wide:
        raise SystemExit("ASS 超宽事件: %d 条，例 %s" % (len(wide), wide[:2]))
    if rqc.get("require_no_spaces", not bool(st.get("keep_space", False))):
        space_ev = [e for e in events if " " in e["text"]]
        if space_ev:
            raise SystemExit("ASS 事件文本含空格 %d 条（release_qc.require_no_spaces=true），例 %s"
                             % (len(space_ev), space_ev[:2]))
    ass_path = os.path.join(tmp_dir, "sub_release.ass")
    with open(ass_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(ass_body)
    ass_event_doc = {"ass": ass_path,
                     "style": {k: st.get(k) for k in ("font_name", "font_file", "font_px", "ass_fs", "margin_v", "max_w")},
                     "n_events": sum(1 for e in events if e["kind"] == "N"), "o_events": len(o_events),
                     "total_events": len(events), "events": events}
    if o_runs is not None:
        ass_event_doc["o_runs"] = o_runs
    with open(os.path.join(tmp_dir, "发布版_ASS事件.json"), "w", encoding="utf-8") as f:
        json.dump(ass_event_doc, f, ensure_ascii=False, indent=2)
    if o_runs is not None:
        with open(os.path.join(tmp_dir, "O台词_ASS事件.json"), "w", encoding="utf-8") as f:
            json.dump({"o_runs": {k: {"ep": v["ep"], "src": v["src"], "runs_rel": v["runs"], "text": v["text"]}
                                  for k, v in o_runs.items()},
                       "o_events": o_events, "n_events": sum(1 for e in events if e["kind"] == "N"),
                       "total_events": len(events)}, f, ensure_ascii=False, indent=2)
    print("ASS events=%d (N=%d O=%d) overlaps=0 wide=0" % (
        len(events), sum(1 for e in events if e["kind"] == "N"), len(o_events)), flush=True)
    mix_wav = os.path.join(tmp_dir, "发布版_混音音轨.wav")
    stem_wav = os.path.join(tmp_dir, "发布版_BGM声部.wav")
    rep = mix_bgm(edl, bed_wav, bgm_path, mix_wav, stem_wav, os.path.join(tmp_dir, "发布版_BGM混合记录.json"),
                  fps, bgm_cfg)
    print("BGM gain=%.2fdB active=%.2fdB clips=%d mix_rms=%.2fdB" % (
        rep["gain_db"], rep["bgm_active_rms_after_gain_db"], rep["clip_count"], rep["mix_rms_dbfs"]), flush=True)
    if args.skip_mux:
        print("[阶段8] --skip-mux：未产出成片，但已覆盖 中间产物\\sub_release.ass / 发布版_ASS事件.json / "
              "发布版_BGM混合记录.json 等固定名产物；后续复检请确认它们与所检成片同版本。", flush=True)
        return 0
    font_rel = os.path.relpath(os.path.dirname(os.path.join(drama_dir, st["font_file"])), tmp_dir).replace("\\", "/")
    dur = int(edl["total_frames"]) / fps
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", clean, "-i", mix_wav,
           "-vf", "subtitles=sub_release.ass:fontsdir=%s" % font_rel, "-map", "0:v:0", "-map", "1:a:0",
           "-c:v", "libx264", "-crf", "17", "-preset", "fast", "-pix_fmt", "yuv420p",
           "-r", ("%d" % fps if float(fps).is_integer() else str(fps)),
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart",
           "-t", "%.4f" % dur, out]
    r = subprocess.run(cmd, cwd=tmp_dir, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise SystemExit("mux fail: " + r.stderr[:800])
    pr = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", out],
        capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if pr.returncode != 0:
        raise SystemExit("[阶段8] ffprobe 成片失败：%s\n%s" % (out, (pr.stderr or "")[:300]))
    info = json.loads(pr.stdout)
    v = next((x for x in info.get("streams", []) if x.get("codec_type") == "video"), None)
    a = next((x for x in info.get("streams", []) if x.get("codec_type") == "audio"), None)
    if v is None or a is None:
        raise SystemExit("[阶段8] 成片缺视频或音频流：%s" % out)
    nb_out = int(v.get("nb_frames", 0))
    selfcheck = {"output": out, "video": {"codec": v["codec_name"], "w": v["width"], "h": v["height"],
                                          "fps": v["r_frame_rate"], "nb_frames": nb_out,
                                          "duration": v.get("duration")},
                 "audio": {"codec": a["codec_name"], "sr": a["sample_rate"], "ch": a["channels"],
                           "bitrate": a.get("bit_rate")},
                 "duration": info["format"]["duration"], "expected_frames": edl["total_frames"],
                 "frames_match": nb_out == edl["total_frames"],
                 "ass_events": len(events), "o_events": len(o_events), "size": os.path.getsize(out)}
    with open(os.path.join(tmp_dir, "发布版_合成自检.json"), "w", encoding="utf-8") as f:
        json.dump(selfcheck, f, ensure_ascii=False, indent=2)
    print(json.dumps(selfcheck, ensure_ascii=False, indent=2), flush=True)
    if nb_out != int(edl["total_frames"]):
        raise SystemExit("[阶段8] 成片帧数 %d ≠ EDL total_frames %d（自检已落盘，请复核）：%s"
                         % (nb_out, int(edl["total_frames"]), out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
