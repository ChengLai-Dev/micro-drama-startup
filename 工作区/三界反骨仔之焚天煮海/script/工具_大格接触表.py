# -*- coding: utf-8 -*-
# 大格接触表：把 中间产物\1fps\epNN 的 1fps 帧按 3x3 拼成 1920x1080 可读字幕的大图
# 用法: python script\工具_大格接触表.py --ep 27 [--start 0] [--end 80]
import os
import sys
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FR_DIR = os.path.join(ROOT, "中间产物", "1fps")
OUT_DIR = os.path.join(ROOT, "中间产物", "大格接触表")
COLS, ROWS = 3, 3
CW, CH, LH = 640, 360, 30
FONT = r"C:\Windows\Fonts\msyh.ttc"


def main():
    args = sys.argv[1:]
    ep = int(args[args.index("--ep") + 1])
    start = int(args[args.index("--start") + 1]) if "--start" in args else 0
    end = int(args[args.index("--end") + 1]) if "--end" in args else 10 ** 6
    d = os.path.join(FR_DIR, "ep%02d" % ep)
    files = sorted(f for f in os.listdir(d) if f.startswith("f") and f.endswith(".jpg"))
    items = []
    for i, f in enumerate(files):
        if start <= i <= end:
            items.append((i, os.path.join(d, f)))
    os.makedirs(OUT_DIR, exist_ok=True)
    font = ImageFont.truetype(FONT, 22)
    per = COLS * ROWS
    for p in range(0, len(items), per):
        page = items[p:p + per]
        sheet = Image.new("RGB", (COLS * CW, ROWS * (CH + LH)), (20, 20, 20))
        dr = ImageDraw.Draw(sheet)
        for k, (sec, path) in enumerate(page):
            im = Image.open(path).convert("RGB").resize((CW, CH), Image.LANCZOS)
            x, y = (k % COLS) * CW, (k // COLS) * (CH + LH)
            sheet.paste(im, (x, y))
            dr.text((x + 6, y + CH + 3), "ep%02d %ds" % (ep, sec), font=font, fill=(255, 255, 0))
        out = os.path.join(OUT_DIR, "ep%02d_%03d.jpg" % (ep, page[0][0]))
        sheet.save(out, quality=88)
        print("SHEET", out, "secs", page[0][0], "-", page[-1][0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
