# -*- coding: utf-8 -*-
# 阶段4-A 全镜头可用性检测：每 5 帧抽 1 帧（6fps），判是否有原片烧录字幕（底部白芯）+ 亮度（闪白候选）
# 用法: python script\阶段4_全镜头字幕检测.py [--ep 1,2,...] [--force] [--px-th 20]
# 输出: 索引\镜头字幕状态.json
#   {epNN: {fps, sub_band:[y0,y1], shots:[{index,start_frame,len_frames,len_s,n_samples,sub_any,sub_frac,sub_px_max,luma_max,bright_any}]}}
# 口径（本剧实测）：1080x1922 / 30fps；原片白芯字高 49px（p10-p90 47-50），字幕带 y1337-1385
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT, "原片")
SHOT_DIR = os.path.join(ROOT, "索引", "镜头表")
OUT_JSON = os.path.join(ROOT, "索引", "镜头字幕状态.json")
TMP_DIR = r"D:\Code\temp\hh_shotcheck"
W_S, H_S = 270, 480
H_SRC = 1922
SUB_Y0, SUB_Y1 = int(1320 * H_S / H_SRC), int(1400 * H_S / H_SRC)  # 实测白芯 y1337-1385 留边
WHITE_MIN = 225
PX_TH_DEFAULT = 20          # 270x480 下白芯像素阈值（≈原分辨率 320px）
BRIGHT_TH = 190.0           # 整帧均值亮度阈值（闪白候选）


def ep_scan(ep, px_th):
    src = os.path.join(SRC_DIR, "第%d集.mp4" % ep)
    with open(os.path.join(SHOT_DIR, "ep%02d.json" % ep), encoding="utf-8") as f:
        table = json.load(f)
    fps = float(table.get("fps") or 30.0)
    out_dir = os.path.join(TMP_DIR, "ep%02d" % ep)
    os.makedirs(out_dir, exist_ok=True)
    for f in os.listdir(out_dir):
        try:
            os.remove(os.path.join(out_dir, f))
        except OSError:
            pass
    cmd = ["ffmpeg", "-v", "error", "-i", src,
           "-vf", "select='not(mod(n\\,5))',scale=%d:%d" % (W_S, H_S),
           "-vsync", "0", "-q:v", "3", "-y", os.path.join(out_dir, "c%05d.jpg")]
    subprocess.run(cmd, check=True)
    files = sorted(os.listdir(out_dir))
    mask = []
    for k, f in enumerate(files):
        a = np.asarray(Image.open(os.path.join(out_dir, f)).convert("RGB"))
        band = a[SUB_Y0:SUB_Y1, :, :]
        mn = band.min(axis=2)
        px = int((mn > WHITE_MIN).sum())
        luma = float(a.mean())
        mask.append((k * 5, px >= px_th, px, luma))
    shots_out = []
    for s in table["shots"]:
        L = s["len_frames"]
        s0, s1 = s["start_frame"], s["end_frame_excl"]
        sel = [m for m in mask if s0 <= m[0] < s1]
        if not sel:
            mid = s0 + L // 2
            near = min(mask, key=lambda m: abs(m[0] - mid))
            sel = [near]
        subs = [m[1] for m in sel]
        px = [m[2] for m in sel]
        luma = [round(m[3], 1) for m in sel]
        shots_out.append({
            "index": s["index"], "start_frame": s0, "end_frame_excl": s1,
            "len_frames": L, "len_s": round(L / fps, 2),
            "n_samples": len(sel),
            "sub_any": bool(any(subs)), "sub_frac": round(sum(subs) / len(subs), 2),
            "sub_px_max": int(max(px)), "luma_max": max(luma),
            "bright_any": max(luma) >= BRIGHT_TH,
        })
    return {"ep": ep, "fps": fps, "sub_band": [SUB_Y0 * H_SRC // H_S, SUB_Y1 * H_SRC // H_S],
            "px_th": px_th, "bright_th": BRIGHT_TH, "shots": shots_out}


def main():
    args = sys.argv[1:]
    force = "--force" in args
    px_th = int(args[args.index("--px-th") + 1]) if "--px-th" in args else PX_TH_DEFAULT
    eps = [int(x) for x in args[args.index("--ep") + 1].split(",")] if "--ep" in args else list(range(1, 29))
    out = {}
    if os.path.exists(OUT_JSON):
        with open(OUT_JSON, encoding="utf-8") as f:
            out = json.load(f)
    for ep in eps:
        r = ep_scan(ep, px_th)
        out["ep%02d" % ep] = r
        n_free = sum(1 for s in r["shots"] if not s["sub_any"])
        n_bright = sum(1 for s in r["shots"] if s["bright_any"])
        print("ep%02d shots=%d no_sub=%d bright=%d" % (ep, len(r["shots"]), n_free, n_bright), flush=True)
        with open(OUT_JSON, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
    print("DONE ->", OUT_JSON)
    return 0


if __name__ == "__main__":
    sys.exit(main())
