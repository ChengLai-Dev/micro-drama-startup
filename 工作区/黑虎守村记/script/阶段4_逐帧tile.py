# -*- coding: utf-8 -*-
# 阶段4 逐帧 tile：对指定集与帧区间出 270px 宽逐帧拼图（6 列），每帧标帧号/时间，
# 用于 O 段入出点 ±12 帧口型裁定（禁止 162px 小格）。
# 用法: python script\阶段4_逐帧tile.py --ep 5 --st 745 --en 765 --out 中间产物\定帧\O001_in.jpg
import argparse
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FPS = 30
COLS = 6
CELL_W, CELL_H = 270, 480
LABEL_H = 30
FONT_PATH = r"C:\Windows\Fonts\msyh.ttc"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ep", type=int, required=True)
    ap.add_argument("--st", type=int, required=True)
    ap.add_argument("--en", type=int, required=True, help="end exclusive")
    ap.add_argument("--out", required=True)
    ap.add_argument("--scale", default="270:480", help="W:H 输出尺寸，默认 270:480")
    args = ap.parse_args()
    w, h = [int(x) for x in args.scale.split(":")]
    src = os.path.join(ROOT, "原片", "第%d集.mp4" % args.ep)
    tmp_dir = os.path.join(r"D:\Code\temp\hhsc_tile", "ep%02d_%d_%d" % (args.ep, args.st, args.en))
    os.makedirs(tmp_dir, exist_ok=True)
    for f in os.listdir(tmp_dir):
        os.remove(os.path.join(tmp_dir, f))
    cmd = ["ffmpeg", "-v", "error", "-i", src,
           "-vf", "select='between(n\\,%d\\,%d)',scale=%d:%d" % (args.st, args.en - 1, w, h),
           "-vsync", "0", "-q:v", "2", "-y", os.path.join(tmp_dir, "c%05d.jpg")]
    subprocess.run(cmd, check=True)
    files = sorted(os.listdir(tmp_dir))
    font = ImageFont.truetype(FONT_PATH, 18)
    rows = (len(files) + COLS - 1) // COLS
    sheet = Image.new("RGB", (COLS * CELL_W, rows * (CELL_H + LABEL_H)), (235, 232, 228))
    d = ImageDraw.Draw(sheet)
    for i, f in enumerate(files):
        n = args.st + i
        im = Image.open(os.path.join(tmp_dir, f)).convert("RGB").resize((CELL_W, CELL_H), Image.LANCZOS)
        x, y = (i % COLS) * CELL_W, (i // COLS) * (CELL_H + LABEL_H)
        sheet.paste(im, (x, y))
        d.text((x + 4, y + CELL_H + 4), "f%d %.2fs" % (n, n / FPS), font=font, fill=(15, 15, 15))
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    sheet.save(args.out, quality=90)
    print("tile -> %s  frames=%d (%d..%d)" % (args.out, len(files), args.st, args.en - 1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
