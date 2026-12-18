# -*- coding: utf-8 -*-
# 阶段8 发布版复检（通用：读 EDL + 剧规格 + 分析\质检配置.json release_qc 段 + 分析\ASS样式.json + O 台词原文）
# 覆盖: 1规格帧账 / 2单轨ASS覆盖+宽度(+可选无空格) / 3去原字幕母带残留(masker|legacy_band) /
#       4 BGM铺乐与开停 / 5 N段原片静音窗 / 6发布版响度差≤12dB / 7 O段转写完整(GPU Whisper 或 --asr-from 复用) /
#       8 水印旁证+混音电平 / 9 连切/短镜/闪切（EDL+镜头表+clean 母带，调用 通用检查器）
import argparse
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import wave
from difflib import SequenceMatcher

import cv2
import numpy as np
from PIL import ImageFont

REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
_TOOLS = os.path.join(REPO_ROOT, "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)
from 通用GPU工具模板 import load_whisper_gpu  # noqa: E402
from 剧配置 import (resolve_drama_dir, load_profile, find_repo_root, load_o_expected,
                    resolve_drama_path, resolve_cli_out,
                    next_versioned_path, probe_video, resolve_fps, resolve_source_path)  # noqa: E402

try:
    REPO_ROOT = find_repo_root()
except SystemExit:
    pass

SR = 48000
WHISPER_MODEL = os.environ.get("WHISPER_MODEL_PATH") or os.environ.get("WHISPER_MODEL") or \
    r"D:\Users\Administrator\AppData\Local\VideoCaptioner\AppData\models\faster-whisper-medium"

RELEASE_QC_DEFAULTS = {
    "max_width": 952.0,
    "require_no_spaces": True,
    "residual_check_mode": "masker",
    "enable_cut_short_check": True,
    "enable_watermark_check": True,
    "n_silence": {"tts_lead_s": 0.05, "head_guard_s": 0.04, "tail_guard_s": 0.01},
    "o_expected_file": "",
    "residual_legacy": {},
}


def load_release_cfg(drama_dir):
    rc = json.loads(json.dumps(RELEASE_QC_DEFAULTS))
    p = os.path.join(drama_dir, "分析", "质检配置.json")
    if os.path.isfile(p):
        try:
            j = json.load(open(p, encoding="utf-8"))
            for k, v in (j.get("release_qc") or {}).items():
                if str(k).startswith("_"):
                    continue
                if isinstance(v, dict) and isinstance(rc.get(k), dict):
                    rc[k].update(v)
                else:
                    rc[k] = v
        except (OSError, ValueError) as e:
            raise SystemExit("[发布版复检] 质检配置读取失败 %s: %s" % (p, e))
    return rc


def load_style(drama_dir):
    p = os.path.join(drama_dir, "分析", "ASS样式.json")
    if not os.path.isfile(p):
        raise SystemExit("[发布版复检] 缺少 %s" % p)
    return json.load(open(p, encoding="utf-8")).get("release") or {}


def norm_n(s):
    return re.sub(r"\s+", "", s or "")


def norm_o(s):
    return re.sub(r"[\s，。；！？、…]", "", s or "")


def tc_to_sec(s):
    h, m, rest = s.split(":")
    return int(h) * 3600 + int(m) * 60 + float(rest)


def parse_ass(path):
    ev = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("Dialogue:"):
                p = line.rstrip("\n").split(",", 9)
                if len(p) >= 10:
                    ev.append({"start": tc_to_sec(p[1]), "end": tc_to_sec(p[2]), "style": p[3], "text": p[9]})
    return ev


def rms_db_i16(x):
    if len(x) == 0:
        return -100.0
    x = x.astype(np.float64) / 32768.0
    r = float(np.sqrt(np.mean(x * x)))
    return -100.0 if r < 1e-9 else round(20 * math.log10(r), 2)


def rms_db(x):
    x = np.asarray(x).astype(np.float64).reshape(-1)
    if len(x) == 0:
        return -100.0
    r = float(np.sqrt(np.mean(x * x)))
    return -100.0 if r < 1e-9 else round(20 * math.log10(r), 2)


def read_wav(path):
    w = wave.open(path, "rb")
    ch, sr, n = w.getnchannels(), w.getframerate(), w.getnframes()
    raw = np.frombuffer(w.readframes(n), dtype=np.int16).copy()
    w.close()
    return raw.reshape(-1, ch), sr


def transcribe(model, audio):
    segs, _ = model.transcribe(audio.astype(np.float32), language="zh", beam_size=5,
                               condition_on_previous_text=False, vad_filter=False)
    return "".join(s.text for s in segs).strip()


def _is_truthy_src(s):
    return str(s or "").strip() != ""


def pick_clean_master(drama_dir, total_frames):
    """在 中间产物\\ 里挑去字幕 clean 母带：先按 EDL 帧数过滤，再取版本号最大者。

    返回 (path, note)。没有与 EDL 帧数一致的候选就报错——不再无条件取「版本号最大」，
    那可能不是成片实际所用的那一版母带。
    """
    mdir = os.path.join(drama_dir, "中间产物")
    if not os.path.isdir(mdir):
        raise SystemExit("[发布版复检] 中间产物目录不存在: %s" % mdir)
    probed = []
    for n in sorted(os.listdir(mdir)):
        if not n.startswith("发布版_去字幕_视频") or not n.endswith(".mp4"):
            continue
        if any(k in n for k in ("before", "prepatch", "patch", "bak", "_old")):
            continue
        p = os.path.join(mdir, n)
        m = re.search(r"_V(\d+)\.mp4$", n)
        try:
            nb_c = probe_video(p)["nb_frames"]
        except Exception:
            nb_c = -1
        probed.append((int(m.group(1)) if m else 0, p, nb_c))
    if not probed:
        raise SystemExit("[发布版复检] 中间产物里没有 发布版_去字幕_视频*.mp4，请 --clean 指定")
    match = [x for x in probed if x[2] == total_frames]
    if not match:
        raise SystemExit(
            "[发布版复检] 没有与 EDL total_frames=%d 帧数一致的 clean 母带，拒绝自动选择。\n"
            "  候选：%s\n  请 --clean 显式指定。" % (total_frames, ["%s=%s帧" % (os.path.basename(p), nb) for _, p, nb in probed]))
    chosen = max(match)
    note = None
    if len(match) > 1:
        note = "有 %d 个母带帧数与 EDL 一致，取版本号最大者 %s；若成片不是用这一版合成，请 --clean 指定" % (
            len(match), os.path.basename(chosen[1]))
    return chosen[1], note


def main(argv=None):
    ap = argparse.ArgumentParser(description="阶段8 发布版复检（通用：EDL+剧规格+配置）")
    ap.add_argument("--drama-dir", default=None, help="剧工作区（默认 DRAMA_DIR / 当前剧）")
    ap.add_argument("--video", default=None, help="最终成片（含 BGM/水印）")
    ap.add_argument("--prewater", default=None, help="叠水印前成品（旁证，可选）")
    ap.add_argument("--clean", default=None, help="去原字幕 clean 母带")
    ap.add_argument("--edl", default=None)
    ap.add_argument("--ass", default=None)
    ap.add_argument("--ass-events", default=None)
    ap.add_argument("--bgm-stem", default=None)
    ap.add_argument("--bed", default=None)
    ap.add_argument("--bgm-report", default=None)
    ap.add_argument("--watermark-report", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--shot-table", default=None)
    ap.add_argument("--cut-check-dir", default=None)
    ap.add_argument("--asr-from", default=None, help="可选：复用干声床全帧机检 ASR 结果 JSON")
    ap.add_argument("--skip-residual", action="store_true")
    ap.add_argument("--whisper-model", default=None)
    args = ap.parse_args(argv)
    drama_dir = resolve_drama_dir(args.drama_dir, script_file=__file__, repo_root=REPO_ROOT)
    profile = load_profile(drama_dir)
    rcfg = load_release_cfg(drama_dir)
    st = load_style(drama_dir)
    tmp = os.path.join(drama_dir, "中间产物")
    edl_path = resolve_drama_path(drama_dir, args.edl) if args.edl else os.path.join(tmp, "EDL_决策.json")
    if not os.path.isfile(edl_path):
        raise SystemExit("[发布版复检] EDL 不存在: %s" % edl_path)
    edl = json.load(open(edl_path, encoding="utf-8"))
    segs = edl["segments"]
    total_frames = int(edl["total_frames"])
    FPS = resolve_fps(edl=edl, profile=profile)
    W, H = int(profile["width"] or 0), int(profile["height"] or 0)
    if W <= 0 or H <= 0:
        raise SystemExit("[发布版复检] 剧规格宽高未知（%dx%d）：补 分析\\素材清单.json 或确认原片可 ffprobe" % (W, H))
    SAMP_FRAME = int(round(SR / FPS))
    if args.video is None:
        # 默认成片：排除 CTA 追加段/预览，优先按版本号倒序且帧数==EDL.total_frames 的成品
        cdir = os.path.join(drama_dir, "成片")
        cands = []
        if os.path.isdir(cdir):
            for n in os.listdir(cdir):
                if not n.startswith("发布版") or not n.endswith(".mp4"):
                    continue
                if re.search(r"CTA|预览", n, re.I):
                    continue
                m = re.search(r"_V(\d+)", n)
                ver_n = int(m.group(1)) if m else 0
                cands.append((ver_n, os.path.getmtime(os.path.join(cdir, n)), os.path.join(cdir, n)))
        cands.sort(reverse=True)
        chosen = None
        for _, _, cp in cands:
            try:
                pr = json.loads(subprocess.run(
                    ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=nb_frames",
                     "-of", "json", cp], capture_output=True, text=True, encoding="utf-8", errors="ignore").stdout)
                nb_c = int((pr.get("streams") or [{}])[0].get("nb_frames", 0) or 0)
            except Exception:
                nb_c = 0
            if nb_c == total_frames:
                chosen = cp
                break
        if not chosen:
            raise SystemExit("[发布版复检] 未找到与 EDL 帧数一致的成片（请 --video 指定）")
        args.video = chosen
    video = resolve_drama_path(drama_dir, args.video)
    if not os.path.isfile(video):
        raise SystemExit("[发布版复检] 成片不存在: %s" % video)
    clean_note = None
    if args.clean:
        clean = resolve_drama_path(drama_dir, args.clean)
    else:
        clean, clean_note = pick_clean_master(drama_dir, total_frames)
        if clean_note:
            print("[发布版复检] 注意：%s" % clean_note, flush=True)
    if not clean or not os.path.exists(clean):
        raise SystemExit("[发布版复检] clean 母带不存在: %s" % clean)
    clean = os.path.abspath(clean)
    ass_path = resolve_drama_path(drama_dir, args.ass) if args.ass else os.path.join(tmp, "sub_release.ass")
    bgm_stem = resolve_drama_path(drama_dir, args.bgm_stem) if args.bgm_stem else os.path.join(tmp, "发布版_BGM声部.wav")
    bed_path = resolve_drama_path(drama_dir, args.bed) if args.bed else os.path.join(tmp, "成片音轨.wav")
    bgm_report_path = resolve_drama_path(drama_dir, args.bgm_report) if args.bgm_report \
        else os.path.join(tmp, "发布版_BGM混合记录.json")
    if args.asr_from:
        args.asr_from = resolve_drama_path(drama_dir, args.asr_from)
    if args.watermark_report:
        args.watermark_report = resolve_drama_path(drama_dir, args.watermark_report)
    if args.out is None:
        out_path = next_versioned_path(os.path.join(drama_dir, "审核"), "发布版复检_", ".json")
    else:
        out_path = resolve_cli_out(drama_dir, args.out, os.path.join(drama_dir, "审核"))
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    errors, warnings, checks = [], [], {}

    def check(name, passed, details, warn=False):
        checks[name] = {"passed": bool(passed), "details": details}
        if not passed:
            (warnings if warn else errors).append(name)
        print(("PASS " if passed else ("WARN " if warn else "FAIL ")) + name, flush=True)

    # 1 规格/帧账
    info = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", video],
        capture_output=True, text=True, encoding="utf-8", errors="ignore").stdout)
    streams = info["streams"]
    vs = [x for x in streams if x["codec_type"] == "video"]
    as_ = [x for x in streams if x["codec_type"] == "audio"]
    spec = {"streams": len(streams),
            "v": {k: vs[0].get(k) for k in ("codec_name", "width", "height", "r_frame_rate", "pix_fmt", "nb_frames", "duration")} if vs else None,
            "a": {k: as_[0].get(k) for k in ("codec_name", "sample_rate", "channels", "bit_rate")} if as_ else None,
            "container_dur": info["format"].get("duration")}
    nb = int(vs[0].get("nb_frames", 0)) if vs else 0
    vfps = 0.0
    try:
        n0, d0 = str(vs[0].get("r_frame_rate", "0/1")).split("/")
        vfps = float(n0) / float(d0) if float(d0) else 0.0
    except Exception:
        pass
    spec_ok = (len(vs) == 1 and len(as_) == 1 and nb == total_frames
               and int(vs[0]["width"]) == W and int(vs[0]["height"]) == H and abs(vfps - FPS) < 0.02
               and vs[0]["codec_name"] == "h264" and as_[0]["codec_name"] == "aac"
               and int(as_[0]["sample_rate"]) == 48000 and int(as_[0]["channels"]) == 2)
    extra_streams = [x.get("codec_type") for x in streams if x.get("codec_type") not in ("video", "audio")]
    check("1_规格帧账(单轨成品)", spec_ok, spec)
    if extra_streams:
        # 额外流（时间码/封面等）不参与「单视频+单音频」判定，但必须留痕
        warnings.append("成品含额外流（%s），未计入单轨判定" % extra_streams)
        print("WARN 成品含额外流：%s" % extra_streams, flush=True)

    # 2 ASS 单轨覆盖/宽度
    font_file = os.path.join(drama_dir, st.get("font_file", "字体/msyhbd.ttc"))
    font = ImageFont.truetype(font_file, int(st.get("font_px", 75)))
    ass_events = parse_ass(ass_path)
    max_w = float(rcfg.get("max_width") or st.get("max_w", 952.0))
    widths = [round(font.getlength(e["text"]), 1) for e in ass_events]
    wide_bad = [e for e, w in zip(ass_events, widths) if w > max_w]
    space_bad = [e for e in ass_events if " " in e["text"]] if rcfg.get("require_no_spaces", True) else []
    ev_by_seg = {"N": {}, "O": {}}
    bad_owner = []
    for e in ass_events:
        owner = None
        for s in segs:
            t0, t1 = s["out_start_frame"] / FPS, (s["out_start_frame"] + s["frames"]) / FPS
            if t0 - 0.011 <= e["start"] < t1:
                owner = s
                break
        if owner is None:
            bad_owner.append(e)
            continue
        ev_by_seg[owner["type"]].setdefault(owner["id"], []).append(e)
    o_expected = load_o_expected(drama_dir, edl, rcfg.get("o_expected_file") or None)
    o_expected_explicit = bool((rcfg.get("o_expected_file") or "").strip()) or \
        os.path.isfile(os.path.join(drama_dir, "中间产物", "O台词原文.json"))
    if not o_expected_explicit:
        warnings.append("O 段期望台词来自 EDL 文本启发式（无 O台词原文.json / release_qc.o_expected_file）")
        print("WARN O 段期望台词来自 EDL 文本启发式，建议补 中间产物\\O台词原文.json", flush=True)
    cov_n, cov_o = [], []
    for s in segs:
        evs = ev_by_seg[s["type"]].get(s["id"], [])
        got = "".join(e["text"] for e in evs)
        if s["type"] == "N":
            if norm_n(got) != norm_n(s["text"]):
                cov_n.append({"id": s["id"], "exp": norm_n(s["text"])[:40], "got": norm_n(got)[:40]})
        else:
            exp_txt = o_expected.get(s["id"], s.get("reference_text") or s.get("text", ""))
            if norm_o(got) != norm_o(exp_txt) or not evs:
                cov_o.append({"id": s["id"], "exp": norm_o(exp_txt)[:40], "got": norm_o(got)[:40], "n_events": len(evs)})
    check("2_ASS单轨文本覆盖与宽度%s" % ("(无空格)" if rcfg.get("require_no_spaces", True) else ""),
          len(wide_bad) == 0 and len(space_bad) == 0 and not cov_n and not cov_o and not bad_owner,
          {"events": len(ass_events), "n_events": sum(len(v) for v in ev_by_seg["N"].values()),
           "o_events": sum(len(v) for v in ev_by_seg["O"].values()),
           "max_width": max(widths) if widths else 0, "over_width": len(wide_bad), "space_events": len(space_bad),
           "N_coverage_bad": cov_n[:6], "O_coverage_bad": cov_o[:6], "unowned": bad_owner[:3]})

    # 3 去原字幕母带残留
    if args.skip_residual:
        check("3_去原字幕母带残留", True, {"skipped": True})
    else:
        mode = rcfg.get("residual_check_mode", "masker")
        if mode == "masker":
            p_st = os.path.join(_TOOLS, "去字幕_STTN_通用.py")
            spec_m = importlib.util.spec_from_file_location("sttn_tool_rc", p_st)
            st_mod = importlib.util.module_from_spec(spec_m)
            sys.modules["sttn_tool_rc"] = st_mod
            spec_m.loader.exec_module(st_mod)
            cfg_path = os.path.join(drama_dir, "分析", "去字幕配置.json")
            if not os.path.isfile(cfg_path):
                raise SystemExit("[发布版复检] 缺少去字幕标定配置: %s" % cfg_path)
            cfg = json.load(open(cfg_path, encoding="utf-8"))
            full_cfg = st_mod.deep_update(dict(st_mod.DEFAULT_CFG), cfg)
            st_mod.validate_calibrated(full_cfg, cfg_path)
            masker = st_mod.SubtitleMasker(full_cfg)
            cap_clean = cv2.VideoCapture(clean)
            n_clean = int(cap_clean.get(cv2.CAP_PROP_FRAME_COUNT) + 0.5)
            residual, sub_frames, idx = [], 0, 0
            while True:
                ok, fr = cap_clean.read()
                if not ok:
                    break
                m = masker.mask(fr)
                px = int((m > 0).sum())
                if px > 0:
                    sub_frames += 1
                    if len(residual) < 20:
                        residual.append({"out_frame": idx, "mask_px": px, "time_s": round(idx / FPS, 2)})
                idx += 1
            cap_clean.release()
            check("3_去原字幕母带残留", n_clean == total_frames and sub_frames == 0,
                  {"mode": "masker", "clean_frames": n_clean,
                   "frames_with_subtitle_mask_in_clean": sub_frames, "examples": residual})
        elif mode == "legacy_band":
            lg = rcfg.get("residual_legacy") or {}
            need_keys = ["band_y0", "band_y1", "white_thresh", "row_min_px", "glyph_h_min",
                         "glyph_h_max", "glyph_top_min", "glyph_top_max", "min_px", "min_w"]
            missing = [k for k in need_keys if k not in lg]
            if missing:
                raise SystemExit("[发布版复检] residual_check_mode=legacy_band 需要 release_qc.residual_legacy 完整配置，缺 %s" % missing)
            by0, by1 = int(lg["band_y0"]), int(lg["band_y1"])
            wt = int(lg["white_thresh"])
            row_min = int(lg["row_min_px"])
            h0, h1 = int(lg["glyph_h_min"]), int(lg["glyph_h_max"])
            t0, t1 = int(lg["glyph_top_min"]), int(lg["glyph_top_max"])
            min_px, min_w = int(lg["min_px"]), int(lg["min_w"])
            sat_max = int(lg["sat_max"]) if lg.get("sat_max") else None

            def sub_detect(img):
                band = img[by0:by1].astype(np.int16)
                white = band.min(axis=2) > wt
                if sat_max:
                    white &= ((band.max(axis=2) - band.min(axis=2)) < sat_max)
                rows = white.sum(axis=1)
                ys = np.where(rows >= row_min)[0]
                if len(ys) == 0:
                    return False, 0
                groups, b0s = [], int(ys[0])
                p = int(ys[0])
                for y in ys[1:]:
                    y = int(y)
                    if y - p <= 4:
                        p = y
                    else:
                        groups.append((b0s, p))
                        b0s = p = y
                groups.append((b0s, p))
                for a0, b0 in groups:
                    h = b0 - a0 + 1
                    ay0 = a0 + by0
                    if h0 <= h <= h1 and t0 <= ay0 <= t1:
                        sub = white[a0:b0 + 1]
                        xs = np.where(sub.any(axis=0))[0]
                        px = int(sub.sum())
                        if len(xs) and px >= min_px and int(xs.max() - xs.min() + 1) >= min_w:
                            return True, px
                return False, 0

            cap_clean = cv2.VideoCapture(clean)
            n_clean = int(cap_clean.get(cv2.CAP_PROP_FRAME_COUNT) + 0.5)
            caps = {}
            sub_frames, residual_frames, clean_detect_any, out_idx = 0, [], 0, 0
            for s in segs:
                ep = int(s["source"]["ep"])
                if ep not in caps:
                    src = profile["sources"].get(ep) or resolve_source_path(
                        os.path.join(drama_dir, "原片"), profile["source_pattern"], ep)
                    caps[ep] = cv2.VideoCapture(src)
                cs = caps[ep]
                cs.set(cv2.CAP_PROP_POS_FRAMES, int(s["source"]["start_frame"]))
                for k in range(int(s["frames"])):
                    okc, cf = cap_clean.read()
                    oks, sf = cs.read()
                    if not (okc and oks):
                        continue
                    sh, spx = sub_detect(sf)
                    if sh:
                        sub_frames += 1
                        ch, cpx = sub_detect(cf)
                        if ch:
                            clean_detect_any += 1
                            if len(residual_frames) < 30:
                                residual_frames.append({"out_frame": out_idx, "seg": s["id"],
                                                        "src_frame": int(s["source"]["start_frame"]) + k,
                                                        "src_px": spx, "clean_px": cpx})
                    out_idx += 1
            for c in caps.values():
                c.release()
            cap_clean.release()
            check("3_去原字幕母带残留", n_clean == total_frames and clean_detect_any == 0,
                  {"mode": "legacy_band", "clean_frames": n_clean,
                   "source_subtitle_frames_detected": sub_frames,
                   "residual_frames_detected_in_clean": clean_detect_any,
                   "residual_examples": residual_frames})
        else:
            raise SystemExit("[发布版复检] 未知 residual_check_mode: %s" % mode)

    # 4 BGM 铺乐与开停
    stem, sr = read_wav(bgm_stem)
    bgm_rep = json.load(open(bgm_report_path, encoding="utf-8"))
    total_len = int(round(total_frames * SR / FPS))
    stop_ids = list((bgm_rep.get("stop_qualification") or {}).get("stop_o_ids") or [])
    bed, bsr = read_wav(bed_path)
    if sr != SR or bsr != SR:
        raise SystemExit("[发布版复检] BGM 声部/成片音轨采样率必须都是 %d（实际 BGM=%s / 床=%s）；"
                         "本脚本窗口与长度按 %d 计算，混用会算错" % (SR, sr, bsr, SR))
    active_a = int(round(0.6 * SR))
    if stop_ids:
        stop_seg = next((s for s in segs if s["id"] in stop_ids), None)
        c0 = stop_seg["out_start_frame"] / FPS if stop_seg else total_frames / FPS
    else:
        c0 = total_frames / FPS
    active_b = int(round(max(0.6, c0 - 0.6) * SR))
    bm_active = stem[active_a:active_b].astype(np.float64) / 32768.0
    bm_rms = round(20 * math.log10(float(np.sqrt(np.mean(bm_active * bm_active))) + 1e-12), 2) if len(bm_active) else -120.0
    o_rows, stop_bad, on_bad = [], [], []
    final_o = [s for s in segs if s["type"] == "O"][-1] if any(s["type"] == "O" for s in segs) else None
    final_on = True
    for s in segs:
        if s["type"] != "O":
            continue
        a_i = int(round(s["out_start_frame"] / FPS * SR))
        b_i = int(round((s["out_start_frame"] + s["frames"]) / FPS * SR))
        sl = stem[a_i:b_i]
        mx = int(np.max(np.abs(sl))) if len(sl) else 0
        row = {"id": s["id"], "bgm_on": s["id"] not in stop_ids, "max_abs_i16": mx,
               "rms_dbfs": round(rms_db(sl.astype(np.float64) / 32768.0), 2)}
        if s["id"] in stop_ids:
            if mx > 1:
                stop_bad.append(row)
        else:
            if mx <= 1 or row["rms_dbfs"] <= -70.0:
                on_bad.append(row)
            if final_o is not None and s["id"] == final_o["id"]:
                final_on = (mx > 1 and row["rms_dbfs"] > -70.0)
        o_rows.append(row)
    check("4_BGM铺乐与开停规则",
          len(stem) == total_len and -31.0 <= bm_rms <= -25.0 and not stop_bad and not on_bad
          and final_on and bool(bgm_rep.get("final_o_bgm_on", final_on)),
          {"bgm_source": bgm_rep.get("bgm_path"), "bgm_start_offset_s": bgm_rep.get("bgm_start_offset_s"),
           "gain_db": bgm_rep.get("gain_db"), "bgm_active_rms_dbfs_after_gain": bm_rms,
           "target_rms_dbfs": bgm_rep.get("target_rms_dbfs"), "stop_o_ids": stop_ids,
           "stop_qualification": bgm_rep.get("stop_qualification"), "o_stem_checks": o_rows,
           "stem_samples": len(stem), "expected_samples": total_len, "clip_count": bgm_rep.get("clip_count"),
           "final_o_bgm_on": final_on})

    # 5 N 段原片静音窗（干声床）
    ns = rcfg.get("n_silence") or {}
    lead_s = float(ns.get("tts_lead_s", 0.05))
    head_guard = float(ns.get("head_guard_s", 0.04))
    tail_guard = float(ns.get("tail_guard_s", 0.01))
    gap_bad, worst = [], -100.0
    for s in segs:
        if s["type"] != "N":
            continue
        i_a = int(round(s["out_start_frame"] / FPS * bsr))
        i_b = int(round((s["out_start_frame"] + s["frames"]) / FPS * bsr))
        x = bed[i_a:i_b, 0]
        g1 = x[:int(head_guard * bsr)]
        gs = int(round((lead_s + float(s["trim_s"]) + tail_guard) * bsr))
        g2 = x[gs:] if len(x) > gs else np.zeros(0, dtype=np.int16)
        vals = []
        for g in (g1, g2):
            n = int(0.05 * bsr)
            if len(g) >= n:
                for k in range(0, len(g) - n + 1, n):
                    vals.append(rms_db_i16(g[k:k + n]))
        w = max(vals) if vals else -100.0
        worst = max(worst, w)
        if w > -45.0:
            gap_bad.append({"id": s["id"], "worst_gap_db": w})
    check("5_N段原片静音窗", len(gap_bad) == 0,
          {"worst_gap_50ms_db": round(worst, 2), "bad": gap_bad})

    # 6 最终成片解码 16k：响度差
    tmp16 = os.path.join(tempfile.gettempdir(), "drama_release16k_%s.wav" % abs(hash(video)))
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-vn", "-ac", "1", "-ar", "16000",
                        "-c:a", "pcm_s16le", tmp16], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError("decode final audio fail")
    w = wave.open(tmp16, "rb")
    aud16 = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).copy()
    w.close()
    n_act, o_act = [], []
    for s in segs:
        i_a = int(round(s["out_start_frame"] / FPS * 16000))
        i_b = int(round((s["out_start_frame"] + s["frames"]) / FPS * 16000))
        x = aud16[i_a:i_b]
        if s["type"] == "N":
            a0 = int(round(lead_s * 16000))
            n_act.append(rms_db_i16(x[a0:a0 + int(round(float(s["trim_s"]) * 16000))]))
        else:
            o_act.append(rms_db_i16(x))
    n_med = round(float(np.median(n_act)), 2) if n_act else None
    o_med = round(float(np.median(o_act)), 2) if o_act else None
    diff = round(abs(n_med - o_med), 2) if (n_med is not None and o_med is not None) else None
    check("6_发布版响度差≤12dB", diff is not None and diff <= 12.0,
          {"N_median_active_dbfs": n_med, "O_median_dbfs": o_med, "diff_db": diff,
           "N_min_max": [min(n_act), max(n_act)] if n_act else None,
           "O_min_max": [min(o_act), max(o_act)] if o_act else None})

    # 7 O 段转写完整（复用或 GPU Whisper 直检）
    if args.asr_from:
        src_qc = json.load(open(args.asr_from, encoding="utf-8"))
        src_rows = None
        src_key = None
        for k, v in (src_qc.get("checks") or {}).items():
            if "分段转写" in k:
                src_rows = v.get("details")
                src_key = k
                break
        if src_rows is None:
            # 找不到键不能静默通过：旧实现这里是直接报错
            check("7_O段台词转写完整(复用干声床机检ASR)", False,
                  {"error": "在 %s 的 checks 里找不到含「分段转写」的键" % args.asr_from,
                   "asr_source_qc": args.asr_from,
                   "available_keys": sorted((src_qc.get("checks") or {}).keys())})
        else:
            rows = src_rows.get("rows") or []
            asr_fail = [r for r in rows if not r.get("passed")]
            src_fail_count = src_rows.get("fail_count")
            count_ok = src_fail_count is None or int(src_fail_count) == 0
            passed7 = bool(rows) and not asr_fail and count_ok
            check("7_O段台词转写完整(复用干声床机检ASR)", passed7,
                  {"asr_source_qc": args.asr_from, "asr_source_key": src_key, "bed": bed_path,
                   "rows_count": len(rows), "fail_count": len(asr_fail),
                   "source_fail_count": src_fail_count,
                   "note": "rows 为空 / 有未通过行 / 源报告 fail_count≠0 均判 FAIL",
                   "failed": asr_fail[:10], "rows": rows})
    else:
        model = load_whisper_gpu(args.whisper_model or WHISPER_MODEL)
        rows, fails = [], []
        for s in segs:
            if s["type"] != "O":
                continue
            i_a = int(round(s["out_start_frame"] / FPS * 16000))
            i_b = int(round((s["out_start_frame"] + s["frames"]) / FPS * 16000))
            hyp = transcribe(model, aud16[i_a:i_b].astype(np.float32) / 32768.0)
            hyp_n = norm_o(hyp)
            exp_txt = o_expected.get(s["id"], s.get("reference_text") or s.get("text", ""))
            exp_n = norm_o(exp_txt)
            ratio = round(SequenceMatcher(None, exp_n, hyp_n).ratio(), 3)
            first_last = (len(exp_n) < 4 and exp_n in hyp_n) or \
                (len(exp_n) >= 4 and exp_n[:2] in hyp_n and exp_n[-2:] in hyp_n)
            passed = ratio >= 0.5 or first_last
            row = {"id": s["id"], "ratio": ratio, "first_last_ok": first_last, "hyp": hyp,
                   "expected": exp_txt, "passed": passed, "judgement": "direct"}
            if not passed:
                ep = int(s["source"]["ep"])
                src = profile["sources"].get(ep) or resolve_source_path(
                    os.path.join(drama_dir, "原片"), profile["source_pattern"], ep)
                src16 = subprocess.run(
                    ["ffmpeg", "-v", "error", "-ss", "%.4f" % (int(s["source"]["start_frame"]) / FPS),
                     "-t", "%.4f" % (int(s["frames"]) / FPS), "-i", src, "-vn", "-ac", "1", "-ar", "16000",
                     "-f", "s16le", "-"], capture_output=True).stdout
                src16 = np.frombuffer(src16, dtype=np.int16).copy()
                if len(src16) > 0:
                    ch = transcribe(model, src16.astype(np.float32) / 32768.0)
                    sim = round(SequenceMatcher(None, norm_o(ch), hyp_n).ratio(), 3)
                    same = sim >= 0.8
                    row.update({"control_hyp": ch, "control_sim": sim, "passed": bool(same),
                                "judgement": "whisper_mishear_control_same" if same else "failed"})
                    passed = bool(same)
                    # 极短 O 台词（如「好啊」）Whisper 易听岔：成片 O 段与源片同区间做波形 Pearson 相关验证原声未改
                    if not passed:
                        fin = aud16[i_a:i_b].astype(np.float64)
                        srf = src16.astype(np.float64)
                        n = min(len(fin), len(srf))
                        if n > 0:
                            fc = fin[:n] - fin[:n].mean()
                            sc = srf[:n] - srf[:n].mean()
                            den = float(np.linalg.norm(fc) * np.linalg.norm(sc))
                            corr = round(float(np.dot(fc, sc) / den) if den > 0 else 0.0, 3)
                        else:
                            corr = 0.0
                        row["source_audio_corr"] = corr
                        if corr >= 0.80:
                            row.update({"passed": True, "judgement": "whisper_mishear_source_audio_match"})
                            passed = True
            if not passed:
                fails.append(row)
            rows.append(row)
        check("7_O段台词转写完整(成片含BGM)", len(fails) == 0,
              {"model": args.whisper_model or WHISPER_MODEL, "fail_count": len(fails), "failed": fails, "rows": rows})

    # 8 水印旁证 + 混音电平
    if rcfg.get("enable_watermark_check", True):
        wm_detail = {"watermark_report": args.watermark_report}
        if args.watermark_report and os.path.exists(args.watermark_report):
            try:
                wm_detail["report"] = json.load(open(args.watermark_report, encoding="utf-8"))
            except (OSError, ValueError):
                pass
        else:
            wm_detail["note"] = "未提供水印报告；以抽帧目视/差异为准"
        check("8_水印叠加旁证", True, wm_detail, warn=True)
    mix_db = round(20 * math.log10(float(np.sqrt(np.mean((aud16.astype(np.float64) / 32768.0) ** 2))) + 1e-12), 2) \
        if len(aud16) else -120.0
    checks["8_最终混音电平提示"] = {"passed": True, "details": {"final_mix_rms_dbfs_16k": mix_db}}

    # 9 连切/短镜/闪切
    if rcfg.get("enable_cut_short_check", True):
        shot_path = resolve_drama_path(drama_dir, args.shot_table) if args.shot_table \
            else os.path.join(drama_dir, "索引", "镜头表.json")
        cut_dir = resolve_cli_out(drama_dir, args.cut_check_dir, os.path.join(drama_dir, "审核")) \
            if args.cut_check_dir else os.path.abspath(os.path.join(drama_dir, "审核", "发布版复检_连切短镜"))
        os.makedirs(cut_dir, exist_ok=True)
        out_json = os.path.join(cut_dir, "连切短镜检查.json")
        cmd = [sys.executable, os.path.join(_TOOLS, "工具_连切与短镜检查.py"),
               "--edl", edl_path, "--shot-table", shot_path, "--video", clean,
               "--out", out_json, "--tiles-dir", os.path.join(cut_dir, "tiles"), "--fps", str(FPS)]
        cr = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
        rep9 = json.load(open(out_json, encoding="utf-8")) if os.path.exists(out_json) else None
        if rep9 is None:
            check("9_连切/短镜/闪切(EDL+镜头表+clean母带)", False,
                  {"error": "checker report missing", "returncode": cr.returncode,
                   "stderr": (cr.stderr or "")[-600:]})
        else:
            fail9 = rep9.get("fail_items", [])
            check("9_连切/短镜/闪切(EDL+镜头表+clean母带)",
                  cr.returncode == 0 and len(fail9) == 0 and bool(rep9.get("summary", {}).get("passed", False)),
                  {"checker_returncode": cr.returncode, "report_json": out_json,
                   "tiles_dir": os.path.join(cut_dir, "tiles"), "fail_count": len(fail9),
                   "fail_items": fail9, "allowed_items": rep9.get("allowed_items", []),
                   "warn_count": len(rep9.get("warn_items", [])),
                   "note": "调用 tools\\工具_连切与短镜检查.py（EDL+镜头表+clean母带）"})

    res = {"target": video, "clean": clean, "clean_note": clean_note, "ass": ass_path,
           "time": time.strftime("%Y-%m-%d %H:%M:%S"), "passed": len(errors) == 0,
           "errors": errors, "warnings": warnings, "checks": checks}
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print("RELEASE QC %s errors=%s warnings=%s out=%s" % (
        "PASS" if res["passed"] else "FAIL", errors, warnings, out_path), flush=True)
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
