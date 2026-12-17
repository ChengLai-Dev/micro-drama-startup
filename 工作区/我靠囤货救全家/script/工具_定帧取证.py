# -*- coding: utf-8 -*-
# 阶段4 定帧取证工具：三证（RMS 气口 / 逐帧字幕亮帧与落幕 / 逐帧口型 tile）
# 用法:
#   python script\工具_定帧取证.py rms  --ep 1 --start 20 --end 26
#   python script\工具_定帧取证.py sub  --ep 1 --start 20 --end 26 [--json out.json]
#   python script\工具_定帧取证.py tile --ep 1 --start 20 --end 26 --out 中间产物\定帧\ep01_20_26.jpg [--cols 8]
# 说明:
#   rms : 50ms 窗 RMS(dB) 序列（来自 索引\音画特征\epNN.json 的 rms50_db），每行 10 窗（0.5s）
#   sub : 逐帧量字幕带(y 1320-1500)白芯(min(rgb)>225)行范围/宽度/像素数，输出每帧状态与变化点
#   tile: 逐帧（25fps 每帧一格，270x480，带帧号/时间标注）拼图，供人工逐帧裁定口型与闪帧
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT, "原片")
FEAT_DIR = os.path.join(ROOT, "索引", "音画特征")
TMP_DIR = r"D:\Code\temp\wktj_dingzhen"
FPS = 24.0
FONT_PATH = r"C:\Windows\Fonts\msyh.ttc"
CROP_Y = 1100
CROP_H = 300
WHITE_MIN = 225


def load_rms(ep):
    p = os.path.join(FEAT_DIR, "ep%02d.json" % ep)
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def cmd_rms(args):
    ep = int(args[args.index("--ep") + 1])
    start = float(args[args.index("--start") + 1])
    end = float(args[args.index("--end") + 1])
    ft = load_rms(ep)
    rms = ft["rms50_db"]
    i0 = int(round(start / 0.05))
    i1 = int(round(end / 0.05))
    print("ep%02d 50ms RMS dB [%.2f, %.2f] (index=起始秒; 每行10窗=0.5s)" % (ep, start, end))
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
    vf = "crop=1080:%d:0:%d" % (CROP_H, CROP_Y)
    cmd = ["ffmpeg", "-v", "error", "-ss", "%.3f" % start, "-t", "%.3f" % dur, "-i", src,
           "-vf", vf, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        print(r.stderr.decode("utf-8", "ignore"))
        return 1
    buf = r.stdout
    frame_bytes = 1080 * CROP_H * 3
    n = len(buf) // frame_bytes
    f0 = int(round(start * FPS))
    frames = []
    for k in range(n):
        a = np.frombuffer(buf, dtype=np.uint8, count=frame_bytes, offset=k * frame_bytes)
        a = a.reshape(CROP_H, 1080, 3)
        mn = a.min(axis=2)
        white = mn > WHITE_MIN
        rows = white.sum(axis=1)
        ys = np.where(rows >= 25)[0]
        info = {"frame": f0 + k, "t": round((f0 + k) / FPS, 2), "has": 0,
                "y0": None, "y1": None, "h": None, "w": None, "px": 0,
                "x0": None, "x1": None}
        if len(ys):
            # 聚成行带（间隙 <=4 行合并），只认符合字幕带特征的行带：高 55-78、y0 绝对 1352-1372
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
                if 62 <= h <= 82 and 1240 <= abs_y0 <= 1290:
                    sub = white[b0:b1 + 1]
                    xs = np.where(sub.any(axis=0))[0]
                    px = int(sub.sum())
                    if len(xs) and px >= 600:
                        w = int(xs.max() - xs.min() + 1)
                        if w >= 80:
                            cands.append((b0, b1, h, int(xs.min()), int(xs.max()), w, px))
            if cands:
                # 取白芯像素最多的候选带
                b0, b1, h, x0, x1, w, px = max(cands, key=lambda c: c[6])
                info.update({"has": 1, "y0": int(b0 + CROP_Y), "y1": int(b1 + CROP_Y), "h": h,
                             "x0": x0, "x1": x1, "w": w, "px": px})
        frames.append(info)
    # 打印逐帧
    for fr in frames:
        print("f%05d %6.2fs %s h=%s w=%s px=%5d x=[%s,%s]" % (
            fr["frame"], fr["t"], "SUB" if fr["has"] else "---", fr["h"], fr["w"], fr["px"],
            fr.get("x0"), fr.get("x1")))
    # 变化点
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
    start = float(args[args.index("--start") + 1])
    end = float(args[args.index("--end") + 1])
    out = args[args.index("--out") + 1]
    cols = int(args[args.index("--cols") + 1]) if "--cols" in args else 8
    src = os.path.join(SRC_DIR, "第%d集.mp4" % ep)
    tmp = os.path.join(TMP_DIR, "tile_ep%02d" % ep)
    os.makedirs(tmp, exist_ok=True)
    for f in os.listdir(tmp):
        try:
            os.remove(os.path.join(tmp, f))
        except OSError:
            pass
    # 按帧号精确取帧: -ss 到略早处再 select 不行，用 -ss start -t dur 解码全帧写 jpg
    dur = end - start
    cmd = ["ffmpeg", "-v", "error", "-ss", "%.3f" % start, "-t", "%.3f" % dur, "-i", src,
           "-vf", "scale=270:480", "-q:v", "3", "-y", os.path.join(tmp, "f%05d.jpg")]
    subprocess.run(cmd, check=True)
    files = sorted(os.listdir(tmp))
    f0 = int(round(start * FPS))
    font = ImageFont.truetype(FONT_PATH, 20)
    cw, chh, lh = 270, 480, 28
    per_page = cols * 5
    for p in range(0, len(files), per_page):
        page = files[p:p + per_page]
        rows = (len(page) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * cw, rows * (chh + lh)), (235, 232, 228))
        d = ImageDraw.Draw(sheet)
        for i, f in enumerate(page):
            idx = p + i
            fr = f0 + idx
            im = Image.open(os.path.join(tmp, f)).convert("RGB")
            x, y = (i % cols) * cw, (i // cols) * (chh + lh)
            sheet.paste(im, (x, y))
            d.text((x + 4, y + chh + 2), "#%d %.2fs" % (fr, fr / FPS), font=font, fill=(10, 10, 10))
        base, ext = os.path.splitext(out)
        path = out if len(files) <= per_page else "%s_%02d%s" % (base, p // per_page, ext)
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        sheet.save(path, quality=86)
        print("TILE ->", path)
    print("frames=%d f0=%d f_last=%d" % (len(files), f0, f0 + len(files) - 1))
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
