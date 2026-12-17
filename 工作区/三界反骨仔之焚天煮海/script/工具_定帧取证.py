# -*- coding: utf-8 -*-
# 阶段4 定帧取证工具（三界反骨仔之焚天煮海，30fps / 1920x1080 / 原字幕白芯 y~911-957）
# 用法:
#   python script\工具_定帧取证.py rms  --ep 1 --start 20 --end 26
#   python script\工具_定帧取证.py sub  --ep 1 --start 20 --end 26 [--json out.json]
#   python script\工具_定帧取证.py tile --ep 1 --frame0 600 --frame1 680 --out 中间产物\定帧\ep01_600_680.jpg [--cols 8]
# 说明:
#   rms : 50ms 窗 RMS(dB) 序列（来自 索引\音画特征\epNN.json 的 rms50_db），每行 10 窗（0.5s）
#   sub : 逐帧量字幕带白芯(min(rgb)>225)行范围/宽度/像素数，输出每帧状态与变化点（--start/--end 为秒）
#   tile: 逐帧（30fps，按帧号精确 select n）拼图，270x480 每格，带帧号/时间标注
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT, "原片")
FEAT_DIR = os.path.join(ROOT, "索引", "音画特征")
TMP_DIR = r"D:\Code\temp\sanjie_dingzhen"
FPS = 30.0
FONT_PATH = r"C:\Windows\Fonts\msyh.ttc"
CROP_Y = 850
CROP_H = 200
WHITE_MIN = 225


def load_feat(ep):
    p = os.path.join(FEAT_DIR, "ep%02d.json" % ep)
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def cmd_rms(args):
    ep = int(args[args.index("--ep") + 1])
    start = float(args[args.index("--start") + 1])
    end = float(args[args.index("--end") + 1])
    ft = load_feat(ep)
    rms = ft["rms50_db"]
    i0 = int(round(start / 0.05))
    i1 = int(round(end / 0.05))
    print("ep%02d dur=%.2fs 50ms RMS dB [%.2f, %.2f] (index=起始秒; 每行10窗=0.5s)" % (ep, ft["duration"], start, end))
    for i in range(i0, min(i1, len(rms)), 10):
        t = i * 0.05
        row = rms[i:i + 10]
        s = " ".join("%6.1f" % v for v in row)
        print("%6.2fs |%s" % (t, s))
    return 0


