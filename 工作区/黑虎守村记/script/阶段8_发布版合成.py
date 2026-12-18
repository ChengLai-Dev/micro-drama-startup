# -*- coding: utf-8 -*-
# 阶段8 发布版合成《黑虎守村记》V1：STTN 去原字幕母带 + 单轨 ASS（N 解说 + O 原声台词，底位对齐原字幕带）
#   + BGM（剪映缓存 Time Back，目标 RMS -28dBFS，全片开启/无停乐段）+ x264 crf17 封装
# 用法: python script\阶段8_发布版合成.py --clean 中间产物\发布版_去字幕_视频_V1.mp4 --out 中间产物\发布版_无字幕_成品_V1.mp4
# 口径：30fps 1080x1922；字幕单轨无空格；N 解说与 O 台词同字体 FS68/粗体白字黑边/Outline4/MarginV529
#       （白芯 y≈1337–1385 对齐原字幕带：原字幕白芯 y1337–1385 高 49px）；O 台词取 中间产物\发布版_O台词事件.json
import argparse
import json
import math
import os
import subprocess
import sys
import wave

import numpy as np
from PIL import ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FPS = 30
SR = 48000
SAMP_FRAME = SR // FPS  # 1600
FONT_PATH = os.path.join(ROOT, "字体", "msyhbd.ttc")
FONT = ImageFont.truetype(FONT_PATH, 51)  # PIL 51px ≈ libass FS68 白芯宽
MAX_W = 952.0
ASS_FS = 68
ASS_MV = 529  # FS68 时白芯 y≈1337–1385，对齐原字幕带（实测原字幕白芯 y1337–1385，高 49px）
ASS_HEAD = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1922
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Microsoft YaHei,%d,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,0,2,60,60,%d,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" % (ASS_FS, ASS_MV)


