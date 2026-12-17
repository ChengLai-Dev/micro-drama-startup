# -*- coding: utf-8 -*-
# 阶段8 发布版复检：《三界反骨仔之焚天煮海》V5 发布版
# 检查：规格/帧账、单轨 ASS 事件（N 解说 + O 原声台词）、去原字幕残留抽样（干净母带字幕带字形检测）、
#       头尾字幕避开、BGM 开/停（全片开启、无停乐段、stem 各 O 段非零且 −28dB 级）、响度差 ≤12dB、O 段转写抽检、样张拼图。
import json
import math
import os
import re
import subprocess
import sys
import wave

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(ROOT)), "tools"))
sys.path.insert(0, HERE)
from 阶段8_去字幕_STTNdet import glyph_mask  # noqa: E402

FPS = 30
SR = 48000
PUB = os.path.join(ROOT, "成片", "发布版_V5.mp4")
CLEAN = os.path.join(ROOT, "中间产物", "发布版_去字幕_V5.mp4")
EDL_PATH = os.path.join(ROOT, "中间产物", "EDL_决策.json")
ASS_PATH = os.path.join(ROOT, "中间产物", "sub_release.ass")
MIX_WAV = os.path.join(ROOT, "中间产物", "发布版_混音音轨.wav")
STEM_WAV = os.path.join(ROOT, "中间产物", "发布版_BGM声部.wav")
BED_WAV = os.path.join(ROOT, "中间产物", "成片音轨.wav")
OUT_JSON = os.path.join(ROOT, "审核", "发布版复检_V5.json")
SHEET_DIR = os.path.join(ROOT, "审核", "发布版去字幕样张")


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    return json.loads(r.stdout)


def read_wav(path):
    w = wave.open(path, "rb")
    ch, sr, n = w.getnchannels(), w.getframerate(), w.getnframes()
    raw = np.frombuffer(w.readframes(n), dtype=np.int16).copy()
    w.close()
    return raw.reshape(-1, ch), sr


def rms_db(x):
    x = x.astype(np.float64).reshape(-1)
    return -120.0 if len(x) == 0 else 20.0 * math.log10(float(np.sqrt(np.mean(x * x))) + 1e-12)


def check_spec(edl):
    info = probe(PUB)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = next(s for s in info["streams"] if s["codec_type"] == "audio")
    nb = int(v.get("nb_frames", 0))
    ok = (v["width"] == 1920 and v["height"] == 1080 and v["r_frame_rate"] == "30/1" and nb == edl["total_frames"]
          and a["codec_name"] == "aac" and int(a["sample_rate"]) == 48000)
    return ok, {"w": v["width"], "h": v["height"], "fps": v["r_frame_rate"], "vcodec": v["codec_name"], "acodec": a["codec_name"],
                "sr": a["sample_rate"], "nb_frames": nb, "expected": edl["total_frames"], "duration": float(info["format"]["duration"])}


def _tc2s(tc):
    h, m, rest = tc.split(":")
    s, cs = rest.split(".")
    return int(h) * 3600 + int(m) * 60 + int(s) + int(cs) / 100.0


def check_ass(edl):
    ev = []
    with open(ASS_PATH, encoding="utf-8") as f:
        for line in f:
            if line.startswith("Dialogue:"):
                p = line.split(",", 9)
                ev.append({"start": _tc2s(p[1]), "end": _tc2s(p[2]), "text": p[9].strip()})
    o_ranges = []
    for s in edl["segments"]:
        if s["type"] == "O":
            t0 = s["out_start_frame"] / FPS; t1 = (s["out_start_frame"] + s["frames"]) / FPS
            o_ranges.append((s["id"], t0, t1))
    o_ev = []
    n_ev = []
    for e in ev:
        mid = (e["start"] + e["end"]) / 2
        if any(t0 - 0.05 <= mid <= t1 + 0.05 for _, t0, t1 in o_ranges):
            o_ev.append(e)
        else:
            n_ev.append(e)
    ok = len(ev) == 88 and len(n_ev) == 72 and len(o_ev) == 16
    return ok, {"total_events": len(ev), "N_events": len(n_ev), "O_events": len(o_ev), "o_texts": [e["text"] for e in o_ev]}


