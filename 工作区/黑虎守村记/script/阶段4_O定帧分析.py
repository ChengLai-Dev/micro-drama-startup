# -*- coding: utf-8 -*-
# 阶段4 O 段三证候选分析：逐帧字幕白芯/亮度（270x480）+ 50ms RMS（30fps）
# 用法: python script\阶段4_O定帧分析.py --ep 1 --t0 37.0 --t1 47.0 --tag O01
# 口径：本剧 30fps / 1080x1922；原字幕白芯带实测 y1337-1385（检测带 y1320-1400）
import json
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT, "原片")
FPS = 30
W, H = 270, 480
SUB_Y0, SUB_Y1 = int(1320 * H / 1922), int(1400 * H / 1922)
WHITE_MIN = 225
TMP = r"D:\Code\temp\hh_ostudy"
FONT = r"C:\Windows\Fonts\msyh.ttc"


def analyze(ep, t0, t1, tag, make_tile=False):
    fa = max(0, int(math.floor(t0 * FPS)))
    fb = min(int(math.ceil(t1 * FPS)), int(round(t1 * FPS)) + 1)
    src = os.path.join(SRC_DIR, "第%d集.mp4" % ep)
    out_dir = os.path.join(TMP, "%s_ep%02d" % (tag, ep))
    os.makedirs(out_dir, exist_ok=True)
    for f in os.listdir(out_dir):
        os.remove(os.path.join(out_dir, f))
    # 按帧号精确 select（整片解码太慢；用 -ss 预卷到 fa/FPS 前一帧再 select 调整）
    # 用逐帧输出从 fa 起：ffmpeg -ss (fa/FPS) -i src 输出逐帧，起始帧可能 ±1，以 f%05d 序号反推并校验白芯
    cmd = ["ffmpeg", "-v", "error", "-ss", "%.4f" % (fa / FPS), "-i", src,
           "-vf", "scale=%d:%d" % (W, H), "-frames:v", str(fb - fa + 1),
           "-pix_fmt", "yuvj420p", "-q:v", "2", "-y", os.path.join(out_dir, "f%05d.jpg")]
    subprocess.run(cmd, check=True)
    files = sorted(os.listdir(out_dir))
    rows = []
    for i, fn in enumerate(files):
        fr = fa + i
        a = np.asarray(Image.open(os.path.join(out_dir, fn)).convert("RGB"))
        band = a[SUB_Y0:SUB_Y1, :, :]
        mn = band.min(axis=2)
        px = int((mn > WHITE_MIN).sum())
        luma = float(a.mean())
        rows.append((fr, px, round(luma, 1)))
    feat = json.load(open(os.path.join(ROOT, "索引", "音画特征", "ep%02d.json" % ep), encoding="utf-8"))
    rms = feat["rms50_db"]

    def rms_at(fr):
        idx = int(round(fr / FPS * 20))
        return rms[idx] if 0 <= idx < len(rms) else None

    on = [r[0] for r in rows if r[1] >= 12]
    intervals = []
    if on:
        s = p = on[0]
        for f in on[1:]:
            if f - p <= 2:
                p = f
            else:
                intervals.append((s, p)); s = p = f
        intervals.append((s, p))
    res = {"tag": tag, "ep": ep, "fps": FPS, "range_frames": [fa, fb],
           "sub_intervals": intervals,
           "frames": [{"f": r[0], "t": round(r[0] / FPS, 3), "sub_px": r[1], "luma": r[2],
                       "rms_db": rms_at(r[0])} for r in rows]}
    outj = os.path.join(out_dir, "analysis.json")
    json.dump(res, open(outj, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("== %s ep%02d f%d-%d subtitle intervals (frame):" % (tag, ep, fa, fb))
    for s, e in intervals:
        print("   f%d-f%d  %.2f-%.2f s" % (s, e, s / FPS, e / FPS))
    # 声音起音/谷底：50ms RMS 打印每 0.2s 摘要（快扫）
    print("-- time: rms50dB (every 3rd win) --")
    ff = res["frames"]
    line = []
    for r in ff:
        if r["f"] % 3 == 0:
            line.append("%.1f:%s" % (r["t"], r["rms_db"]))
    print(" ".join(line))
    if make_tile:
        make_tiles(ep, tag, res, out_dir)
    return res, out_dir


def make_tiles(ep, tag, res, out_dir):
    """270px 逐帧 tile：每页 8 列 × 3 行；用于候选点 ±12 帧核对。"""
    font = ImageFont.truetype(FONT, 14)
    cols = 8
    items = list(res["frames"])
    per = cols * 3
    for pi in range(0, len(items), per):
        page = items[pi:pi + per]
        rows_n = (len(page) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * W, rows_n * (H + 30)), (235, 232, 228))
        d = ImageDraw.Draw(sheet)
        for i, r in enumerate(page):
            p = os.path.join(out_dir, "f%05d.jpg" % (i + 1 + pi))
            if not os.path.exists(p):
                continue
            im = Image.open(p).convert("RGB")
            x = (i % cols) * W
            y = (i // cols) * (H + 30)
            sheet.paste(im, (x, y))
            d.text((x + 3, y + H + 2), "f%d t%.2f px%d r%s" % (r["f"], r["t"], r["sub_px"], r["rms_db"]), font=font, fill=(10, 10, 10))
        tp = os.path.join(out_dir, "tile_%02d.jpg" % (pi // per))
        sheet.save(tp, quality=88)
        print("TILE", tp)


if __name__ == "__main__":
    args = sys.argv[1:]
    ep = int(args[args.index("--ep") + 1])
    t0 = float(args[args.index("--t0") + 1])
    t1 = float(args[args.index("--t1") + 1])
    tag = args[args.index("--tag") + 1] if "--tag" in args else "O"
    tile = "--tile" in args
    analyze(ep, t0, t1, tag, make_tile=tile)
