# -*- coding: utf-8 -*-
# ASS 字幕样式标定：用 libass 实际渲染测白芯行高/位置，反推 Fontsize/MarginV 匹配原片
# 目标（实拍原字幕白芯，ep01 采样）：white_h 中位 71（y1250–1320）；解说字幕白芯底边目标 1241（原字幕顶上方 9px）
# 用法: python script\测试_ASS样式标定.py --text "楚家这个小丫头" --sizes 96,100,104 --marginvs 660,670
import os, subprocess, sys
import numpy as np
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TDIR = os.path.join(ROOT, "中间产物", "字幕测试")
W, H = 1080, 1920
ASS_HEAD = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Microsoft YaHei,{fs},&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,{outline},0,2,60,60,{mv},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:01.00,Default,,0,0,0,,{text}
"""


def measure(text, fs, outline, mv):
    ass_path = os.path.join(TDIR, "test.ass")
    with open(ass_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(ASS_HEAD.format(fs=fs, outline=outline, mv=mv, text=text))
    png = os.path.join(TDIR, "test.png")
    cmd = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=%dx%d:d=1" % (W, H),
           "-vf", "subtitles=test.ass:fontsdir=../../字体", "-frames:v", "1", "-y", png]
    r = subprocess.run(cmd, cwd=TDIR, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        print("ffmpeg fail:", r.stderr[:400])
        return None
    a = np.asarray(Image.open(png).convert("RGB"))
    mn = a.min(axis=2)
    white = mn > 225
    rows = white.sum(axis=1)
    ys = np.where(rows >= 25)[0]
    if len(ys) == 0:
        return {"fs": fs, "mv": mv, "h": None}
    y0, y1 = int(ys.min()), int(ys.max())
    sub = white[y0:y1 + 1]
    xs = np.where(sub.any(axis=0))[0]
    return {"fs": fs, "mv": mv, "outline": outline, "white_y0": y0, "white_y1": y1, "white_h": y1 - y0 + 1,
            "white_x0": int(xs.min()), "white_x1": int(xs.max()), "white_w": int(xs.max() - xs.min() + 1)}


def main():
    args = sys.argv[1:]
    text = args[args.index("--text") + 1] if "--text" in args else "楚家这个小丫头"
    sizes = [int(x) for x in args[args.index("--sizes") + 1].split(",")] if "--sizes" in args else [96, 100, 104]
    mvs = [int(x) for x in args[args.index("--marginvs") + 1].split(",")] if "--marginvs" in args else [660, 670]
    outline = int(args[args.index("--outline") + 1]) if "--outline" in args else 4
    os.makedirs(TDIR, exist_ok=True)
    print("target: white_h ~71 (65-72), white bottom y=1241")
    for fs in sizes:
        for mv in mvs:
            print(measure(text, fs, outline, mv))
    return 0


if __name__ == "__main__":
    sys.exit(main())