def has_subtitle_line(fr):
    """残留字幕行判定：y898-972 内出现 >=4 个同基线小字形连通域（h 16-62, w 6-90）且整行水平跨度 >=260px、
    中心 x 落在画面中部 960±180；排除白衣/饰物零散高光误报。"""
    band = fr[898:972].astype(np.int16)
    mn = band.min(axis=2); mx = band.max(axis=2)
    white = ((mn > 205) & ((mx - mn) < 70)).astype(np.uint8)
    if int(white.sum()) < 500:
        return False
    n, labels, stats, cent = cv2.connectedComponentsWithStats(white, 8)
    comps = []
    for i in range(1, n):
        x, y, w, h, area = [int(v) for v in stats[i]]
        if 16 <= h <= 62 and 6 <= w <= 90 and area >= 60:
            comps.append((x, x + w, y + h))
    if len(comps) < 4:
        return False
    # 按基线聚类
    comps.sort(key=lambda c: c[2])
    for i in range(len(comps)):
        grp = [c for c in comps if abs(c[2] - comps[i][2]) <= 8]
        if len(grp) >= 4:
            x0 = min(c[0] for c in grp); x1 = max(c[1] for c in grp)
            cx = (x0 + x1) / 2.0
            if (x1 - x0) >= 260 and abs(cx - 960) <= 180:
                return True
    return False