def cmd_sub(args):
    ep = int(args[args.index("--ep") + 1])
    start = float(args[args.index("--start") + 1])
    end = float(args[args.index("--end") + 1])
    out_json = args[args.index("--json") + 1] if "--json" in args else None
    src = os.path.join(SRC_DIR, "第%d集.mp4" % ep)
    dur = end - start
    vf = "crop=1920:%d:0:%d" % (CROP_H, CROP_Y)
    cmd = ["ffmpeg", "-v", "error", "-ss", "%.3f" % start, "-t", "%.3f" % dur, "-i", src,
           "-vf", vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        print(r.stderr.decode("utf-8", "ignore"))
        return 1
    buf = r.stdout
    frame_bytes = 1920 * CROP_H * 3
    n = len(buf) // frame_bytes
    f0 = int(round(start * FPS))
    frames = []
    for k in range(n):
        a = np.frombuffer(buf, dtype=np.uint8, count=frame_bytes, offset=k * frame_bytes)
        a = a.reshape(CROP_H, 1920, 3)
        mn = a.min(axis=2)
        white = mn > WHITE_MIN
        rows = white.sum(axis=1)
        ys = np.where(rows >= 25)[0]
        info = {"frame": f0 + k, "t": round((f0 + k) / FPS, 2), "has": 0,
                "y0": None, "y1": None, "h": None, "w": None, "px": 0,
                "x0": None, "x1": None}
        if len(ys):
            bands = []
            s0 = ys[0]
            p = ys[0]
            for y in ys[1:]:
                if y - p <= 4:
                    p = y
                else:
                    bands.append((s0, p))
                    s0 = y
                    p = y
            bands.append((s0, p))
            cands = []
            for (b0, b1) in bands:
                h = int(b1 - b0 + 1)
                abs_y0 = int(b0 + CROP_Y)
                if 38 <= h <= 62 and 900 <= abs_y0 <= 965:
                    sub = white[b0:b1 + 1]
                    xs = np.where(sub.any(axis=0))[0]
                    px = int(sub.sum())
                    if len(xs) and px >= 400:
                        w = int(xs.max() - xs.min() + 1)
                        if w >= 80:
                            cands.append((b0, b1, h, int(xs.min()), int(xs.max()), w, px))
            if cands:
                b0, b1, h, x0, x1, w, px = max(cands, key=lambda c: c[6])
                info.update({"has": 1, "y0": int(b0 + CROP_Y), "y1": int(b1 + CROP_Y), "h": h,
                             "x0": x0, "x1": x1, "w": w, "px": px})
        frames.append(info)
    for fr in frames:
        print("f%05d %6.2fs %s h=%s w=%s px=%5d x=[%s,%s]" % (
            fr["frame"], fr["t"], "SUB" if fr["has"] else "---", fr["h"], fr["w"], fr["px"],
            fr.get("x0"), fr.get("x1")))
    print("---- 变化点(has 切换 / w 变化>15% / px 变化>30%) ----")
    for i in range(1, n):
        a, b = frames[i - 1], frames[i]
        ch = False
        if a["has"] != b["has"]:
            ch = True
        elif a["has"] and b["has"]:
            if a["w"] and abs(b["w"] - a["w"]) / max(a["w"], 1) > 0.15:
                ch = True
            elif a["px"] and abs(b["px"] - a["px"]) / max(a["px"], 1) > 0.30:
                ch = True
        if ch:
            print("  change @ f%05d %.2fs: %s(h=%s w=%s px=%s) -> %s(h=%s w=%s px=%s)" % (
                b["frame"], b["t"], "S" if a["has"] else "-", a["h"], a["w"], a["px"],
                "S" if b["has"] else "-", b["h"], b["w"], b["px"]))
    if out_json:
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump({"ep": ep, "start": start, "end": end, "fps": FPS, "frames": frames},
                      f, ensure_ascii=False, indent=2)
        print("JSON ->", out_json)
    return 0


def cmd_tile(args):
    ep = int(args[args.index("--ep") + 1])
    frame0 = int(args[args.index("--frame0") + 1])
    frame1 = int(args[args.index("--frame1") + 1])  # inclusive
    out = args[args.index("--out") + 1]
    cols = int(args[args.index("--cols") + 1]) if "--cols" in args else 8
    src = os.path.join(SRC_DIR, "第%d集.mp4" % ep)
    tmp = os.path.join(TMP_DIR, "tile_ep%02d_%d_%d" % (ep, frame0, frame1))
    os.makedirs(tmp, exist_ok=True)
    for f in os.listdir(tmp):
        try:
            os.remove(os.path.join(tmp, f))
        except OSError:
            pass
    cmd = ["ffmpeg", "-v", "error", "-i", src,
           "-vf", "select='between(n\\,%d\\,%d)',scale=480:270" % (frame0, frame1),
           "-vsync", "0", "-q:v", "3", "-y", os.path.join(tmp, "f%05d.jpg")]
    subprocess.run(cmd, check=True)
    files = sorted(os.listdir(tmp))
    font = ImageFont.truetype(FONT_PATH, 20)
    cw, chh, lh = 480, 270, 28
    per_page = cols * 4
    for p in range(0, len(files), per_page):
        page = files[p:p + per_page]
        rows = (len(page) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * cw, rows * (chh + lh)), (235, 232, 228))
        d = ImageDraw.Draw(sheet)
        for i, f in enumerate(page):
            idx = p + i
            fr = frame0 + idx
            im = Image.open(os.path.join(tmp, f)).convert("RGB")
            x, y = (i % cols) * cw, (i // cols) * (chh + lh)
            sheet.paste(im, (x, y))
            d.text((x + 4, y + chh + 2), "#%d %.2fs" % (fr, fr / FPS), font=font, fill=(10, 10, 10))
        base, ext = os.path.splitext(out)
        path = out if len(files) <= per_page else "%s_%02d%s" % (base, p // per_page, ext)
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        sheet.save(path, quality=86)
        print("TILE ->", path)
    print("frames=%d f_frame0=%d f_last=%d" % (len(files), frame0, frame0 + len(files) - 1))
    return 0


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    sub = sys.argv[1]
    args = sys.argv[2:]
    if sub == "rms":
        return cmd_rms(args)
    if sub == "sub":
        return cmd_sub(args)
    if sub == "tile":
        return cmd_tile(args)
    print("unknown subcommand:", sub)
    return 1


if __name__ == "__main__":
    sys.exit(main())
