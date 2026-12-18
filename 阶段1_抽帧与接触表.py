# -*- coding: utf-8 -*-
# 阶段1-C 抽帧与接触表（供看片/全局理解，不用于选切点；通用：集数/源命名/宽高比自动适配）
# 用法: python 阶段1_抽帧与接触表.py [--drama-dir 工作区\<剧名>] [--ep 1,2,...] [--force]
# 输出:
#   中间产物\1fps\epNN\fNNNN.jpg         每集 1fps 帧（宽 360，等比缩放）
#   中间产物\接触表\epNN_1fps_KK.jpg      1fps 逐秒接触表（6列x5行，标秒数）
#   中间产物\镜头中帧\epNN\shotNNN.jpg    每镜头中帧（宽 540，等比缩放）
#   中间产物\接触表\epNN_镜头表_KK.jpg     镜头接触表（仅定位场景）
import argparse
import json
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
if os.path.join(REPO_ROOT, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(REPO_ROOT, "tools"))
from 剧配置 import resolve_drama_dir, discover_sources, probe_video, find_repo_root  # noqa: E402

try:
    REPO_ROOT = find_repo_root()
except SystemExit:
    pass

FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/System/Library/Fonts/PingFang.ttc",
]
COLS = 6
ROWS = 5


def load_font(size):
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def make_sheet(items, out_png, cell_w, cell_h, label_h=34, font_size=24):
    """items: list of (label, image_path)"""
    if not items:
        return
    font = load_font(font_size)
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


def extract_1fps(ep, src, out_root, force=False):
    out_dir = os.path.join(out_root, "1fps", "ep%02d" % ep)
    done_flag = os.path.join(out_dir, "_done")
    if os.path.exists(done_flag) and not force:
        return out_dir
    os.makedirs(out_dir, exist_ok=True)
    cmd = ["ffmpeg", "-v", "error", "-i", src, "-vf", "fps=1,scale=360:-2",
           "-q:v", "4", "-y", os.path.join(out_dir, "f%04d.jpg")]
    subprocess.run(cmd, check=True)
    open(done_flag, "w").close()
    return out_dir


def build_1fps_sheet(ep, out_root, cell_w, cell_h):
    d = os.path.join(out_root, "1fps", "ep%02d" % ep)
    files = sorted(f for f in os.listdir(d) if f.startswith("f") and f.endswith(".jpg"))
    items = [("%ds" % i, os.path.join(d, f)) for i, f in enumerate(files)]
    make_sheet(items, os.path.join(out_root, "接触表", "ep%02d_1fps.jpg" % ep),
               cell_w, cell_h, font_size=22)


def extract_shot_mids(ep, src, shot_dir, out_root, force=False):
    with open(os.path.join(shot_dir, "ep%02d.json" % ep), encoding="utf-8") as f:
        table = json.load(f)
    out_dir = os.path.join(out_root, "镜头中帧", "ep%02d" % ep)
    done_flag = os.path.join(out_dir, "_done")
    if os.path.exists(done_flag) and not force:
        return out_dir, table
    if force and os.path.exists(done_flag):
        for f in os.listdir(out_dir):
            if f.endswith(".jpg"):
                os.remove(os.path.join(out_dir, f))
    os.makedirs(out_dir, exist_ok=True)
    mids = [s["start_frame"] + max(0, (s["len_frames"] - 1) // 2) for s in table["shots"]]
    # 分批抽帧：select 表达式过长（镜头多的集）会让 ffmpeg 初始化滤镜失败
    batch = 25
    for b0 in range(0, len(mids), batch):
        chunk = mids[b0:b0 + batch]
        expr = "+".join("eq(n\\,%d)" % m for m in chunk)
        tmp_pattern = os.path.join(out_dir, "_b%04d_%%03d.jpg" % b0)
        cmd = ["ffmpeg", "-v", "error", "-i", src,
               "-vf", "select='%s',scale=540:-2" % expr, "-vsync", "0", "-q:v", "4",
               "-y", tmp_pattern]
        subprocess.run(cmd, check=True)
        for i in range(len(chunk)):
            tmp = os.path.join(out_dir, "_b%04d_%03d.jpg" % (b0, i + 1))
            final = os.path.join(out_dir, "shot%03d.jpg" % (b0 + i + 1))
            if os.path.exists(tmp):
                os.replace(tmp, final)
    open(done_flag, "w").close()
    return out_dir, table


def build_shot_sheet(ep, out_dir, table, out_root, cell_w, cell_h):
    items = []
    for i, s in enumerate(table["shots"]):
        p = os.path.join(out_dir, "shot%03d.jpg" % (i + 1))
        items.append(("#%d %.1fs %df" % (s["index"], s["start_s"], s["len_frames"]), p))
    make_sheet(items, os.path.join(out_root, "接触表", "ep%02d_镜头表.jpg" % ep),
               cell_w, cell_h, font_size=20)


def main(argv=None):
    ap = argparse.ArgumentParser(description="阶段1-C 抽帧与接触表（宽高比自适应；集数自动发现）")
    ap.add_argument("--drama-dir", default=None, help="剧工作区目录（默认 DRAMA_DIR / 当前剧）")
    ap.add_argument("--ep", default=None, help="集号逗号列表（默认该剧全部集）")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args(argv)
    drama_dir = resolve_drama_dir(args.drama_dir, script_file=__file__, repo_root=REPO_ROOT)
    disc = discover_sources(drama_dir)
    all_eps = disc["episodes"]
    eps = [int(x) for x in args.ep.split(",") if x.strip()] if args.ep else all_eps
    missing = [e for e in eps if e not in disc["sources"]]
    if missing:
        raise SystemExit("[阶段1-C] 原片里没有这些集: %s（已有 %s）" % (missing, all_eps))
    mid_dir = os.path.join(drama_dir, "中间产物")
    shot_dir = os.path.join(drama_dir, "索引", "镜头表")
    os.makedirs(os.path.join(mid_dir, "接触表"), exist_ok=True)
    for ep in eps:
        src = disc["sources"][ep]
        pr = probe_video(src)
        cw = 270
        ch = max(1, int(round(cw * pr["height"] / float(pr["width"] or 1080))))
        extract_1fps(ep, src, mid_dir, args.force)
        build_1fps_sheet(ep, mid_dir, cw, ch)
        out_dir, table = extract_shot_mids(ep, src, shot_dir, mid_dir, args.force)
        build_shot_sheet(ep, out_dir, table, mid_dir, cw, ch)
        print("ep%02d (%dx%d) 1fps+shots(%d) sheets done" % (ep, pr["width"], pr["height"], table["shot_count"]), flush=True)
    print("DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