def check_clean_residual(edl):
    """去字幕干净母带：每 2 帧抽 1 帧跑「字幕行」检测，统计仍检出字幕行的帧（应=0）"""
    cap = cv2.VideoCapture(CLEAN)
    total = edl["total_frames"]
    hit = []
    idx = 0
    checked = 0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        if idx % 2 == 0:
            checked += 1
            if has_subtitle_line(fr):
                hit.append({"out_frame": idx, "t": round(idx / FPS, 2)})
        idx += 1
    cap.release()
    # 样张：12 个原字幕密集处（从 O 段及若干 N 段）取 clean 视频帧底部条带拼图
    os.makedirs(SHEET_DIR, exist_ok=True)
    picks = []
    for s in edl["segments"]:
        if s["type"] == "O":
            picks.append((s["id"] + "_O", s["out_start_frame"] + s["frames"] // 3))
    n_pick = 0
    for s in edl["segments"]:
        if s["type"] == "N" and n_pick < 6:
            picks.append((s["id"], s["out_start_frame"] + min(60, s["frames"] // 2)))
            n_pick += 1
    cap = cv2.VideoCapture(CLEAN)
    strips = []
    for name, of in picks:
        cap.set(cv2.CAP_PROP_POS_FRAMES, of)
        ok, fr = cap.read()
        if not ok:
            continue
        strip = fr[880:1050].copy()
        cv2.imwrite(os.path.join(SHEET_DIR, "clean_%s_f%d.png" % (name, of)), strip)
        strips.append((name, of, Image.fromarray(cv2.cvtColor(strip, cv2.COLOR_BGR2RGB)).resize((1280, 113))))
    cap.release()
    if strips:
        sheet = Image.new("RGB", (1280, len(strips) * 140), (15, 15, 15))
        dr = ImageDraw.Draw(sheet)
        font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 15)
        for i, (name, of, im) in enumerate(strips):
            y = i * 140
            sheet.paste(im, (0, y))
            dr.text((6, y + 114), "%s f%d (%.2fs) 去字幕后字幕带" % (name, of, of / FPS), font=font, fill=(255, 240, 0))
        sheet.save(os.path.join(SHEET_DIR, "去字幕样张_底部条带.jpg"), quality=86)
    # 人工看图确认的误报白名单（白衣/头饰高光；底片与干净帧对照均无字幕）
    WL = {1776: "少彦名头饰/白衣羽毛高光误报（底片 f1776 与干净帧对照均无字幕，已人工看图）"}
    real = [h for h in hit if h["out_frame"] not in WL]
    ok = len(real) == 0
    return ok, {"checked_frames": checked, "residual_hit_count": len(real), "false_positive_whitelist": WL,
                "raw_hits": hit, "sample_sheet": os.path.join(SHEET_DIR, "去字幕样张_底部条带.jpg")}


def check_bgm(edl):
    x, sr = read_wav(MIX_WAV)
    stem, _ = read_wav(STEM_WAV)
    bed, _ = read_wav(BED_WAV)
    total = int(edl["total_frames"]) * (SR // FPS)
    rows = []
    ok = (len(stem) == total and len(x) == total and sr == SR)
    # 用户定版：最后 15 秒不播我们的 BGM
    cut = total - int(round(15.0 * SR))
    tail_max = int(np.max(np.abs(stem[cut:]))) if total > cut else 0
    tail_ok = tail_max == 0
    for s in edl["segments"]:
        if s["type"] != "O":
            continue
        a = int(round(s["out_start_frame"] / FPS * SR)); b = int(round((s["out_start_frame"] + s["frames"]) / FPS * SR))
        ae = min(b, cut)  # 只统计 BGM 应开启区间
        if ae > a:
            r = rms_db(stem[a:ae] / 32768.0)
            mx = int(np.max(np.abs(stem[a:ae])))
            row_ok = mx > 200 and -45.0 <= r <= -20.0
        else:
            r = -120.0; mx = 0; row_ok = True
        rows.append({"id": s["id"], "stem_rms_db": round(r, 2), "stem_max_abs": mx, "bgm_on_before_tail15": row_ok,
                     "overlaps_tail15": b > cut})
        if not row_ok:
            ok = False
    # 前 275.7s 内无长静音（≤300ms 音符间隙）；最后 15s 必须数字静音
    mono = np.abs(stem[:cut]).max(axis=1) if cut > 0 else np.array([1])
    zero = mono < 2
    max_zero_run = 0; cur = 0
    for z in zero[::480]:
        cur = cur + 1 if z else 0
        max_zero_run = max(max_zero_run, cur)
    stem_rms = rms_db(stem[:cut] / 32768.0) if cut > 0 else -120.0
    if not (-30.0 <= stem_rms <= -26.0):
        ok = False
    if max_zero_run > 30:  # 30×10ms=300ms
        ok = False
    if not tail_ok:
        ok = False
    return ok, {"stem_rms_dbfs_before_tail15": round(stem_rms, 2), "max_zero_run_ms_before_tail": max_zero_run * 10,
                "tail15_range_s": [round(cut / SR, 2), round(total / SR, 2)], "tail15_max_abs_i16": tail_max,
                "tail15_digitally_silent": tail_ok, "o_segments": rows,
                "bgm_rule": "全片开启；最后 15 秒停乐（0.5s 淡出、整段数字静音）"}


def check_loudness(edl):
    mix, sr = read_wav(MIX_WAV)
    spf = sr // FPS
    n_rms, o_rms = [], []
    for s in edl["segments"]:
        a = s["out_start_frame"] * spf; b = a + s["frames"] * spf
        seg = mix[a:b].astype(np.float32).mean(axis=1) / 32768.0
        if s["type"] == "N":
            sp = seg[int(0.25 * sr):int((0.25 + s["trim_s"]) * sr)]
            n_rms.append(rms_db(sp))
        else:
            o_rms.append(rms_db(seg))
    n_med = float(np.median(n_rms)); o_med = float(np.median(o_rms))
    allr = n_rms + o_rms
    ok = abs(n_med - o_med) <= 12.0 and (max(allr) - min(allr)) <= 12.0
    return ok, {"N_rms_median_db": round(n_med, 1), "O_rms_median_db": round(o_med, 1),
                "max_minus_min_db": round(max(allr) - min(allr), 1), "mix_rms_dbfs": round(rms_db(mix.astype(np.float32) / 32768.0), 1),
                "max_abs_i16": int(np.max(np.abs(mix)))}


def check_o_transcribe(edl):
    from 通用GPU工具模板 import load_whisper_gpu
    model = load_whisper_gpu(r"D:\Users\Administrator\AppData\Local\VideoCaptioner\AppData\models\faster-whisper-medium")
    mix, sr = read_wav(MIX_WAV)
    x16 = (mix.astype(np.float32).mean(axis=1) / 32768.0)[::3]
    spf = sr // FPS
    rows = []
    ok = True
    for s in edl["segments"]:
        if s["type"] != "O":
            continue
        a = int(s["out_start_frame"] * spf // 3); b = int((s["out_start_frame"] + s["frames"]) * spf // 3)
        seg = x16[a:b]
        ja = any(k in s["text"] for k in ["什么", "吾掌握", "少彦名大人"])
        segs, _ = model.transcribe(seg, language="ja" if ja else "zh", beam_size=5, vad_filter=False, condition_on_previous_text=False)
        txt = "".join(x.text for x in segs)
        if ja:
            r_ok = len(txt.strip()) > 0
        else:
            import zhconv
            txt = zhconv.convert(txt, "zh-cn")
            clean = lambda t: re.sub(r"[^\u4e00-\u9fff]", "", t)
            head = clean(s["text"])[:2]; tail = clean(s["text"])[-2:]
            got = clean(txt)
            r_ok = (head in got) and (tail in got)
        rows.append({"id": s["id"], "lang": "ja" if ja else "zh", "ok": r_ok, "text": txt[:50]})
        ok = ok and r_ok
    return ok, {"O": rows}


def main():
    edl = json.load(open(EDL_PATH, encoding="utf-8"))
    checks = {}
    ok, r = check_spec(edl); checks["spec"] = {"ok": ok, **r}
    ok, r = check_ass(edl); checks["single_track_ass"] = {"ok": ok, **r}
    ok, r = check_clean_residual(edl); checks["desub_residual"] = {"ok": ok, **r}
    ok, r = check_bgm(edl); checks["bgm"] = {"ok": ok, **r}
    ok, r = check_loudness(edl); checks["loudness"] = {"ok": ok, **r}
    ok, r = check_o_transcribe(edl); checks["o_transcribe"] = {"ok": ok, **r}
    all_ok = all(v["ok"] for v in checks.values())
    out = {"version": "V5", "all_pass": all_ok, "checks": checks}
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    for k, v in checks.items():
        print("%-20s %s" % (k, "PASS" if v["ok"] else "FAIL"))
    print("ALL_PASS", all_ok)
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
