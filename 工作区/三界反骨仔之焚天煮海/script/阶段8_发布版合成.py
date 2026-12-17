# -*- coding: utf-8 -*-
# 阶段8 发布版合成（《三界反骨仔之焚天煮海》老头挽歌版 V5）：
#   STTN 去原字幕母带（发布版_去字幕_V5.mp4）+ 单轨 ASS（N 解说 + O 原声台词，底位 MarginV=112 对齐原中文字幕带 y911-960）
#   + BGM（剪映缓存 Time Back，目标 RMS -28dBFS，全片开启，无停乐段）+ x264 crf17 出片
# 用法: python script\阶段8_发布版合成.py [--clean 中间产物\发布版_去字幕_V5.mp4] [--bgm BGM\TimeBack_剪映缓存_54b1a82e.mp3] [--out 成片\发布版_V5.mp4]
import json
import math
import os
import re
import subprocess
import sys
import wave

import numpy as np
from PIL import ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FPS = 30
SR = 48000
SAMP_FRAME = SR // FPS
FONT_PATH = os.path.join(ROOT, "字体", "msyhbd.ttc")
PIL_SIZE = 53
RATIO = 369.0 / 364.0
MAX_W = 1760.0
ASS_HEAD = """[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Microsoft YaHei,70,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,5,0,2,60,60,112,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
FONT = ImageFont.truetype(FONT_PATH, PIL_SIZE)

# O 段原声台词事件（源帧绝对区间，按 EDL O 段源起止映射到成片时间）
O_LINES = {
    "O001": [("什么！", 1904, 1929), ("这是我的挽歌！？", 1946, 1994)],
    "O002": [("不用我一个个揪出来杀", 2764, 2824), ("你们自己跳出来找死", 2833, 2891), ("不是很懂事吗？", 2914, 2962)],
    "O003": [("我派出神将突入敌阵", 1696, 1752), ("现已占其都城", 1756, 1798)],
    "O004": [("吾掌握苇原，欲王则王，何需封哉！", 2169, 2250), ("速告汝君", 2250, 2305),
             ("我将遣兵屠你东南沿岸！", 2305, 2368), ("父亲不可！", 2368, 2391)],
    "O005": [("少彦名大人", 2936, 2997), ("那首挽歌", 3000, 3028), ("请再让我看一眼", 3030, 3088),
             ("尘缘离本境 浮浪向荒溟", 3110, 3270), ("一去无归返 客殁外庭汀", 3270, 3440)],
}


def tc(t):
    if t < 0:
        t = 0
    cs = int(round(t * 100))
    return "%d:%02d:%02d.%02d" % (cs // 360000, (cs // 6000) % 60, (cs // 100) % 60, cs % 100)


def split_n_text(text):
    tokens = []
    for tok in text.split():
        if FONT.getlength(tok) * RATIO <= MAX_W:
            tokens.append(tok)
        else:
            cur = ""
            for ch in tok:
                if cur and FONT.getlength(cur + ch) * RATIO > MAX_W:
                    tokens.append(cur); cur = ch
                else:
                    cur += ch
            if cur:
                tokens.append(cur)
    lines, cur = [], ""
    for tok in tokens:
        cand = tok if not cur else cur + " " + tok
        if cur and FONT.getlength(cand) * RATIO > MAX_W:
            lines.append(cur); cur = tok
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines


def build_release_ass(edl, ass_path):
    events = []
    for s in edl["segments"]:
        if s["type"] != "N":
            continue
        t0 = s["out_start_frame"] / FPS
        start = t0 + 0.22
        seg_end = t0 + s["frames"] / FPS
        end = min(t0 + 0.25 + s["trim_s"] + 0.10, seg_end - 0.02)
        parts = split_n_text(s["text"])
        weights = [max(1, len(p.replace(" ", ""))) for p in parts]
        tw = sum(weights); acc = 0
        for part, w in zip(parts, weights):
            ps = start + (end - start) * acc / tw; acc += w
            pe = start + (end - start) * acc / tw
            events.append({"id": s["id"], "kind": "N", "start": round(ps, 2), "end": round(pe, 2), "text": part})
    for s in edl["segments"]:
        if s["type"] != "O":
            continue
        S = s["source"]["start_frame"]; o0 = s["out_start_frame"]
        for text, a, b in O_LINES[s["id"]]:
            ps = (o0 + max(0, a - S)) / FPS
            pe = (o0 + min(s["frames"], b - S)) / FPS
            if pe <= ps:
                continue
            events.append({"id": s["id"], "kind": "O", "start": round(ps, 2), "end": round(pe, 2), "text": text})
    events.sort(key=lambda x: (x["start"], x["end"]))
    # 检查同轨重叠（容许 0.05s 内贴边）
    overlaps = []
    for a, b in zip(events[:-1], events[1:]):
        if b["start"] < a["end"] - 0.05:
            overlaps.append([a, b])
    lines = [ASS_HEAD]
    for e in events:
        lines.append("Dialogue: 0,%s,%s,Default,,0,0,0,,%s\n" % (tc(e["start"]), tc(e["end"]), e["text"]))
    with open(ass_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("".join(lines))
    return events, overlaps


def read_wav(path):
    w = wave.open(path, "rb")
    ch, sr, n = w.getnchannels(), w.getframerate(), w.getnframes()
    raw = np.frombuffer(w.readframes(n), dtype=np.int16).copy()
    w.close()
    return raw.reshape(-1, ch), sr


def write_wav(path, x_i16, sr=SR):
    w = wave.open(path, "wb")
    w.setnchannels(x_i16.shape[1]); w.setsampwidth(2); w.setframerate(sr)
    w.writeframes(x_i16.astype(np.int16).tobytes()); w.close()


def rms_db(x):
    x = x.astype(np.float64).reshape(-1)
    return -120.0 if len(x) == 0 else 20.0 * math.log10(float(np.sqrt(np.mean(x * x))) + 1e-12)


def decode_bgm(path):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError("bgm decode fail: " + r.stderr[:200].decode("utf-8", "ignore"))
    return np.frombuffer(r.stdout, dtype=np.float32).reshape(-1, 2).copy()


def mix_bgm(edl, bed_path, bgm_path, mix_wav, stem_wav, report_json, target_rms=-28.0):
    bed, sr = read_wav(bed_path)
    if sr != SR:
        raise RuntimeError("bed sr != 48000")
    total = int(edl["total_frames"]) * SAMP_FRAME
    if len(bed) != total:
        raise RuntimeError("bed samples %d != %d" % (len(bed), total))
    src = decode_bgm(bgm_path)
    # 构造全片长度循环：源 240s 处 1s 交叉淡化接回 offset=12s
    loopA_end = 240 * SR
    off = 12 * SR
    cf = SR
    need = total
    if len(src) >= need and loopA_end >= need:
        looped = src[:need].copy()
    else:
        a = src[:loopA_end].copy()
        rem = need - loopA_end
        b_len = rem + cf
        b = src[off:off + b_len]
        if len(b) < b_len:
            b = np.concatenate([b, np.zeros((b_len - len(b), 2), dtype=np.float32)], axis=0)
        looped = np.zeros((need, 2), dtype=np.float32)
        looped[:len(a)] = a
        # crossfade: last 1s of a fades out, first 1s of b fades in, b placed at loopA_end-cf
        start_b = loopA_end - cf
        ramp = np.linspace(0, 1, cf, dtype=np.float32)[:, None]
        looped[start_b:loopA_end] = a[start_b:loopA_end] * (1 - ramp) + b[:cf] * ramp
        looped[loopA_end:] = b[cf:cf + (need - loopA_end)]
        if len(b[cf:]) < need - loopA_end:
            looped[loopA_end + len(b[cf:]):] = 0
    # active RMS gain to target -28dBFS
    mono = looped.mean(axis=1)
    frame = SR // 2
    nfr = len(mono) // frame
    fr_db = np.array([rms_db(mono[k * frame:(k + 1) * frame]) for k in range(nfr)])
    act_mask = fr_db > -45.0
    if act_mask.any():
        active_audio = np.concatenate([looped[k * frame:(k + 1) * frame] for k in range(nfr) if act_mask[k]], axis=0)
    else:
        active_audio = looped
    src_active_db = rms_db(active_audio)
    gain_db = target_rms - src_active_db
    gain = 10.0 ** (gain_db / 20.0)
    stem = looped.astype(np.float64) * gain
    # film start fade-in 0.5s
    fi = int(0.5 * SR)
    stem[:fi] *= np.linspace(0, 1, fi)[:, None]
    # 用户定版（2026-12-16）：最后 15 秒不播我们的 BGM（前 0.5s 淡出后整段数字静音）
    tail_s = 15.0
    cut = total - int(round(tail_s * SR))
    fo = int(0.5 * SR)
    if cut > fo:
        stem[cut - fo:cut] *= np.linspace(1, 0, fo)[:, None]
    stem[cut:] = 0.0
    mix_f = bed.astype(np.float64) + stem * 32768.0
    peak_raw = float(np.max(np.abs(mix_f)))
    clip_raw = int(np.sum(np.abs(mix_f) > 32767.0))
    if peak_raw > 32700.0:
        mix_f *= 32700.0 / peak_raw
    mix_i16 = np.clip(np.round(mix_f), -32768, 32767).astype(np.int16)
    stem_i16 = np.clip(np.round(stem * 32768.0), -32768, 32767).astype(np.int16)
    write_wav(mix_wav, mix_i16)
    write_wav(stem_wav, stem_i16)
    seg_checks = []
    for s in edl["segments"]:
        if s["type"] != "O":
            continue
        a_i = int(round(s["out_start_frame"] / FPS * SR)); b_i = int(round((s["out_start_frame"] + s["frames"]) / FPS * SR))
        seg_checks.append({"id": s["id"], "rms_dbfs": round(rms_db(stem[a_i:b_i]), 2),
                           "max_abs_i16": int(np.max(np.abs(stem_i16[a_i:b_i]))) if b_i > a_i else 0,
                           "overlaps_tail15": b_i > cut})
    report = {"bgm_path": bgm_path, "bgm_source_duration_s": round(len(src) / SR, 2), "film_duration_s": round(edl["total_frames"] / FPS, 2),
              "target_rms_dbfs": target_rms, "source_active_rms_db": round(src_active_db, 2), "gain_db": round(gain_db, 2),
              "bgm_active_rms_after_gain_db": round(rms_db(stem[:cut]), 2), "bgm_full_rms_dbfs": round(rms_db(stem), 2),
              "bgm_rule": "默认全片 BGM 开启；仅当 O 段同时满足“高潮片段＋该段原片原本已有 BGM”才停乐；用户 2026-12-16 追加：成片最后 15 秒不播我们的 BGM（前 0.5s 淡出、后整段数字静音）。",
              "stop_ranges": [[round(cut / SR, 2), round(total / SR, 2)]], "tail_bgm_off_s": tail_s,
              "tail_silence_max_abs_i16": int(np.max(np.abs(stem_i16[cut:]))) if total > cut else 0,
              "o_stem_checks": seg_checks,
              "mix_peak_raw": round(peak_raw, 1), "clip_count_raw": clip_raw, "clip_count": int(np.sum(np.abs(mix_f) > 32767.0)),
              "mix_rms_dbfs": round(rms_db(mix_i16.astype(np.float64) / 32768.0), 2),
              "stem_saved": stem_wav, "mix_saved": mix_wav}
    with open(report_json, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return report


def main():
    args = sys.argv[1:]
    clean = os.path.join(ROOT, args[args.index("--clean") + 1] if "--clean" in args else os.path.join("中间产物", "发布版_去字幕_V5.mp4"))
    bgm = os.path.join(ROOT, args[args.index("--bgm") + 1] if "--bgm" in args else os.path.join("BGM", "TimeBack_剪映缓存_54b1a82e.mp3"))
    out = os.path.join(ROOT, args[args.index("--out") + 1] if "--out" in args else os.path.join("成片", "发布版_V5.mp4"))
    edl = json.load(open(os.path.join(ROOT, "中间产物", "EDL_决策.json"), encoding="utf-8"))
    if not os.path.exists(clean):
        raise SystemExit("clean video missing: " + clean)
    ass_path = os.path.join(ROOT, "中间产物", "sub_release.ass")
    events, overlaps = build_release_ass(edl, ass_path)
    print("ASS events=%d (N=%d O=%d) overlaps=%d" % (len(events), sum(1 for e in events if e["kind"] == "N"), sum(1 for e in events if e["kind"] == "O"), len(overlaps)), flush=True)
    if overlaps:
        for o in overlaps[:10]:
            print("OVERLAP", o, flush=True)
        raise SystemExit("ASS overlap")
    with open(os.path.join(ROOT, "中间产物", "O台词_ASS事件.json"), "w", encoding="utf-8") as f:
        json.dump({"o_events": [e for e in events if e["kind"] == "O"], "n_events": sum(1 for e in events if e["kind"] == "N"), "total_events": len(events)}, f, ensure_ascii=False, indent=2)
    bed = os.path.join(ROOT, "中间产物", "成片音轨.wav")
    mix_wav = os.path.join(ROOT, "中间产物", "发布版_混音音轨.wav")
    stem_wav = os.path.join(ROOT, "中间产物", "发布版_BGM声部.wav")
    rep = mix_bgm(edl, bed, bgm, mix_wav, stem_wav, os.path.join(ROOT, "中间产物", "发布版_BGM混合记录.json"))
    print("BGM mixed gain=%.2fdB rms=%.2f clips=%d" % (rep["gain_db"], rep["mix_rms_dbfs"], rep["clip_count"]), flush=True)
    dur = edl["total_frames"] / FPS
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", clean, "-i", mix_wav,
           "-vf", "subtitles=sub_release.ass:fontsdir=../字体", "-map", "0:v:0", "-map", "1:a:0",
           "-c:v", "libx264", "-crf", "17", "-preset", "fast", "-pix_fmt", "yuv420p", "-r", "30",
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", "-t", "%.4f" % dur, out]
    r = subprocess.run(cmd, cwd=os.path.join(ROOT, "中间产物"), capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise SystemExit("mux fail: " + r.stderr[:800])
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", out], capture_output=True, text=True, encoding="utf-8", errors="ignore").stdout)
    v = next(x for x in info["streams"] if x["codec_type"] == "video")
    a = next(x for x in info["streams"] if x["codec_type"] == "audio")
    selfcheck = {"output": out, "video": {"codec": v["codec_name"], "w": v["width"], "h": v["height"], "fps": v["r_frame_rate"], "nb_frames": int(v.get("nb_frames", 0)), "duration": v.get("duration")},
                 "audio": {"codec": a["codec_name"], "sr": a["sample_rate"], "ch": a["channels"], "bitrate": a.get("bit_rate")},
                 "duration": info["format"]["duration"], "expected_frames": edl["total_frames"],
                 "frames_match": int(v.get("nb_frames", 0)) == edl["total_frames"],
                 "ass_events": len(events), "size": os.path.getsize(out)}
    with open(os.path.join(ROOT, "中间产物", "发布版_合成自检.json"), "w", encoding="utf-8") as f:
        json.dump(selfcheck, f, ensure_ascii=False, indent=2)
    print(json.dumps(selfcheck, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
