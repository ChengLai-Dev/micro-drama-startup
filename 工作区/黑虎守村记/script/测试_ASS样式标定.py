# -*- coding: utf-8 -*-
# ASS 字幕样式标定：用 libass 实际渲染测白芯行高/位置，反推 Fontsize/MarginV 匹配原片
# 本剧实测（分析\原字幕白芯测量.json，ep1-3 采样 59 帧）：白芯字高中位 49（p10-p90 47-50），字幕带 y1337-1385
# 双字幕（审核片/看片版）：解说字幕白芯底边目标 = 原字幕白芯顶边 1337 上方 8-9px → 约 1328-1329
# 用法: python script\测试_ASS样式标定.py --text "比如这一句" --sizes 64,68,72 --marginvs 520,540,560
import os, subprocess, sys
import numpy as np
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TDIR = os.path.join(ROOT, "中间产物", "字幕测试")
W, H = 1080, 1922
ASS_HEAD = """[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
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
        f.write(ASS_HEAD.format(w=W, h=H, fs=fs, outline=outline, mv=mv, text=text))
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
    text = args[args.index("--text") + 1] if "--text" in args else "集市上屠夫要当众杀一条大狗"
    sizes = [int(x) for x in args[args.index("--sizes") + 1].split(",")] if "--sizes" in args else [64, 68, 72]
    mvs = [int(x) for x in args[args.index("--marginvs") + 1].split(",")] if "--marginvs" in args else [520, 540, 560]
    outline = int(args[args.index("--outline") + 1]) if "--outline" in args else 4
    os.makedirs(TDIR, exist_ok=True)
    print("target: white_h ~49 (47-50), white bottom y~1328-1329 (above original sub top 1337)")
    for fs in sizes:
        for mv in mvs:
            print(measure(text, fs, outline, mv))
    return 0


if __name__ == "__main__":
    sys.exit(main())
