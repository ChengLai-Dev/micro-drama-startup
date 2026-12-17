# -*- coding: utf-8 -*-
# 原片烧录字幕白芯字高/字幕带位置实测（本剧字幕位于画面中部，540x960 缩略帧上测量后 x2 还原为 1080x1920 坐标）
# 用法: python script\分析_原字幕白芯测量.py [--eps 1,4,13] [--step 1]
# 输出: 分析\原字幕白芯测量.json + 分析\原字幕白芯测量.md
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT, "原片")
OUT_JSON = os.path.join(ROOT, "分析", "原字幕白芯测量.json")
OUT_MD = os.path.join(ROOT, "分析", "原字幕白芯测量.md")
FRAME_TMP = r"D:\Code\temp\wktj_submeasure"
SW, SH = 540, 960
SCALE = 2
WHITE_MIN = 225
# 字幕带搜索区（540x960 坐标）
Y_LO, Y_HI = 500, 800
MIN_ROW_WHITE = 12


def grab_frame(src, t, out_jpg):
    subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.3f" % t, "-i", src, "-frames:v", "1",
                    "-vf", "scale=%d:%d" % (SW, SH), "-q:v", "1", "-y", out_jpg], check=True)


def measure_frame(jpg):
    im = Image.open(jpg).convert("RGB")
    a = np.asarray(im)
    mn = a.min(axis=2)
    white = (mn > WHITE_MIN)[Y_LO:Y_HI, 20:520]
    rows = white.sum(axis=1)
    ys = np.where(rows >= MIN_ROW_WHITE)[0]
    if len(ys) == 0:
        return None
    bands = []
    s = ys[0]
    p = ys[0]
    for y in ys[1:]:
        if y - p <= 3:
            p = y
        else:
            bands.append((s, p))
            s = y
            p = y
    bands.append((s, p))
    # 字幕行带：高度 20-60（540 空间）→ 全分辨 40-120
    bands = [b for b in bands if 18 <= (b[1] - b[0] + 1) <= 60]
    if not bands:
        return None
    y0, y1 = max(bands, key=lambda b: (b[1] - b[0] + 1))
    xs = np.where(white[y0:y1 + 1].sum(axis=0) > 0)[0]
    return {
        "y0": int((y0 + Y_LO) * SCALE), "y1": int((y1 + Y_LO + 1) * SCALE),
        "height_px": int((y1 - y0 + 1) * SCALE),
        "x0": int((xs.min() + 20) * SCALE) if len(xs) else None,
        "x1": int((xs.max() + 21) * SCALE) if len(xs) else None,
        "width_px": int((xs.max() - xs.min() + 1) * SCALE) if len(xs) else 0,
        "white_pixels": int(white[y0:y1 + 1].sum()),
    }


def measure_ep(ep, step):
    src = os.path.join(SRC_DIR, "第%d集.mp4" % ep)
    os.makedirs(FRAME_TMP, exist_ok=True)
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", src], capture_output=True, text=True)
    dur = float(r.stdout.strip())
    samples = []
    t = 0.5
    while t < dur - 0.3:
        jpg = os.path.join(FRAME_TMP, "ep%02d_%07.2f.jpg" % (ep, t))
        grab_frame(src, t, jpg)
        b = measure_frame(jpg)
        if b:
            b["t"] = round(t, 2)
            b["ep"] = ep
            samples.append(b)
        t += step
    return samples


def main():
    args = sys.argv[1:]
    eps = [int(x) for x in args[args.index("--eps") + 1].split(",")] if "--eps" in args else [1]
    step = float(args[args.index("--step") + 1]) if "--step" in args else 1.0
    all_samples = []
    for ep in eps:
        s = measure_ep(ep, step)
        all_samples += s
        print("ep%02d samples=%d" % (ep, len(s)), flush=True)
    hs = sorted(x["height_px"] for x in all_samples)
    y0s = sorted(x["y0"] for x in all_samples)
    y1s = sorted(x["y1"] for x in all_samples)
    n = len(all_samples)
    # 只统计宽度合理的字幕行（排除误检：宽 < 80）
    good = [x for x in all_samples if x["width_px"] >= 80]
    hs2 = sorted(x["height_px"] for x in good)
    y0g = sorted(x["y0"] for x in good)
    y1g = sorted(x["y1"] for x in good)
    res = {
        "eps": eps, "white_min": WHITE_MIN, "step_s": step,
        "sample_count": n, "good_count": len(good),
        "height_px_median": hs2[len(hs2) // 2] if hs2 else None,
        "height_px_p10_p90": [hs2[int(len(hs2) * 0.1)], hs2[int(len(hs2) * 0.9)]] if hs2 else None,
        "band_y0_median": y0g[len(y0g) // 2] if y0g else None,
        "band_y1_median": y1g[len(y1g) // 2] if y1g else None,
        "band_center_y_median": int(round((y0g[len(y0g) // 2] + y1g[len(y1g) // 2]) / 2)) if y0g else None,
        "samples": all_samples,
    }
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    lines = ["# 原片烧录字幕白芯测量（eps=%s）" % ",".join(str(e) for e in eps), "",
             "- 白芯阈值 min(r,g,b) > %d；采样间隔 %.1fs；有效样本 %d（宽≥80 的 %d 条）" % (WHITE_MIN, step, n, len(good)),
             "- 白芯字高中位数：%s px（p10–p90：%s）" % (res["height_px_median"], res["height_px_p10_p90"]),
             "- 字幕带 y 范围（中位数）：%s – %s，中心 y=%s" % (res["band_y0_median"], res["band_y1_median"], res["band_center_y_median"]),
             "", "| ep | t(s) | y0 | y1 | 高px | x0 | x1 | 宽px | 白芯像素 |", "|---|---|---|---|---|---|---|---|---|"]
    for s in all_samples[:200]:
        lines.append("| %02d | %.2f | %d | %d | %d | %s | %s | %d | %d |" % (
            s["ep"], s["t"], s["y0"], s["y1"], s["height_px"], s["x0"], s["x1"], s["width_px"], s["white_pixels"]))
    with open(OUT_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("median_h=%s y0=%s y1=%s center=%s good=%d/%d" % (
        res["height_px_median"], res["band_y0_median"], res["band_y1_median"], res["band_center_y_median"], len(good), n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
