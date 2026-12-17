# -*- coding: utf-8 -*-
# 阶段4-A 全镜头可用性检测：每个镜头抽 3 帧，判是否有原片烧录字幕（底部白芯）+ 亮度（闪白候选）
# 用法: python script\阶段4_全镜头字幕检测.py [--ep 1,2,...] [--force]
# 输出: 索引\镜头字幕状态.json
#   {epNN: {shots: [{index,start_frame,len_frames,len_s,sub:[3 bool],sub_any,sub_frac,luma:[3],bright_any}]}}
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
TMP_DIR = r"D:\Code\temp\hhsc_shotcheck"
FPS = 30.0
W_S, H_S = 270, 480
# 本剧 1080x1922，烧录字幕白芯带实测 y1323-1395（分析\字幕带标定.json），270x480 缩放后约 330..348，取 328..352 留余量
SUB_Y0, SUB_Y1 = 328, 352
WHITE_MIN = 225
SUB_PX_TH = 25        # 270x480 下白芯像素阈值（约等于原分辨率 400px）
BRIGHT_TH = 190.0     # 整帧均值亮度阈值（闪白候选）


def ep_scan(ep):
    src = os.path.join(SRC_DIR, "第%d集.mp4" % ep)
    with open(os.path.join(SHOT_DIR, "ep%02d.json" % ep), encoding="utf-8") as f:
        table = json.load(f)
    # 每 5 帧抽 1 帧（5fps）；输出文件序号 k 对应帧号 n = k*5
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
    mask = []  # 每个采样帧: (frame_n, sub_flag, px, luma)
    for k, f in enumerate(files):
        a = np.asarray(Image.open(os.path.join(out_dir, f)).convert("RGB"))
        band = a[SUB_Y0:SUB_Y1, :, :]
        mn = band.min(axis=2)
        white = mn > WHITE_MIN
        px = int(white.sum())
        luma = float(a.mean())
        mask.append((k * 5, px >= SUB_PX_TH, px, luma))
    shots_out = []
    for s in table["shots"]:
        L = s["len_frames"]
        s0, s1 = s["start_frame"], s["end_frame_excl"]
        sel = [m for m in mask if s0 <= m[0] < s1]
        if not sel:
            # 极短镜头无采样：就近取中帧位置最近的一条
            mid = s["start_frame"] + L // 2
            near = min(mask, key=lambda m: abs(m[0] - mid))
            sel = [near]
        subs = [m[1] for m in sel]
        px = [m[2] for m in sel]
        luma = [round(m[3], 1) for m in sel]
        shots_out.append({
            "index": s["index"], "start_frame": s0, "end_frame_excl": s1,
            "len_frames": L, "len_s": round(L / FPS, 2),
            "n_samples": len(sel),
            "sub_any": any(subs), "sub_frac": round(sum(subs) / len(subs), 2),
            "sub_px_max": max(px), "luma_max": max(luma),
            "bright_any": max(luma) >= BRIGHT_TH,
        })
    return {"ep": ep, "shots": shots_out}


def main():
    args = sys.argv[1:]
    eps = [int(x) for x in args[args.index("--ep") + 1].split(",")] if "--ep" in args else list(range(1, 29))
    out = {}
    if os.path.exists(OUT_JSON):
        with open(OUT_JSON, encoding="utf-8") as f:
            out = json.load(f)
    for ep in eps:
        r = ep_scan(ep)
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
