#!/usr/bin/env python
# 音画特征原型: 字幕段音频特征 + 无台词空隙突发声响 + 镜头切分抽帧拼图
# 用法: python 分析音画_测试.py <视频.mp4> <字幕.json> <输出目录>
import json
import math
import os
import re
import subprocess
import sys
import wave

import numpy as np


def dbfs(x):
    return 20 * math.log10(x + 1e-9)


def decode_wav(src, wav_path):
    subprocess.run(["ffmpeg", "-v", "error", "-i", src, "-vn", "-ar", "16000", "-ac", "1",
                    "-c:a", "pcm_s16le", "-y", wav_path], check=True)
    with wave.open(wav_path, "rb") as wf:
        frames = wf.readframes(wf.getnframes())
    return np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0


def seg_features(audio, start, end, text):
    a = audio[int(start * 16000):int(end * 16000)]
    if len(a) == 0:
        return {"rms_db": -99, "peak_db": -99, "cps": 0}
    rms = float(np.sqrt(np.mean(a ** 2)))
    peak = float(np.max(np.abs(a)))
    dur = max(end - start, 0.01)
    return {"rms_db": round(dbfs(rms), 1), "peak_db": round(dbfs(peak), 1),
            "cps": round(len(text) / dur, 1)}


def gap_events(audio, segments):
    """台词空隙>1s 的区间, 按0.5s窗找最响窗口(泼水/摔门/耳光等突发声)"""
    events = []
    cursor = 0.0
    bounds = [(s["start"], s["end"]) for s in segments] + [(len(audio) / 16000, len(audio) / 16000)]
    for gs, ge in bounds:
        if gs - cursor > 1.0:
            best = None
            t = cursor
            while t < ge:
                a = audio[int(t * 16000):int(min(t + 0.5, ge) * 16000)]
                if len(a):
                    rms_db = dbfs(float(np.sqrt(np.mean(a ** 2))))
                    if best is None or rms_db > best[1]:
                        best = (round(t, 2), round(rms_db, 1))
                t += 0.5
            events.append({"gap_start": round(cursor, 2), "gap_end": round(gs, 2),
                           "loudest_at": best[0] if best else None,
                           "loudest_rms_db": best[1] if best else None})
        cursor = max(cursor, ge)
    return events


def shot_times(src):
    cmd = ["ffmpeg", "-i", src, "-vf", "select='gt(scene,0.4)',showinfo", "-f", "null", "NUL"]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    times = [float(x) for x in re.findall(r"pts_time:([0-9.]+)", r.stderr or "")]
    return sorted(set(round(t, 2) for t in times))


def extract_sheet(src, times, out_png, tmp_dir):
    from PIL import Image, ImageDraw, ImageFont

    os.makedirs(tmp_dir, exist_ok=True)
    thumbs = []
    for i, t in enumerate(times):
        p = os.path.join(tmp_dir, "f%02d.jpg" % i)
        subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", src, "-frames:v", "1",
                        "-vf", "scale=270:480", "-q:v", "3", "-y", p], check=True)
        thumbs.append((t, Image.open(p).convert("RGB")))
    cols = 4
    cw, ch = 270, 480 + 44
    rows = (len(thumbs) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cw, rows * ch), (240, 238, 235))
    d = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 30)
    except Exception:
        font = ImageFont.load_default()
    for i, (t, im) in enumerate(thumbs):
        x, y = (i % cols) * cw, (i // cols) * ch
        sheet.paste(im, (x, y))
        d.text((x + 8, y + 484), "%.1fs" % t, font=font, fill=(20, 20, 20))
    sheet.save(out_png)
    return out_png


def main():
    src, sub_json, out_dir = sys.argv[1], sys.argv[2], sys.argv[3]
    os.makedirs(out_dir, exist_ok=True)
    with open(sub_json, encoding="utf-8") as f:
        segments = json.load(f)["segments"]

    wav_path = os.path.join(out_dir, "_audio16k.wav")
    audio = decode_wav(src, wav_path)
    duration = len(audio) / 16000
    print("duration=%.1fs" % duration, flush=True)

    enriched = []
    for s in segments:
        feat = seg_features(audio, s["start"], s["end"], s["text"])
        enriched.append({**s, **feat})
    gaps = gap_events(audio, segments)
    shots = shot_times(src)
    print("shots=%d gaps=%d" % (len(shots), len(gaps)), flush=True)

    # 抽帧时间点: 镜头切换点(画面变化处) —— 无台词动作段恰好藏在这里
    sheet = extract_sheet(src, shots, os.path.join(out_dir, "镜头抽帧拼图.png"),
                          os.path.join(out_dir, "_frames"))
    result = {"source": src, "duration": round(duration, 2), "shots": shots,
              "gaps": gaps, "segments": enriched}
    with open(os.path.join(out_dir, "音画特征.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    lines = ["# 音画特征 (大喊=RMS高+语速快; 低声=RMS低; 长停顿看gap)\n"]
    lines.append("## 无台词空隙突发声响(泼水/摔门等藏在这里)\n")
    for g in gaps:
        lines.append("- 空隙 %.2f-%.2fs 最响时刻 %ss RMS %sdB" % (
            g["gap_start"], g["gap_end"], g["loudest_at"], g["loudest_rms_db"]))
    lines.append("\n## 字幕段音频特征\n")
    for s in enriched:
        lines.append("[%s] RMS %sdB 峰值 %sdB 语速 %s字/s | %s" % (
            "%02d:%02d" % (int(s["start"] // 60), int(s["start"] % 60)),
            s["rms_db"], s["peak_db"], s["cps"], s["text"]))
    lines.append("\n## 镜头切换时间点\n%s\n" % ", ".join(str(x) for x in shots))
    with open(os.path.join(out_dir, "音画特征.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    try:
        os.remove(wav_path)
    except OSError:
        pass
    print("DONE ->", out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