def tc(t):
    if t < 0:
        t = 0
    cs = int(round(t * 100))
    return "%d:%02d:%02d.%02d" % (cs // 360000, (cs // 6000) % 60, (cs // 100) % 60, cs % 100)


def split_no_space(text):
    """按空白分词，逐行贪心拼到 MAX_W；输出字幕行**无空格**。"""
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
        cand = tok if not cur else cur + tok
        if cur and FONT.getlength(cand) > MAX_W:
            lines.append(cur)
            cur = tok
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines


def split_o_line(text):
    if FONT.getlength(text) <= MAX_W:
        return [text]
    parts, cur = [], ""
    for ch in text:
        if cur and FONT.getlength(cur + ch) > MAX_W:
            parts.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        parts.append(cur)
    return parts


def build_release_ass(edl, o_events, ass_path):
    events = []
    for s in edl["segments"]:
        t0 = s["out_start_frame"] / FPS
        seg_end = (s["out_start_frame"] + s["frames"]) / FPS
        if s["type"] == "N":
            start = t0 + 0.05
            end = min(seg_end - 0.02, t0 + 0.05 + s["trim_s"] + 0.05)
            parts = split_no_space(s["text"])
            weights = [max(1, len(p)) for p in parts]
            tot = sum(weights)
            acc = 0
            for part, w in zip(parts, weights):
                ps = start + (end - start) * acc / tot
                acc += w
                pe = start + (end - start) * acc / tot
                events.append({"id": s["id"], "kind": "N", "start": round(ps, 3), "end": round(pe, 3), "text": part})
        else:
            S = int(s["source"]["start_frame"])
            E = int(s["source"]["end_frame_excl"])
            lines = [e for e in o_events if e["oid"] == s["id"]]
            for e in lines:
                if e["src_start"] < S or e["src_end_excl"] > E:
                    raise SystemExit("%s subtitle [%d,%d) out of O range [%d,%d)" % (
                        s["id"], e["src_start"], e["src_end_excl"], S, E))
                parts = split_o_line(e["text"])
                t_a = e["out_start"] / FPS
                t_b = e["out_end_excl"] / FPS
                wsum = sum(max(1, len(p)) for p in parts)
                acc = 0
                for p in parts:
                    w = max(1, len(p))
                    ps = t_a + (t_b - t_a) * acc / wsum
                    acc += w
                    pe = t_a + (t_b - t_a) * acc / wsum
                    events.append({"id": s["id"], "kind": "O", "start": round(ps, 3), "end": round(pe, 3), "text": p})
    events.sort(key=lambda x: (x["start"], x["kind"]))
    overlaps = []
    for a, b in zip(events[:-1], events[1:]):
        if b["start"] < a["end"] - 0.012:
            overlaps.append([a, b])
    wide = [e for e in events if FONT.getlength(e["text"]) > MAX_W + 0.01]
    spaces = [e for e in events if " " in e["text"]]
    with open(ass_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(ASS_HEAD)
        for e in events:
            f.write("Dialogue: 0,%s,%s,Default,,0,0,0,,%s\n" % (tc(e["start"]), tc(e["end"]), e["text"]))
    return events, overlaps, wide, spaces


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
        raise RuntimeError("bgm decode fail: " + path)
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
    end_t = edl["total_frames"] / FPS
    src = decode_bgm(bgm_path)
    ms0 = int(round(bgm_start * SR))
    n_film = int(round(end_t * SR))
    if ms0 + n_film > len(src):
        raise RuntimeError("BGM too short: need %.1fs from %.1fs, src=%.1fs" % (end_t, bgm_start, len(src) / SR))
    main = src[ms0:ms0 + n_film]
    mono = main.mean(axis=1)
    frame = SR // 2
    nfr = len(mono) // frame
    fr_db = np.array([rms_db(mono[k * frame:(k + 1) * frame]) for k in range(nfr)])
    active_mask = fr_db > -45.0
    active_audio = np.concatenate([main[k * frame:(k + 1) * frame] for k in range(nfr) if active_mask[k]], axis=0) if active_mask.any() else main
    src_active_db = rms_db(active_audio)
    gain_db = target_rms - src_active_db
    gain = 10.0 ** (gain_db / 20.0)
    stem = main.astype(np.float64) * gain
    fi = int(0.5 * SR)
    stem[:fi] *= np.linspace(0, 1, fi)[:, None]
    fo = int(0.3 * SR)
    stem[-fo:] *= np.linspace(1, 0, fo)[:, None]
    stem_active_rms = round(rms_db(stem[int(0.6 * SR):int((end_t - 0.6) * SR)]), 2)
    o_rows = []
    for s in edl["segments"]:
        if s["type"] != "O":
            continue
        a_i = int(round(s["out_start_frame"] / FPS * SR))
        b_i = int(round((s["out_start_frame"] + s["frames"]) / FPS * SR))
        o_rows.append({"id": s["id"], "out_s": [round(a_i / SR, 2), round(b_i / SR, 2)],
                       "bgm_rms_dbfs": round(rms_db(stem[a_i:b_i]), 2), "bgm_on": True})
    mix_f = bed.astype(np.float64) + stem * 32768.0
    peak_raw = float(np.max(np.abs(mix_f)))
    clip_raw = int(np.sum(np.abs(mix_f) > 32767.0))
    if peak_raw > 32700.0:
        mix_f *= 32700.0 / peak_raw
    clip_count = int(np.sum(np.abs(mix_f) > 32767.0))
    mix_i16 = np.clip(np.round(mix_f), -32768, 32767).astype(np.int16)
    stem_i16 = np.clip(np.round(stem * 32768.0), -32768, 32767).astype(np.int16)
    write_wav(mix_wav, mix_i16)
    write_wav(stem_wav, stem_i16)
    report = {"bgm_path": bgm_path, "bgm_source_duration_s": round(len(src) / SR, 3),
              "bgm_start_offset_s": bgm_start, "bgm_start_note": "沿用历史剪映缓存口径：跳过前 12s 近无声前奏，从 12.0s 起播",
              "bed": bed_wav, "total_frames": edl["total_frames"], "film_duration_s": round(end_t, 3),
              "target_rms_dbfs": target_rms, "source_active_rms_db": round(src_active_db, 2),
              "gain_db": round(gain_db, 2), "bgm_active_rms_after_gain_db": stem_active_rms,
              "bgm_rule": "发布版默认全片 BGM 开启；仅当 O 段同时满足“高潮片段+该段原片原本已有 BGM”才关我们的 BGM",
              "stop_qualification": {"stop_o_ids": [], "note": "本版未对任何 O 段判定为“高潮且原片自带 BGM”双条件齐备，按规则全片 BGM 保持开启（O 段为原片全电平，BGM 仍在）"},
              "final_o_id": edl["segments"][-1]["id"], "final_o_bgm_on": True,
              "o_stem_checks": o_rows,
              "mix_peak_raw": round(peak_raw, 1), "clip_count_raw": clip_raw, "clip_count": clip_count,
              "mix_rms_dbfs": round(rms_db(mix_i16.astype(np.float64) / 32768.0), 2),
              "mix_stem_saved": stem_wav, "mix_saved": mix_wav}
    with open(report_json, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--edl", default=os.path.join(ROOT, "中间产物", "EDL_决策.json"))
    ap.add_argument("--clean", default=os.path.join(ROOT, "中间产物", "发布版_去字幕_视频_V1.mp4"))
    ap.add_argument("--bed", default=os.path.join(ROOT, "中间产物", "成片音轨.wav"))
    ap.add_argument("--o-events", default=os.path.join(ROOT, "中间产物", "发布版_O台词事件.json"))
    ap.add_argument("--bgm", default=os.path.join(ROOT, "BGM", "TimeBack_剪映缓存_54b1a82e.mp3"))
    ap.add_argument("--out", default=os.path.join(ROOT, "中间产物", "发布版_无字幕_成品_V1.mp4"))
    ap.add_argument("--skip-mux", action="store_true")
    args = ap.parse_args()
    args.out = os.path.abspath(args.out)
    args.clean = os.path.abspath(args.clean)
    args.edl = os.path.abspath(args.edl)
    args.bed = os.path.abspath(args.bed)
    args.bgm = os.path.abspath(args.bgm)
    edl = json.load(open(args.edl, encoding="utf-8"))
    o_events = json.load(open(args.o_events, encoding="utf-8"))["events"]
    if not os.path.exists(args.clean):
        raise SystemExit("clean video missing: " + args.clean)
    ass_path = os.path.join(ROOT, "中间产物", "sub_release.ass")
    events, overlaps, wide, spaces = build_release_ass(edl, o_events, ass_path)
    if overlaps or wide or spaces:
        print("OVERLAPS:", overlaps[:3])
        raise SystemExit("ASS 检查失败 overlaps=%d wide=%d spaces=%d" % (len(overlaps), len(wide), len(spaces)))
    with open(os.path.join(ROOT, "中间产物", "发布版_ASS事件.json"), "w", encoding="utf-8") as f:
        json.dump({"ass": ass_path, "style": {"FS": ASS_FS, "MarginV": ASS_MV, "outline": 4, "max_w": MAX_W},
                   "n_events": sum(1 for e in events if e["kind"] == "N"),
                   "o_events": sum(1 for e in events if e["kind"] == "O"),
                   "total_events": len(events), "events": events}, f, ensure_ascii=False, indent=2)
    print("ASS events=%d (N=%d O=%d) overlaps=0 wide=0 spaces=0" % (
        len(events), sum(1 for e in events if e["kind"] == "N"), sum(1 for e in events if e["kind"] == "O")), flush=True)
    mix_wav = os.path.join(ROOT, "中间产物", "发布版_混音音轨.wav")
    stem_wav = os.path.join(ROOT, "中间产物", "发布版_BGM声部.wav")
    rep = mix_bgm(edl, args.bed, args.bgm, mix_wav, stem_wav, os.path.join(ROOT, "中间产物", "发布版_BGM混合记录.json"))
    print("BGM gain=%.2fdB active=%.2fdB clips=%d mix_rms=%.2fdB" % (
        rep["gain_db"], rep["bgm_active_rms_after_gain_db"], rep["clip_count"], rep["mix_rms_dbfs"]), flush=True)
    if args.skip_mux:
        return 0
    dur = edl["total_frames"] / FPS
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", args.clean, "-i", mix_wav,
           "-vf", "subtitles=sub_release.ass:fontsdir=../字体", "-map", "0:v:0", "-map", "1:a:0",
           "-c:v", "libx264", "-crf", "17", "-preset", "fast", "-threads", "6", "-pix_fmt", "yuv420p", "-r", str(FPS),
           "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-movflags", "+faststart", "-t", "%.4f" % dur, args.out]
    r = subprocess.run(cmd, cwd=os.path.join(ROOT, "中间产物"), capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise SystemExit("mux fail: " + r.stderr[:800])
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", args.out],
                                     capture_output=True, text=True, encoding="utf-8", errors="ignore").stdout)
    v = next(x for x in info["streams"] if x["codec_type"] == "video")
    a = next(x for x in info["streams"] if x["codec_type"] == "audio")
    selfcheck = {"output": args.out, "video": {"codec": v["codec_name"], "w": v["width"], "h": v["height"], "fps": v["r_frame_rate"],
                 "nb_frames": int(v.get("nb_frames", 0)), "duration": v.get("duration")},
                 "audio": {"codec": a["codec_name"], "sr": a["sample_rate"], "ch": a["channels"], "bitrate": a.get("bit_rate")},
                 "duration": info["format"]["duration"], "expected_frames": edl["total_frames"],
                 "frames_match": int(v.get("nb_frames", 0)) == edl["total_frames"],
                 "ass_events": len(events), "o_events": sum(1 for e in events if e["kind"] == "O"),
                 "size": os.path.getsize(args.out)}
    with open(os.path.join(ROOT, "中间产物", "发布版_合成自检.json"), "w", encoding="utf-8") as f:
        json.dump(selfcheck, f, ensure_ascii=False, indent=2)
    print(json.dumps(selfcheck, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
