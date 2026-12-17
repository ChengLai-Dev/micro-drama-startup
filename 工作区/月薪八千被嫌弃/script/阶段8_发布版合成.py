# -*- coding: utf-8 -*-
# 阶段8 发布版合成：STTN 去原字幕母带 + 单轨 ASS（N 解说 + O 原声台词，底位 MarginV480）+ BGM（Time Back 剪映缓存）
# 用法: python script\阶段8_发布版合成.py --clean 中间产物\发布版_去字幕_视频.mp4 --bgm BGM\TimeBack_剪映缓存_54b1a82e.mp3 --out 成片\发布版_预览_V5.mp4
# 口径：N/O 全片单轨 ASS（不再有原片烧录字幕）；BGM 目标约 RMS −28dBFS（旁白下不抢人声），
#       高潮 O 段（ep22「北总…我姓林」O013）整段停乐、前后各0.5s 淡出/淡入；片尾 O014 前收乐；BGM stem 落盘可验停乐数字静音。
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

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FPS = 25
SR = 48000
SAMP_FRAME = SR // FPS
FONT_PATH = os.path.join(ROOT, "字体", "msyhbd.ttc")
FONT = ImageFont.truetype(FONT_PATH, 72)
MAX_W = 940.0
ASS_HEAD = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Microsoft YaHei,96,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,0,2,60,60,480,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def tc(t):
    if t < 0:
        t = 0
    cs = int(round(t * 100))
    return "%d:%02d:%02d.%02d" % (cs // 360000, (cs // 6000) % 60, (cs // 100) % 60, cs % 100)


def split_n_text(text):
    tokens = []
    for tok in text.split():
        if FONT.getlength(tok) <= MAX_W:
            tokens.append(tok)
        else:
            cur = ""
            for ch in tok:
                if cur and FONT.getlength(cur + ch) > MAX_W:
                    tokens.append(cur)
                    cur = ch
                else:
                    cur += ch
            if cur:
                tokens.append(cur)
    lines, cur = [], ""
    for tok in tokens:
        cand = tok if not cur else cur + " " + tok
        if cur and FONT.getlength(cand) > MAX_W:
            lines.append(cur)
            cur = tok
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines


def split_o_text(text):
    s = text.strip()
    lines, cur = [], ""
    for i, ch in enumerate(s):
        cand = (cur + ch).strip()
        if cur.strip() and FONT.getlength(cand) > MAX_W:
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


def partition_text_by_weights(text, lengths):
    r = len(lengths)
    if r <= 1:
        return [text.strip()]
    total = len(text)
    wsum = float(sum(lengths))
    cuts, acc = [0], 0.0
    for j in range(r - 1):
        acc += lengths[j] / wsum * total
        target = int(round(acc))
        span = max(2, int(total / (3.0 * r)))
        lo = max(cuts[-1] + 1, target - span)
        hi = min(total - (r - 1 - j), target + span)
        best = None
        for p in range(lo, hi + 1):
            if p > 0 and text[p - 1] in "，。；！？、…":
                best = p
                break
        if best is None:
            for p in range(lo, hi + 1):
                if p > 0 and text[p - 1] == " ":
                    best = p
                    break
        if best is None:
            best = min(max(target, cuts[-1] + 1), total - (r - 1 - j))
        cuts.append(max(cuts[-1] + 1, min(best, total - (r - 1 - j))))
    cuts.append(total)
    parts = [text[a:b].strip() for a, b in zip(cuts[:-1], cuts[1:])]
    return [p for p in parts if p]


def detect_o_runs(edl, clean_video):
    """用 去字幕帧 vs 原片同帧差异 找 O 段原片字幕显示区间（源帧相对 O 起点的 [rel_s, rel_e)）。"""
    cache = {}
    out = {}
    cap_clean = cv2.VideoCapture(clean_video)
    for s in edl["segments"]:
        if s["type"] != "O":
            continue
        ep = int(s["source"]["ep"])
        S, E, F = int(s["source"]["start_frame"]), int(s["source"]["end_frame_excl"]), int(s["frames"])
        if ep not in cache:
            cache[ep] = cv2.VideoCapture(os.path.join(ROOT, "原片", "第%d集.mp4" % ep))
        cap_src = cache[ep]
        cap_clean.set(cv2.CAP_PROP_POS_FRAMES, int(s["out_start_frame"]))
        cap_src.set(cv2.CAP_PROP_POS_FRAMES, S)
        cnt = []
        for k in range(F):
            ok1, cf = cap_clean.read()
            ok2, sf = cap_src.read()
            if not (ok1 and ok2):
                cnt.append(0)
                continue
            band_c = cf[1320:1500]
            band_s = sf[1320:1500]
            diff = np.abs(band_c.astype(np.int16) - band_s.astype(np.int16)).max(axis=2)
            mn = band_s.min(axis=2)
            mx = band_s.max(axis=2)
            white = (mn > 185) & ((mx - mn) < 60)
            sub = white & (diff > 22)
            cnt.append(int(sub.sum()))
        vis = [c >= 120 for c in cnt]
        # merge 1-frame gaps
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
                if k - a >= 3:
                    runs.append([a, k])
            else:
                k += 1
        # fallback using audit subtitle_frame/off_frame
        if not runs:
            ea = s.get("entry_audit", {})
            xa = s.get("exit_audit", {})
            sf = ea.get("subtitle_frame")
            ef = xa.get("subtitle_off_frame")
            if sf is not None and ef is not None:
                a = max(0, int(sf) - S)
                b = min(F, int(ef) - S + 1)
                if b > a:
                    runs = [[a, b]]
        if not runs:
            runs = [[0, F]]
        out[s["id"]] = {"ep": ep, "src": [S, E], "out_start": int(s["out_start_frame"]), "frames": F,
                        "runs": runs, "visible_frame_counts": cnt, "text": s["text"]}
    for c in cache.values():
        c.release()
    cap_clean.release()
    return out


MANUAL_O_LINES = {
    "O001": ["那我们不合适", "成年人的时间很贵", "你没条件 就别互相耽误"],
    "O002": ["北哥", "中金领投的四点二亿元合同", "盖章了 就等你回来签字了"],
    "O003": ["我这就把付款记录", "和你的截图一起甩出去", "让她当场社死"],
    "O004": ["付款记录留着 余额不用", "嫌弃我收入低 是她的选择", "但捏造事实 是另外一回事"],
    "O005": ["因为那天是我收的款", "一百五十八元", "林先生当场扫码", "你离开之后没有回来", "更没有付过钱"],
    "O006": ["我刚刚应聘了北辰的公关部", "211本科 四年大厂经验", "进面试不过就是走个流程", "等我入了职",
             "像你这种底层技术岗", "最好离我远一点"],
    "O007": ["怎么是你？"],
    "O008": ["立即删帖 公开道歉", "澄清事实", "情节严重的 取消录用资格"],
    "O009": ["经过三位考官的独立评审", "诚信与风险控制项三票不合格", "综合评定 本轮不予录用"],
    "O010": ["这位小姐 还请自重"],
    "O011": ["方总放心", "技术您来判断 场面我来拿下"],
    "O012": ["你们根本不知道真相"],
    "O013": ["北总 北总", "所有的数据都在这了", "请您过目", "我姓林 叫我林北吧"],
    "O014": ["林北…怎么会是你？"],
}


def _o_cmp(s):
    return re.sub(r"[\s，。；！？、…]", "", s)


def build_release_ass(edl, o_runs, ass_path):
    events = []
    # N events
    for s in edl["segments"]:
        if s["type"] != "N":
            continue
        t0 = s["out_start_frame"] / FPS
        start = t0 + 0.22
        seg_end = t0 + s["frames"] / FPS
        end = min(t0 + 0.25 + s["trim_s"] + 0.10, seg_end - 0.02)
        parts = split_n_text(s["text"])
        weights = [max(1, len(p.replace(" ", ""))) for p in parts]
        total_w = sum(weights)
        acc = 0
        for part, w in zip(parts, weights):
            ps = start + (end - start) * acc / total_w
            acc += w
            pe = start + (end - start) * acc / total_w
            events.append({"id": s["id"], "kind": "N", "start": round(ps, 2), "end": round(pe, 2), "text": part})
    # O events：手工语义断行（同单轨字幕风格、不超过安全宽），按原片字幕可见帧区间均摊显示时间
    o_events = []
    for s in edl["segments"]:
        if s["type"] != "O":
            continue
        info = o_runs[s["id"]]
        runs = info["runs"]
        lines = MANUAL_O_LINES.get(s["id"])
        if not lines or _o_cmp("".join(lines)) != _o_cmp(s["text"]):
            lines = split_o_text(s["text"])
        for ln in lines:
            if FONT.getlength(ln) > MAX_W:
                lines = sum([split_o_text(x) for x in lines], [])
                break
        vis_total = sum((b - a) / FPS for a, b in runs)
        wts = [max(1, len(x.replace(" ", ""))) for x in lines]
        tw = sum(wts)

        def map_vis(vt):
            acc = 0.0
            for a, b in runs:
                dur = (b - a) / FPS
                if vt <= acc + dur + 1e-9:
                    return (s["out_start_frame"] + a) / FPS + max(0.0, vt - acc)
                acc += dur
            return (s["out_start_frame"] + runs[-1][1]) / FPS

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
    # overlap check
    overlaps = []
    for a, b in zip(events[:-1], events[1:]):
        if b["start"] < a["end"] - 0.011:
            overlaps.append([a, b])
    lines = [ASS_HEAD]
    for e in events:
        lines.append("Dialogue: 0,%s,%s,Default,,0,0,0,,%s\n" % (tc(e["start"]), tc(e["end"]), e["text"]))
    with open(ass_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("".join(lines))
    return events, o_events, overlaps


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
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError("bgm decode fail")
    return np.frombuffer(r.stdout, dtype=np.float32).reshape(-1, 2).copy()


def rms_db(x):
    x = x.astype(np.float64).reshape(-1)
    if len(x) == 0:
        return -120.0
    return 20.0 * math.log10(float(np.sqrt(np.mean(x * x))) + 1e-12)


def mix_bgm(edl, bed_wav, bgm_path, mix_wav, stem_wav, report_json, target_rms=-28.0, bgm_start=12.0):
    bed, sr = read_wav(bed_wav)
    if sr != SR:
        raise RuntimeError("bed sr != 48000")
    total = int(edl["total_frames"]) * SAMP_FRAME
    if len(bed) != total:
        raise RuntimeError("bed samples %d != %d" % (len(bed), total))
    segs = edl["segments"]
    o_climax = next(s for s in segs if s["type"] == "O" and s["source"]["ep"] == 22 and s["source"]["start_frame"] == 1200)
    o_final = next(s for s in segs if s["type"] == "O" and s["source"]["ep"] == 23 and s["source"]["start_frame"] == 1324)
    c0, c1 = o_climax["out_start_frame"] / FPS, (o_climax["out_start_frame"] + o_climax["frames"]) / FPS
    f0 = o_final["out_start_frame"] / FPS
    end_t = edl["total_frames"] / FPS
    src = decode_bgm(bgm_path)
    src_len = len(src) / float(SR)
    # 2026-12-16 用户要求：删掉 Time Back 前面约十几秒几乎没声音的前奏，直接从有声音处开始（12.0s 首句清晰旋律，持续有声）
    main_src_start = int(round(bgm_start * SR))
    # active RMS of source main segment after skipping silent intro (for target -28dBFS)
    main_src_len = min(len(src) - main_src_start, int(round(c0 * SR)))
    main_src = src[main_src_start:main_src_start + main_src_len]
    # active frames only (skip near-silence) for stable gain
    mono = main_src.mean(axis=1)
    frame = SR // 2
    nfr = len(mono) // frame
    fr_db = np.array([rms_db(mono[k * frame:(k + 1) * frame]) for k in range(nfr)])
    active_mask = fr_db > -45.0
    active_audio = np.concatenate([main_src[k * frame:(k + 1) * frame] for k in range(nfr) if active_mask[k]], axis=0) if active_mask.any() else main_src
    src_active_db = rms_db(active_audio)
    gain_db = target_rms - src_active_db
    gain = 10.0 ** (gain_db / 20.0)
    stem = np.zeros((total, 2), dtype=np.float64)
    # main bed from film 0 -> c0（从 bgm_start 开始，跳过前面近乎无声的前奏）
    m_len = int(round(c0 * SR))
    ms0 = int(round(bgm_start * SR))
    take = max(0, min(m_len, len(src) - ms0))
    stem[:take] = src[ms0:ms0 + take] * gain
    # fade in 0.5s at film start
    fi = int(0.5 * SR)
    stem[:min(fi, m_len)] *= np.linspace(0, 1, fi)[:min(fi, m_len), None]
    # fade out 0.5s ending at c0 (rule: 停乐前0.5s淡出)
    fo = int(0.5 * SR)
    a = max(0, m_len - fo)
    stem[a:m_len] *= np.linspace(1, 0, m_len - a)[:, None]
    # digital silence in O climax
    stem[int(round(c0 * SR)):int(round(c1 * SR))] = 0.0
    # 2026-12-16 用户定版 BGM 规则：默认全片 BGM 开启；仅当 O 段同时满足“高潮片段＋该段原片原本已有 BGM”才关我们的 BGM。
    # 本剧仅 O013（ep22「北总…我姓林」身份揭晓高潮，原片自带餐厅/悬念 BGM 床）在 c0-c1 整段停乐；
    # 停乐后 0.5s 淡入恢复，其余段落（含片尾 O014）全部不关 BGM。
    off = bgm_start
    t_start = c1
    t_end = end_t
    tail_len = max(0.0, t_end - t_start)
    if tail_len > 0.1:
        s0 = int(round(off * SR))
        n = int(round(tail_len * SR))
        seg = src[s0:s0 + n]
        if len(seg) < n:
            seg = np.concatenate([seg, np.zeros((n - len(seg), 2), dtype=seg.dtype)], axis=0)
        seg = seg * gain
        fi2 = min(n, int(0.5 * SR))
        if fi2 > 0:
            seg[:fi2] *= np.linspace(0, 1, fi2)[:, None]
        # 仅整片片尾 0.3s 收尾淡出（不是 O014 段停乐，O014 期间 BGM 全程开启）
        fo2 = min(n, int(0.3 * SR))
        if fo2 > 0:
            seg[-fo2:] *= np.linspace(1, 0, fo2)[:, None]
        d0 = int(round(t_start * SR))
        stem[d0:d0 + n] = seg
    stem_active = stem[int(round(0.6 * SR)):int(round(max(0.6, c0 - 0.6) * SR))]
    mix_f = bed.astype(np.float64) + stem * 32768.0
    peak_raw = float(np.max(np.abs(mix_f)))
    clip_raw = int(np.sum(np.abs(mix_f) > 32767.0))
    if peak_raw > 32700.0:
        mix_f *= 32700.0 / peak_raw
    peak = float(np.max(np.abs(mix_f)))
    clip_count = int(np.sum(np.abs(mix_f) > 32767.0))
    mix_i16 = np.clip(np.round(mix_f), -32768, 32767).astype(np.int16)
    stem_i16 = np.clip(np.round(stem * 32768.0), -32768, 32767).astype(np.int16)
    write_wav(mix_wav, mix_i16)
    write_wav(stem_wav, stem_i16)
    # stem checks
    c_sl = slice(int(round(c0 * SR)), int(round(c1 * SR)))
    stop_max = int(np.max(np.abs(stem_i16[c_sl]))) if c1 > c0 else 0
    final_o_sl = slice(int(round(f0 * SR)), total)
    final_o_max = int(np.max(np.abs(stem_i16[final_o_sl]))) if total > int(round(f0 * SR)) else 0
    final_o_rms = round(rms_db(stem[final_o_sl]), 2) if total > int(round(f0 * SR)) else -120.0
    o_stem_checks = []
    for s in segs:
        if s["type"] != "O":
            continue
        a_i = int(round(s["out_start_frame"] / FPS * SR))
        b_i = int(round((s["out_start_frame"] + s["frames"]) / FPS * SR))
        sl = stem_i16[a_i:b_i]
        o_stem_checks.append({"id": s["id"], "out_start_s": round(a_i / SR, 2), "out_end_s": round(b_i / SR, 2),
                              "max_abs_i16": int(np.max(np.abs(sl))) if len(sl) else 0,
                              "rms_dbfs": round(rms_db(stem[a_i:b_i]), 2)})
    report = {"bgm_path": bgm_path, "bgm_source_duration_s": round(src_len, 3), "bgm_start_offset_s": bgm_start,
              "bgm_start_note": "用户 2026-12-16 要求：删掉前面十几秒几乎无声前奏，从 12.0s 首句清晰旋律（持续有声）开始",
              "bed": bed_wav, "total_frames": edl["total_frames"],
              "film_duration_s": round(end_t, 3), "target_rms_dbfs": target_rms, "source_active_rms_db": round(src_active_db, 2),
              "gain_db": round(gain_db, 2), "bgm_active_rms_after_gain_db": round(rms_db(stem_active), 2),
              "bgm_rule": "仅当 O 段同时满足“高潮片段＋该段原片原本已有 BGM”时关我们的 BGM；其余段落（含其他 O 与片尾）全部不关",
              "stop_qualification": {"stop_o_ids": [o_climax["id"]], "climax": "ep22 饭局身份揭晓「北总…我姓林」（O013）",
                                     "original_has_bgm": True, "basis": "O013 为身份揭晓高潮片段；原片该段自带餐厅/悬念 BGM 床；其余 O 段非高潮，不关我们的 BGM（含 O014 片尾）"},
              "main_range_s": [0.0, round(c0, 2)], "climax_o_id": o_climax["id"], "stop_range_s": [round(c0, 2), round(c1, 2)],
              "tail_resume": {"range_s": [round(c1, 2), round(t_end, 2)], "source_offset_s": off, "source_used_s": [off, round(off + tail_len, 2)]},
              "final_o_id": o_final["id"], "final_o_range_s": [round(f0, 2), round(end_t, 2)],
              "final_o_bgm_on": True, "final_o_stem_rms_dbfs": final_o_rms,
              "o_stem_checks": o_stem_checks,
              "stem_stop_max_abs_i16": stop_max, "stem_final_o_max_abs_i16": final_o_max,
              "mix_peak_raw": round(peak_raw, 1), "clip_count_raw": clip_raw,
              "mix_peak_abs": round(peak, 1), "clip_count": clip_count,
              "mix_rms_dbfs": round(rms_db(mix_i16.astype(np.float64) / 32768.0), 2),
              "mix_stem_saved": stem_wav, "mix_saved": mix_wav}
    with open(report_json, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--edl", default=os.path.join(ROOT, "中间产物", "EDL_决策.json"))
    ap.add_argument("--clean", default=os.path.join(ROOT, "中间产物", "发布版_去字幕_视频.mp4"))
    ap.add_argument("--bed", default=os.path.join(ROOT, "中间产物", "成片音轨.wav"))
    ap.add_argument("--bgm", default=os.path.join(ROOT, "BGM", "TimeBack_剪映缓存_54b1a82e.mp3"))
    ap.add_argument("--out", default=os.path.join(ROOT, "成片", "发布版_预览_V5.mp4"))
    ap.add_argument("--skip-mux", action="store_true")
    args = ap.parse_args()
    args.out = os.path.abspath(args.out)
    edl = json.load(open(args.edl, encoding="utf-8"))
    if not os.path.exists(args.clean):
        raise SystemExit("clean video missing: " + args.clean)
    o_runs = detect_o_runs(edl, args.clean)
    ass_path = os.path.join(ROOT, "中间产物", "sub_release.ass")
    events, o_events, overlaps = build_release_ass(edl, o_runs, ass_path)
    if overlaps:
        raise SystemExit("ASS events overlap: %d" % len(overlaps))
    with open(os.path.join(ROOT, "中间产物", "O台词_ASS事件.json"), "w", encoding="utf-8") as f:
        json.dump({"o_runs": {k: {"ep": v["ep"], "src": v["src"], "runs_rel": v["runs"], "text": v["text"]} for k, v in o_runs.items()},
                   "o_events": o_events, "n_events": sum(1 for e in events if e["kind"] == "N"), "total_events": len(events)},
                  f, ensure_ascii=False, indent=2)
    print("ASS events=%d (N=%d O=%d) overlaps=0" % (len(events), sum(1 for e in events if e["kind"] == "N"), len(o_events)), flush=True)
    mix_wav = os.path.join(ROOT, "中间产物", "发布版_混音音轨.wav")
    stem_wav = os.path.join(ROOT, "中间产物", "发布版_BGM声部.wav")
    mix_report = mix_bgm(edl, args.bed, args.bgm, mix_wav, stem_wav, os.path.join(ROOT, "中间产物", "发布版_BGM混合记录.json"))
    print("BGM mixed gain=%.2fdB stop_max=%d final_o_max=%d clips=%d rms=%.2f" % (
        mix_report["gain_db"], mix_report["stem_stop_max_abs_i16"], mix_report["stem_final_o_max_abs_i16"],
        mix_report["clip_count"], mix_report["mix_rms_dbfs"]), flush=True)
    if args.skip_mux:
        return 0
    dur = edl["total_frames"] / FPS
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", args.clean, "-i", mix_wav,
           "-vf", "subtitles=sub_release.ass:fontsdir=../字体", "-map", "0:v:0", "-map", "1:a:0",
           "-c:v", "libx264", "-crf", "17", "-preset", "fast", "-pix_fmt", "yuv420p", "-r", "25",
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", "-t", "%.4f" % dur, args.out]
    r = subprocess.run(cmd, cwd=os.path.join(ROOT, "中间产物"), capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise SystemExit("mux fail: " + r.stderr[:800])
    info = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", args.out],
                          capture_output=True, text=True, encoding="utf-8", errors="ignore").stdout
    info = json.loads(info)
    v = next(x for x in info["streams"] if x["codec_type"] == "video")
    a = next(x for x in info["streams"] if x["codec_type"] == "audio")
    selfcheck = {"output": args.out, "video": {"codec": v["codec_name"], "w": v["width"], "h": v["height"], "fps": v["r_frame_rate"],
                 "nb_frames": int(v.get("nb_frames", 0)), "duration": v.get("duration")},
                 "audio": {"codec": a["codec_name"], "sr": a["sample_rate"], "ch": a["channels"], "bitrate": a.get("bit_rate")},
                 "duration": info["format"]["duration"], "expected_frames": edl["total_frames"],
                 "frames_match": int(v.get("nb_frames", 0)) == edl["total_frames"],
                 "ass_events": len(events), "o_events": len(o_events), "size": os.path.getsize(args.out)}
    with open(os.path.join(ROOT, "中间产物", "发布版_合成自检.json"), "w", encoding="utf-8") as f:
        json.dump(selfcheck, f, ensure_ascii=False, indent=2)
    print(json.dumps(selfcheck, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
