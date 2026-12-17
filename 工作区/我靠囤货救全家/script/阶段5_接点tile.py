# -*- coding: utf-8 -*-
# 成片接点抽帧拼图：对 EDL 中每个 O 段的入点/出点各抽 4 帧（±12/±8 附近）拼 4x2 tile，供人眼裁定接点
# 用法: python script\阶段5_接点tile.py --video 成片\审核片_V1.mp4 --outdir 中间产物\定帧
import json
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTP = r"C:\Windows\Fonts\msyh.ttc"


def grab(video, frame, out_jpg):
    t = frame / 24.0
    subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.4f" % max(0.0, t - 0.001), "-i", video,
                    "-frames:v", "1", "-vf", "scale=270:480", "-q:v", "2", "-y", out_jpg], check=True)


def main():
    args = sys.argv[1:]
    video = os.path.join(ROOT, args[args.index("--video") + 1]) if "--video" in args else os.path.join(ROOT, "成片", "审核片_V1.mp4")
    outdir = os.path.join(ROOT, args[args.index("--outdir") + 1]) if "--outdir" in args else os.path.join(ROOT, "中间产物", "定帧")
    edl = json.load(open(os.path.join(ROOT, "中间产物", "EDL_决策.json"), encoding="utf-8"))
    tmp = r"D:\Code\temp\wktj_joint"
    os.makedirs(tmp, exist_ok=True)
    font = ImageFont.truetype(FONTP, 18)
    cw, ch, lh = 270, 480, 26
    for sg in edl["segments"]:
        if sg["type"] != "O":
            continue
        s = sg["out_start_frame"]
        e = sg["exit_frame_excl"]
        fs = [s - 12, s - 6, s, s + 6, e - 13, e - 7, e - 1, e + 5]
        tiles = []
        for f in fs:
            if f < 0 or f >= edl["total_frames"]:
                tiles.append((f, None))
                continue
            jpg = os.path.join(tmp, "%s_%05d.jpg" % (sg["id"], f))
            grab(video, f, jpg)
            tiles.append((f, jpg))
        sheet = Image.new("RGB", (cw * 4, (ch + lh) * 2), (235, 232, 228))
        d = ImageDraw.Draw(sheet)
        for i, (f, p) in enumerate(tiles):
            x, y = (i % 4) * cw, (i // 4) * (ch + lh)
            if p and os.path.exists(p):
                sheet.paste(Image.open(p).convert("RGB").resize((cw, ch)), (x, y))
            d.text((x + 4, y + ch + 2), "%s f%d %.2fs" % (sg["id"], f, f / 24.0), font=font, fill=(10, 10, 10))
        out = os.path.join(outdir, "接点_%s.jpg" % sg["id"])
        sheet.save(out, quality=86)
        print("TILE ->", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
