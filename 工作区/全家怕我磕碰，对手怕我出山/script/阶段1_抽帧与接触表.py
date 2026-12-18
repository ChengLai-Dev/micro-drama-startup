# -*- coding: utf-8 -*-
# 阶段1-C 抽帧与接触表（供看片/全局理解，不用于选切点）
# 用法: python script\阶段1_抽帧与接触表.py [--ep 82,83,...] [--force]
# 输出:
#   中间产物\1fps\epNN\fNNNN.jpg         每集 1fps 帧（360x640）
#   中间产物\接触表\epNN_1fps_KK.jpg      1fps 逐秒接触表（6列x5行，每帧 270x480，标注秒数）
#   中间产物\镜头中帧\epNN\shotNNN.jpg    每镜头中帧（540x960）
#   中间产物\接触表\epNN_镜头表_KK.jpg     镜头接触表（仅定位场景）
import json
import os
import re
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT, "原片")
SHOT_DIR = os.path.join(ROOT, "索引", "镜头表")
MID_DIR = os.path.join(ROOT, "中间产物")
FPS1_DIR = os.path.join(MID_DIR, "1fps")
SHOTMID_DIR = os.path.join(MID_DIR, "镜头中帧")
SHEET_DIR = os.path.join(MID_DIR, "接触表")
FONT_PATH = r"C:\Windows\Fonts\msyh.ttc"
COLS = 6
ROWS = 5


def discover_eps():
    eps = []
    for name in os.listdir(SRC_DIR):
        m = re.match(r"^第(\d+)集\.mp4$", name, re.I)
        if m:
            eps.append(int(m.group(1)))
    return sorted(set(eps))


def make_sheet(items, out_png, cell_w, cell_h, label_h=34, font_size=24):
    """items: list of (label, image_path)"""
    if not items:
        return
    font = ImageFont.truetype(FONT_PATH, font_size)
    cw, ch = cell_w, cell_h + label_h
    n = len(items)
    for page_start in range(0, n, COLS * ROWS):
        page = items[page_start:page_start + COLS * ROWS]
        rows = (len(page) + COLS - 1) // COLS
        sheet = Image.new("RGB", (COLS * cw, rows * ch), (235, 232, 228))
        d = ImageDraw.Draw(sheet)
        for i, (label, p) in enumerate(page):
            if not os.path.exists(p):
                continue
            im = Image.open(p).convert("RGB").resize((cell_w, cell_h), Image.LANCZOS)
            x, y = (i % COLS) * cw, (i // COLS) * ch
            sheet.paste(im, (x, y))
            d.text((x + 6, y + cell_h + 4), label, font=font, fill=(15, 15, 15))
        k = page_start // (COLS * ROWS)
        suffix = "_%02d" % k if n > COLS * ROWS else ""
        path = out_png.replace(".jpg", "%s.jpg" % suffix)
        sheet.save(path, quality=85)


def extract_1fps(ep, force=False):
    out_dir = os.path.join(FPS1_DIR, "ep%02d" % ep)
    done_flag = os.path.join(out_dir, "_done")
    if os.path.exists(done_flag) and not force:
        return out_dir
    os.makedirs(out_dir, exist_ok=True)
    src = os.path.join(SRC_DIR, "第%d集.mp4" % ep)
    cmd = ["ffmpeg", "-v", "error", "-i", src, "-vf", "fps=1,scale=360:640",
           "-q:v", "4", "-y", os.path.join(out_dir, "f%04d.jpg")]
    subprocess.run(cmd, check=True)
    open(done_flag, "w").close()
    return out_dir


def build_1fps_sheet(ep):
    d = os.path.join(FPS1_DIR, "ep%02d" % ep)
    files = sorted(f for f in os.listdir(d) if f.startswith("f") and f.endswith(".jpg"))
    items = []
    for i, f in enumerate(files):
        items.append(("%ds" % i, os.path.join(d, f)))
    make_sheet(items, os.path.join(SHEET_DIR, "ep%02d_1fps.jpg" % ep), 270, 480, font_size=22)


def extract_shot_mids(ep, force=False):
    src = os.path.join(SRC_DIR, "第%d集.mp4" % ep)
    with open(os.path.join(SHOT_DIR, "ep%02d.json" % ep), encoding="utf-8") as f:
        table = json.load(f)
    out_dir = os.path.join(SHOTMID_DIR, "ep%02d" % ep)
    done_flag = os.path.join(out_dir, "_done")
    if os.path.exists(done_flag) and not force:
        return out_dir, table
    if force and os.path.exists(done_flag):
        for f in os.listdir(out_dir):
            if f.endswith(".jpg"):
                os.remove(os.path.join(out_dir, f))
    os.makedirs(out_dir, exist_ok=True)
    mids = [s["start_frame"] + max(0, (s["len_frames"] - 1) // 2) for s in table["shots"]]
    expr = "+".join("eq(n\\,%d)" % m for m in mids)
    cmd = ["ffmpeg", "-v", "error", "-i", src,
           "-vf", "select='%s',scale=540:960" % expr, "-vsync", "0", "-q:v", "4",
           "-y", os.path.join(out_dir, "shot%03d.jpg")]
    subprocess.run(cmd, check=True)
    open(done_flag, "w").close()
    return out_dir, table


def build_shot_sheet(ep, out_dir, table):
    items = []
    for i, s in enumerate(table["shots"]):
        p = os.path.join(out_dir, "shot%03d.jpg" % (i + 1))
        items.append(("#%d %.1fs %df" % (s["index"], s["start_s"], s["len_frames"]), p))
    make_sheet(items, os.path.join(SHEET_DIR, "ep%02d_镜头表.jpg" % ep), 270, 480, font_size=20)


def main():
    args = sys.argv[1:]
    force = "--force" in args
    if "--ep" in args:
        eps = [int(x) for x in args[args.index("--ep") + 1].split(",")]
    else:
        eps = discover_eps()
    os.makedirs(SHEET_DIR, exist_ok=True)
    for ep in eps:
        extract_1fps(ep, force)
        build_1fps_sheet(ep)
        out_dir, table = extract_shot_mids(ep, force)
        build_shot_sheet(ep, out_dir, table)
        print("ep%02d 1fps+shots(%d) sheets done" % (ep, table["shot_count"]), flush=True)
    print("DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
