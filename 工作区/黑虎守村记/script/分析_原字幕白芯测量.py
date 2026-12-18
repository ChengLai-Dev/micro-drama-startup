# -*- coding: utf-8 -*-
# 原片烧录字幕白芯字高/字幕带位置实测（原片事实；供 ASS 字号反推）
# 用法: python script\分析_原字幕白芯测量.py [--eps 1,2,3] [--step 2]
# 输出: 分析\原字幕白芯测量.json + 分析\原字幕白芯测量.md
# 注: 黑虎守村记原片 1080x1922 / 30fps（与旧剧 1920 高度不同，按实际帧尺寸测量）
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
FRAME_TMP = r"D:\Code\temp\hh_submeasure"
WHITE_MIN = 225
BAND_Y0 = 1050
BAND_Y1 = 1500


def grab_frame(src, t, out_jpg):
    subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.3f" % t, "-i", src, "-frames:v", "1",
                    "-q:v", "1", "-y", out_jpg], check=True)


def measure_frame(jpg):
    im = Image.open(jpg).convert("RGB")
    a = np.asarray(im)
    H, W = a.shape[0], a.shape[1]
    mn = a.min(axis=2)
    white = mn > WHITE_MIN
    y_from = BAND_Y0 if H > BAND_Y1 else max(0, H - 800)
    y_to = BAND_Y1 if H > BAND_Y1 else H - 200
    sub = white[y_from:y_to, :]
    rows = sub.sum(axis=1)
    cols = sub.sum(axis=0)
    ys = np.where(rows >= 25)[0]
    if len(ys) == 0:
        return None
    bands = []
    s = ys[0]
    p = ys[0]
    for y in ys[1:]:
        if y - p <= 6:
            p = y
        else:
            bands.append((s, p))
            s = y
            p = y
    bands.append((s, p))
    bands = [b for b in bands if (b[1] - b[0] + 1) >= 20]
    if not bands:
        return None
    out = []
    for (y0, y1) in bands:
        h = int(y1 - y0 + 1)
        xs = np.where(cols[y0:y1 + 1] > 0)[0]
        out.append({
            "y0": int(y0 + y_from), "y1": int(y1 + y_from), "height_px": h,
            "x0": int(xs.min()) if len(xs) else None, "x1": int(xs.max()) if len(xs) else None,
            "width_px": int(xs.max() - xs.min() + 1) if len(xs) else 0,
            "white_pixels": int(sub[y0:y1 + 1].sum()),
        })
    return out


def main():
    args = sys.argv[1:]
    eps = [int(x) for x in args[args.index("--eps") + 1].split(",")] if "--eps" in args else [1]
    step = float(args[args.index("--step") + 1]) if "--step" in args else 2.0
    os.makedirs(FRAME_TMP, exist_ok=True)
    samples = []
    for ep in eps:
        src = os.path.join(SRC_DIR, "第%d集.mp4" % ep)
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                            "-of", "csv=p=0", src], capture_output=True, text=True)
        dur = float(r.stdout.strip())
        t = 0.5
        while t < dur - 0.5:
            jpg = os.path.join(FRAME_TMP, "frame_%02d_%06.2f.jpg" % (ep, t))
            grab_frame(src, t, jpg)
            bands = measure_frame(jpg)
            if bands:
                b = max(bands, key=lambda x: x["height_px"])
                b2 = dict(b)
                b2["t"] = round(t, 2)
                b2["ep"] = ep
                b2["n_bands"] = len(bands)
                samples.append(b2)
            t += step
    # 过滤掉明显异常（height>110 可能是画面亮区/叠加）
    hs_all = sorted(s["height_px"] for s in samples)
    hs = sorted(s["height_px"] for s in samples if s["height_px"] <= 110)
    med = hs[len(hs) // 2] if hs else None
    y0s = sorted(s["y0"] for s in samples if s["height_px"] <= 110)
    y1s = sorted(s["y1"] for s in samples if s["height_px"] <= 110)
    res = {
        "eps": eps,
        "white_min": WHITE_MIN,
        "step_s": step,
        "sample_count": len(samples),
        "sample_count_normal": len(hs),
        "height_px_median": med,
        "height_px_min": hs[0] if hs else None,
        "height_px_max": hs[-1] if hs else None,
        "height_px_p10_p90": [hs[int(len(hs) * 0.1)], hs[int(len(hs) * 0.9)]] if hs else None,
        "band_y0_median": y0s[len(y0s) // 2] if y0s else None,
        "band_y1_median": y1s[len(y1s) // 2] if y1s else None,
        "band_center_y_median": int(round(((y0s[len(y0s) // 2] + y1s[len(y1s) // 2]) / 2))) if y0s else None,
        "samples": samples,
    }
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    lines = ["# 原片烧录字幕白芯测量（ep %s）" % ",".join(str(e) for e in eps), "",
             "- 白芯阈值 min(r,g,b) > %d；采样间隔 %.1fs，样本 %d（常规高度样本 %d）" % (WHITE_MIN, step, len(samples), len(hs)),
             "- 白芯字高中位数：%s px（范围 %s–%s）" % (med, res["height_px_min"], res["height_px_max"]),
             "- 字幕带 y 范围（中位数）：%s – %s，中心 y=%s" % (res["band_y0_median"], res["band_y1_median"], res["band_center_y_median"]),
             "", "| ep | t(s) | y0 | y1 | 高px | x0 | x1 | 宽px | 白芯像素 |", "|---|---|---|---|---|---|---|---|---|"]
    for s in samples:
        lines.append("| %d | %.2f | %d | %d | %d | %s | %s | %d | %d |" % (
            s["ep"], s["t"], s["y0"], s["y1"], s["height_px"], s["x0"], s["x1"], s["width_px"], s["white_pixels"]))
    with open(OUT_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("samples=%d normal=%d median_h=%s y0=%s y1=%s" % (len(samples), len(hs), med, res["band_y0_median"], res["band_y1_median"]))
    print("DONE ->", OUT_JSON)
    return 0


if __name__ == "__main__":
    sys.exit(main())
