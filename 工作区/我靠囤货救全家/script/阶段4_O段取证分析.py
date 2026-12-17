# -*- coding: utf-8 -*-
# 阶段4 O 段定帧取证汇总：读 sub json + 音画特征 rms50 + 镜头表，打印字幕段/谷底/镜头边界/推荐入出点
# 用法: python script\阶段4_O段取证分析.py --ep 12 --sub 中间产物\定帧\ep12_24_42_sub.json [--start 24 --end 42]
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FPS = 24.0


def main():
    args = sys.argv[1:]
    ep = int(args[args.index("--ep") + 1])
    sub_path = os.path.join(ROOT, args[args.index("--sub") + 1])
    d = json.load(open(sub_path, encoding="utf-8"))
    fr = d["frames"]
    t_start = float(args[args.index("--start") + 1]) if "--start" in args else fr[0]["t"]
    t_end = float(args[args.index("--end") + 1]) if "--end" in args else fr[-1]["t"]
    # 1. 字幕段（has=1 且 w 近似稳定，允许 ±15% 视为同句）
    runs = []
    cur = None
    for f in fr:
        if not f["has"]:
            if cur:
                runs.append(cur)
                cur = None
            continue
        if cur and abs(f["w"] - cur["w"]) <= max(25, 0.18 * max(cur["w"], 1)) and abs((f["px"] or 0) - cur["px"]) <= 0.35 * max(cur["px"], 1):
            cur["b"] = f["frame"]
            cur["w"] = max(cur["w"], f["w"])
            cur["px"] = max(cur["px"], f["px"])
        else:
            if cur:
                runs.append(cur)
            cur = {"a": f["frame"], "b": f["frame"], "w": f["w"], "px": f["px"] or 0, "h": f["h"]}
    if cur:
        runs.append(cur)
    print("== 字幕段 ep%02d [%.2f-%.2f] ==" % (ep, t_start, t_end))
    for r in runs:
        if r["b"] / FPS < t_start or r["a"] / FPS > t_end:
            continue
        print("  f%05d-f%05d (%.3f-%.3fs) w=%d h=%s ~%d字" % (r["a"], r["b"], r["a"] / FPS, (r["b"] + 1) / FPS, r["w"], r["h"], round(r["w"] / 79.0)))
    # 2. RMS 谷底
    ft = json.load(open(os.path.join(ROOT, "索引", "音画特征", "ep%02d.json" % ep), encoding="utf-8"))
    rms = ft["rms50_db"]
    print("== 50ms RMS dB [%.2f-%.2f] ==" % (t_start, t_end))
    i0 = int(round(t_start / 0.05))
    i1 = int(round(t_end / 0.05))
    for i in range(i0, min(i1, len(rms)), 10):
        t = i * 0.05
        row = rms[i:i + 10]
        print("%6.2fs |%s" % (t, " ".join("%6.1f" % v for v in row)))
    # 谷底段（< -24dB 连续 >=3 窗）
    valleys = []
    i = i0
    while i < min(i1, len(rms)):
        if rms[i] < -24.0:
            j = i
            while j < min(i1, len(rms)) and rms[j] < -24.0:
                j += 1
            if j - i >= 3:
                valleys.append((round(i * 0.05, 2), round(j * 0.05, 2), round((j - i) * 0.05, 2), round(max(rms[i:j]), 1)))
            i = j
        else:
            i += 1
    print("== 谷底(< -24dB, >=3窗) ==")
    for v in valleys:
        print("  %.2f-%.2fs (%.2fs=%.1f帧) max=%.1fdB" % (v[0], v[1], v[2], v[2] * FPS, v[3]))
    # 3. 镜头边界
    st = json.load(open(os.path.join(ROOT, "索引", "镜头表", "ep%02d.json" % ep), encoding="utf-8"))
    print("== 镜头边界 ==")
    for s in st["shots"]:
        if s["end_s"] >= t_start and s["start_s"] <= t_end:
            print("  shot%02d f%05d-f%05d (%.3f-%.3fs) len=%d" % (s["index"], s["start_frame"], s["end_frame_excl"], s["start_s"], s["end_s"], s["len_frames"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
