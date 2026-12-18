# -*- coding: utf-8 -*-
# 阶段4 O 段三证候选分析（本剧 25fps、1080x1920；烧录字幕白芯 y1270-1333）
# 用法: python script\阶段4_O定帧分析.py --ep 102 --f0 250 --f1 380 --tag O01 [--no-tile]
# 输出: D:\Code\temp\qjpk_ostudy\<tag>_epNN\analysis.json + tile_*.jpg（270px 逐帧 tile，每行 8 帧）
# 逐帧: sub_px（270x480 字幕带白芯像素数）、luma、rms50_db（对应帧）
import json, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT, "原片")
FPS = 25.0
W, H = 270, 480
SUB_Y0, SUB_Y1 = int(1262 * H / 1920), int(1344 * H / 1920)  # 白芯 1270-1333 留边
WHITE_MIN = 225
TMP = r"D:\Code\temp\qjpk_ostudy"
FONT = r"C:\Windows\Fonts\msyh.ttc"


def analyze(ep, f0, f1, tag, make_tile=True):
    """f0..f1 inclusive frame range."""
    src = os.path.join(SRC_DIR, "第%d集.mp4" % ep)
    out_dir = os.path.join(TMP, "%s_ep%02d" % (tag, ep))
    os.makedirs(out_dir, exist_ok=True)
    for fn in os.listdir(out_dir):
        if fn.endswith(".jpg"):
            os.remove(os.path.join(out_dir, fn))
    # 精确按帧号取：select between(f0,f1)
    cmd = ["ffmpeg", "-v", "error", "-i", src,
           "-vf", "select='between(n\\,%d\\,%d)',scale=%d:%d" % (f0, f1, W, H),
           "-vsync", "0", "-q:v", "2", "-y", os.path.join(out_dir, "f%05d.jpg")]
    subprocess.run(cmd, check=True)
    files = sorted(f for f in os.listdir(out_dir) if f.startswith("f") and f.endswith(".jpg"))
    if len(files) != (f1 - f0 + 1):
        raise RuntimeError("frame count mismatch: got %d expect %d (f%d-f%d)" % (len(files), f1 - f0 + 1, f0, f1))
    feat = json.load(open(os.path.join(ROOT, "索引", "音画特征", "ep%02d.json" % ep), encoding="utf-8"))
    rms = feat["rms50_db"]

    def rms_at(fr):
        idx = int(round(fr / FPS * 20))
        return rms[idx] if 0 <= idx < len(rms) else None

    rows = []
    for i, fn in enumerate(files):
        fr = f0 + i
        a = np.asarray(Image.open(os.path.join(out_dir, fn)).convert("RGB"))
        band = a[SUB_Y0:SUB_Y1, :, :]
        mn = band.min(axis=2)
        px = int((mn > WHITE_MIN).sum())
        luma = float(a.mean())
        rows.append((fr, px, round(luma, 1)))
    # 字幕亮区间（px>=12）
    on = [r[0] for r in rows if r[1] >= 12]
    intervals = []
    if on:
        s = p = on[0]
        for f in on[1:]:
            if f - p <= 2:
                p = f
            else:
                intervals.append((s, p)); s = p = f
        intervals.append((s, p))
    res = {"tag": tag, "ep": ep, "range": [f0, f1], "sub_intervals": intervals,
           "frames": [{"f": r[0], "t": round(r[0] / FPS, 3), "sub_px": r[1], "luma": r[2],
                       "rms": rms_at(r[0])} for r in rows]}
    json.dump(res, open(os.path.join(out_dir, "analysis.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("== %s ep%d f%d-f%d subtitle intervals:" % (tag, ep, f0, f1))
    for s, e in intervals:
        print("   f%d-f%d  %.2f-%.2f s" % (s, e, s / FPS, e / FPS))
    print("-- per frame (f, t, px, luma, rms):")
    for r in res["frames"]:
        print("f%d %.2f px=%d luma=%.1f rms=%s" % (r["f"], r["t"], r["sub_px"], r["luma"], r["rms"]))
    if make_tile:
        font = ImageFont.truetype(FONT, 15)
        cw, ch, lh = W, H, 32
        cols = 8
        items = res["frames"]
        page_size = cols * 3
        for pi in range(0, len(items), page_size):
            page = items[pi:pi + page_size]
            rows_n = (len(page) + cols - 1) // cols
            sheet = Image.new("RGB", (cols * cw, rows_n * (ch + lh)), (235, 232, 228))
            d = ImageDraw.Draw(sheet)
            for i, r in enumerate(page):
                p = os.path.join(out_dir, "f%05d.jpg" % r["f"])
                if not os.path.exists(p):
                    continue
                im = Image.open(p).convert("RGB")
                x = (i % cols) * cw; y = (i // cols) * (ch + lh)
                sheet.paste(im, (x, y))
                d.text((x + 3, y + ch + 2), "f%d %.2f px%d r%s" % (r["f"], r["t"], r["sub_px"], r["rms"]), font=font, fill=(10, 10, 10))
            tp = os.path.join(out_dir, "tile_%02d.jpg" % (pi // page_size))
            sheet.save(tp, quality=88)
            print("TILE", tp)
    return res, out_dir


if __name__ == "__main__":
    args = sys.argv[1:]
    ep = int(args[args.index("--ep") + 1])
    f0 = int(args[args.index("--f0") + 1])
    f1 = int(args[args.index("--f1") + 1])
    tag = args[args.index("--tag") + 1] if "--tag" in args else "O"
    analyze(ep, f0, f1, tag, make_tile=("--no-tile" not in args))
