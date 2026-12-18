# -*- coding: utf-8 -*-
# 阶段4 O 段入/出 ±12 帧逐帧 tile（精确帧号 select；320x180 格；7列）
# 输出: 中间产物\定帧\O*_in_tile.jpg、O*_out_tile.jpg（每个 O 两页）
import json
import os
import subprocess
import sys
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = os.path.join(ROOT, "中间产物")
OUT_DIR = os.path.join(TMP, "定帧")
SRC_DIR = os.path.join(ROOT, "原片")
FPS = 30
COLS = 7
ROWS = 4
CW, CH, LH = 320, 180, 24
FONT = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 16)


def grab(ep, f0, f1, tag):
    src = os.path.join(SRC_DIR, "第%d集.mp4" % ep)
    tmp = os.path.join(r"D:\Code\temp", "otile_%s_%d_%d" % (tag, ep, f0))
    os.makedirs(tmp, exist_ok=True)
    for f in os.listdir(tmp):
        os.remove(os.path.join(tmp, f))
    expr = "between(n\\,%d\\,%d)" % (f0, f1)
    cmd = ["ffmpeg", "-v", "error", "-i", src, "-vf", "select='%s',scale=%d:%d" % (expr, CW, CH),
           "-vsync", "0", "-q:v", "3", "-y", os.path.join(tmp, "f%04d.jpg")]
    subprocess.run(cmd, check=True)
    files = sorted(os.listdir(tmp))
    return tmp, files


def make_sheet(ep, f0, f1, out_jpg, tag):
    tmp, files = grab(ep, f0, f1, tag)
    n = len(files)
    rows = (n + COLS - 1) // COLS
    sheet = Image.new("RGB", (COLS * CW, rows * (CH + LH)), (235, 232, 228))
    d = ImageDraw.Draw(sheet)
    for i, fn in enumerate(files):
        fr = f0 + i
        im = Image.open(os.path.join(tmp, fn)).convert("RGB")
        x, y = (i % COLS) * CW, (i // COLS) * (CH + LH)
        sheet.paste(im, (x, y))
        d.text((x + 4, y + CH + 3), "f%d %.2fs %s" % (fr, fr / FPS, "<<<" if fn == files[0] else ""), font=FONT, fill=(10, 10, 10))
    sheet.save(out_jpg, quality=85)
    print("TILE ->", out_jpg, "frames=%d f%d-%d" % (n, f0, f1))


def main():
    edl = json.load(open(os.path.join(TMP, "EDL_决策.json"), encoding="utf-8"))
    os.makedirs(OUT_DIR, exist_ok=True)
    for s in edl["segments"]:
        if s["type"] != "O":
            continue
        ep = s["source"]["ep"]
        st = s["source"]["start_frame"]
        en = s["source"]["end_frame_excl"]
        make_sheet(ep, st - 12, st + 12, os.path.join(OUT_DIR, "%s_in_tile.jpg" % s["id"]), s["id"] + "_in")
        make_sheet(ep, en - 1 - 12, en - 1 + 12, os.path.join(OUT_DIR, "%s_out_tile.jpg" % s["id"]), s["id"] + "_out")
    return 0


if __name__ == "__main__":
    sys.exit(main())
