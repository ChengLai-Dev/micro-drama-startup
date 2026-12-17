# -*- coding: utf-8 -*-
# 句-画对照拼图：成片每句 N 取一帧（字幕已显示），拼 3x3 大图 + 句号/文本，供逐句内容核对
# 用法: python script\工具_句画对照拼图.py [--video 成片\审核片_V5.mp4] [--out 中间产物\句画对照]
import json
import os
import subprocess
import sys
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EDL = os.path.join(ROOT, "中间产物", "EDL_决策.json")
OUT_DIR = os.path.join(ROOT, "中间产物", "句画对照")
TMP = r"D:\Code\temp\sanjie_audit_frames"
COLS, ROWS = 3, 3
CW, CH, LH = 640, 360, 46
FONT = r"C:\Windows\Fonts\msyh.ttc"
FPS = 30


def main():
    args = sys.argv[1:]
    video = os.path.join(ROOT, args[args.index("--video") + 1] if "--video" in args else os.path.join("成片", "审核片_V5.mp4"))
    out_dir = os.path.join(ROOT, args[args.index("--out") + 1]) if "--out" in args else OUT_DIR
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(TMP, exist_ok=True)
    edl = json.load(open(EDL, encoding="utf-8"))
    items = []
    for sg in edl["segments"]:
        if sg["type"] != "N":
            continue
        t0 = sg["out_start_frame"] / FPS
        # 取该句 TTS 中段的画面（字幕在 t0+0.22 出现，取 t0+0.9s 通常已显示）
        t = t0 + min(0.95, max(0.45, sg["trim_s"] * 0.45))
        jpg = os.path.join(TMP, "%s.jpg" % sg["id"])
        subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.3f" % t, "-i", video, "-frames:v", "1",
                        "-vf", "scale=640:360", "-q:v", "3", "-y", jpg], check=True)
        items.append((sg["id"], sg["text"], t, jpg))
    font = ImageFont.truetype(FONT, 20)
    per = COLS * ROWS
    for p in range(0, len(items), per):
        page = items[p:p + per]
        sheet = Image.new("RGB", (COLS * CW, ROWS * (CH + LH)), (18, 18, 18))
        dr = ImageDraw.Draw(sheet)
        for k, (sid, text, t, jpg) in enumerate(page):
            x, y = (k % COLS) * CW, (k // COLS) * (CH + LH)
            im = Image.open(jpg).convert("RGB")
            sheet.paste(im, (x, y))
            dr.text((x + 6, y + CH + 2), "%s %.1fs  %s" % (sid, t, text), font=font, fill=(255, 240, 120))
        out = os.path.join(out_dir, "句画对照_%02d.jpg" % (p // per + 1))
        sheet.save(out, quality=88)
        print("SHEET", out)
    print("total N =", len(items))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
