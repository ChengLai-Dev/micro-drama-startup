# -*- coding: utf-8 -*-
# 阶段4 字幕轨迹 V2（帧精确，ffmpeg 全片逐帧解码 crop 字幕带）：
# 逐帧记录字幕带（y 895..1000）白芯像素 px、宽度 w、主带 y0/y1/h（间隙<=4 合并，取px最大的候选带），
# 供 O 段字幕亮/落幕定帧与 N 段选镜核验。
# 用法: python script\阶段4_字幕轨迹.py [--ep 11,27,28,29,30,31] [--force]
import json
import os
import subprocess
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT, "原片")
OUT_DIR = os.path.join(ROOT, "中间产物", "字幕轨迹")
FPS = 30.0
W, CROP_Y, CROP_H = 1920, 895, 105
WHITE_MIN = 225
BAND_TOP = 10   # y 905
BAND_BOT = 72   # y 967 (Chinese line only)
SUB_Y0_MIN, SUB_Y0_MAX = 902, 922
SUB_H_MIN, SUB_H_MAX = 36, 62


def scan_ep(ep, force=False):
    out_path = os.path.join(OUT_DIR, "ep%02d.json" % ep)
    if os.path.exists(out_path) and not force:
        with open(out_path, encoding="utf-8") as f:
            d = json.load(f)
            if d.get("schema") == "sub_track_v2":
                return d
    src = os.path.join(SRC_DIR, "第%d集.mp4" % ep)
    vf = "crop=%d:%d:0:%d" % (W, CROP_H, CROP_Y)
    cmd = ["ffmpeg", "-v", "error", "-threads", "4", "-i", src, "-vf", vf,
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    fb = W * CROP_H * 3
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=fb * 4)
    frames = []
    t0 = time.time()
    f = 0
    while True:
        buf = proc.stdout.read(fb)
        if len(buf) < fb:
            break
        a = np.frombuffer(buf, dtype=np.uint8).reshape(CROP_H, W, 3)
        band = a[BAND_TOP:BAND_BOT]
        mn = band.min(axis=2)
        white = mn > WHITE_MIN
        rows = white.sum(axis=1)
        px = int(white.sum())
        w = 0
        y0 = y1 = h = 0
        if px > 600:
            ys = np.where(rows >= 30)[0]
            if len(ys):
                bands = []
                s0 = ys[0]
                p = ys[0]
                for y in ys[1:]:
                    if y - p <= 4:
                        p = y
                    else:
                        bands.append((int(s0), int(p)))
                        s0 = y
                        p = y
                bands.append((int(s0), int(p)))
                cands = []
                for b0, b1 in bands:
                    abs_y0 = b0 + CROP_Y + BAND_TOP
                    hh = b1 - b0 + 1
                    if SUB_H_MIN <= hh <= SUB_H_MAX and SUB_Y0_MIN <= abs_y0 <= SUB_Y0_MAX:
                        sub = white[b0:b1 + 1]
                        spp = int(sub.sum())
                        xs = np.where(sub.any(axis=0))[0]
                        if len(xs) and spp >= 900:
                            ww = int(xs.max() - xs.min() + 1)
                            if ww >= 90:
                                cands.append((spp, abs_y0, abs_y0 + hh - 1, hh, ww))
                if cands:
                    spp, y0, y1, h, w = max(cands, key=lambda c: c[0])
                    px = spp
        frames.append({"px": px, "w": w, "y0": y0, "y1": y1, "h": h})
        f += 1
    proc.stdout.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError("ffmpeg failed ep%02d rc=%d" % (ep, rc))
    data = {"schema": "sub_track_v2", "ep": ep, "fps": FPS, "frame_count": len(frames),
            "scan_elapsed_s": round(time.time() - t0, 1), "frames": frames}
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    return data


def main():
    args = sys.argv[1:]
    force = "--force" in args
    eps = [int(x) for x in args[args.index("--ep") + 1].split(",")] if "--ep" in args else [11, 27, 28, 29, 30, 31]
    for ep in eps:
        d = scan_ep(ep, force)
        n = sum(1 for fr in d["frames"] if fr["px"] >= 900)
        print("ep%02d frames=%d sub_frames=%d elapsed=%ss" % (ep, d["frame_count"], n, d.get("scan_elapsed_s")), flush=True)
    print("DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
