# -*- coding: utf-8 -*-
# 阶段4 候选点 ±12 帧逐帧 tile（本剧 30fps；270px 逐帧 6列x5行一页）
# 用法: python script\阶段4_O定帧_tile.py --ep 1 --fa 1226 --fb 1250 --tag O01_IN
# 输出: 中间产物\定帧_tile\<tag>.jpg  并打印逐帧白芯px/RMS 摘要
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT, "原片")
OUT_DIR = os.path.join(ROOT, "中间产物", "定帧_tile")
TMP = r"D:\Code\temp\hh_otile"
FONT = r"C:\Windows\Fonts\msyh.ttc"
FPS = 30
W, H = 270, 480
SUB_Y0, SUB_Y1 = int(1320 * H / 1922), int(1400 * H / 1922)
WHITE_MIN = 225
COLS = 6
ROWS = 5


def main():
    args = sys.argv[1:]
    ep = int(args[args.index("--ep") + 1])
    fa = int(args[args.index("--fa") + 1])
    fb = int(args[args.index("--fb") + 1])
    tag = args[args.index("--tag") + 1]
    src = os.path.join(SRC_DIR, "第%d集.mp4" % ep)
    out = os.path.join(TMP, tag)
    os.makedirs(out, exist_ok=True)
    for f in os.listdir(out):
        os.remove(os.path.join(out, f))
    expr = "select='between(n\\,%d\\,%d)',scale=%d:%d" % (fa, fb, W, H)
    subprocess.run(["ffmpeg", "-v", "error", "-i", src, "-vf", expr, "-vsync", "0",
                    "-q:v", "2", "-y", os.path.join(out, "f%03d.jpg")], check=True)
    files = sorted(os.listdir(out))
    n = fb - fa + 1
    assert len(files) == n, "frame count mismatch %d vs %d" % (len(files), n)
    feat = json.load(open(os.path.join(ROOT, "索引", "音画特征", "ep%02d.json" % ep), encoding="utf-8"))
    rms = feat["rms50_db"]

    def rms_at(fr):
        idx = int(round(fr / FPS * 20))
        return rms[idx] if 0 <= idx < len(rms) else None

    font = ImageFont.truetype(FONT, 16)
    items = []
    for i, fn in enumerate(files):
        fr = fa + i
        a = np.asarray(Image.open(os.path.join(out, fn)).convert("RGB"))
        band = a[SUB_Y0:SUB_Y1, :, :]
        px = int((band.min(axis=2) > WHITE_MIN).sum())
        items.append((fr, os.path.join(out, fn), px, rms_at(fr)))
    per = COLS * ROWS
    os.makedirs(OUT_DIR, exist_ok=True)
    for pi in range(0, len(items), per):
        page = items[pi:pi + per]
        rows_n = (len(page) + COLS - 1) // COLS
        sheet = Image.new("RGB", (COLS * W, rows_n * (H + 30)), (235, 232, 228))
        d = ImageDraw.Draw(sheet)
        for i, (fr, p, px, r) in enumerate(page):
            im = Image.open(p).convert("RGB")
            x = (i % COLS) * W
            y = (i // COLS) * (H + 30)
            sheet.paste(im, (x, y))
            d.text((x + 2, y + H + 3), "f%d %.2fs px%d r%s" % (fr, fr / FPS, px, r), font=font, fill=(10, 10, 10))
        suffix = "" if pi == 0 else "_%d" % (pi // per)
        tp = os.path.join(OUT_DIR, "%s%s.jpg" % (tag, suffix))
        sheet.save(tp, quality=88)
        print("TILE", tp)
    print(" ".join("f%d:px%d:r%s" % (fr, px, r) for fr, _, px, r in items))


if __name__ == "__main__":
    main()
