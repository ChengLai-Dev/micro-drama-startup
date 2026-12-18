# -*- coding: utf-8 -*-
# 发布版去字幕母带残字修补（2026-12-18）：针对 SubtitleMasker 漏检（单字/细笔画字幕：爸、一天、这、部分笔画）
# 用「原片 vs 去字幕母带逐像素相同且为白芯」定位残字 → STTN-det 宽掩码 15×15×2 重新 inpaint → 输出干净母带 V4
# 用法: python script\修补发布版残字_V5.py --clean 中间产物\发布版_去字幕_视频_V3.mp4 --out 中间产物\发布版_去字幕_视频_V4.mp4 [--dry]
import argparse
import json
import os
import subprocess
import sys
import time

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.dirname(os.path.dirname(ROOT)) + "\\tools"
sys.path.insert(0, TOOLS)
import importlib.util

spec = importlib.util.spec_from_file_location("sttn_tool", os.path.join(TOOLS, "去字幕_STTN_通用.py"))
st = importlib.util.module_from_spec(spec)
sys.modules["sttn_tool"] = st
spec.loader.exec_module(st)

FPS = 24
# 需要修补的成片帧段（闭开区间）+ 说明（由 OCR/逐帧对比定位：单字/细笔画原字幕被 masker 漏检）
TARGET_RANGES = [
    (505, 510, "N011 ep05 原字幕「爸」"),
    (649, 655, "N014 ep05 原字幕「爸」"),
    (764, 780, "O001 ep05 原字幕「一天」"),
    (992, 1006, "O001 ep05 原字幕「让给贝贝」残笔画"),
    (3720, 3725, "N046 ep15 原字幕「这」"),
]
CTX = 4


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", default=os.path.join(ROOT, "中间产物", "发布版_去字幕_视频_V3.mp4"))
    ap.add_argument("--edl", default=os.path.join(ROOT, "中间产物", "EDL_决策.json"))
    ap.add_argument("--out", default=os.path.join(ROOT, "中间产物", "发布版_去字幕_视频_V4.mp4"))
    ap.add_argument("--dry", action="store_true")
    args = ap.parse_args()
    cfg = json.load(open(os.path.join(ROOT, "分析", "去字幕配置.json"), encoding="utf-8"))
    cfg = st.deep_update(st.DEFAULT_CFG, cfg)
    edl = json.load(open(args.edl, encoding="utf-8"))
    segs = edl["segments"]
    nb = int(edl["total_frames"])
    # out_frame -> (ep, src_frame)
    fmap = {}
    for s in segs:
        for k in range(int(s["frames"])):
            fmap[int(s["out_start_frame"]) + k] = (int(s["source"]["ep"]), int(s["source"]["start_frame"]) + k)

    cap = cv2.VideoCapture(args.clean)
    src_caps = {}

    def get_src(ep, f):
        if ep not in src_caps:
            src_caps[ep] = cv2.VideoCapture(os.path.join(ROOT, "原片", "第%d集.mp4" % ep))
        c = src_caps[ep]
        c.set(cv2.CAP_PROP_POS_FRAMES, f)
        ok, fr = c.read()
        return fr if ok else None

    def residual_mask(out_f, clean_fr):
        ep, sf = fmap[out_f]
        sfr = get_src(ep, sf)
        if sfr is None:
            return None
        sb = sfr[1225:1345].astype(np.int16)
        cb = clean_fr[1225:1345].astype(np.int16)
        mn = sb.min(axis=2)
        mx = sb.max(axis=2)
        eq = np.abs(sb - cb).max(axis=2) <= 2
        white = (mn > 200) & ((mx - mn) < 65)
        resid = (eq & white).astype(np.uint8)
        if int(resid.sum()) < 40:
            return None
        m = np.zeros((1920, 1080), dtype=np.uint8)
        m[1225:1345] = resid * 255
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
        m = cv2.dilate(m, k, iterations=2)
        return m

    # 收集需要处理的窗口帧
    need_frames = set()
    for a, b, _ in TARGET_RANGES:
        for f in range(max(0, a - CTX), min(nb, b + CTX)):
            need_frames.add(f)
    clean_cache = {}
    # 顺序读取 clean 直到最大所需帧
    max_need = max(need_frames)
    idx = 0
    while idx <= max_need:
        ok, fr = cap.read()
        if not ok:
            break
        if idx in need_frames:
            clean_cache[idx] = fr
        idx += 1
    cap.release()
    for c in src_caps.values():
        c.release()

    # build masks
    masks = {}
    active = []
    for a, b, desc in TARGET_RANGES:
        for f in range(a, b):
            m = residual_mask(f, clean_cache[f])
            if m is not None:
                masks[f] = m
                active.append(f)
        print("[range] %s out %d-%d" % (desc, a, b - 1), flush=True)
    print("active frames with residual mask:", len(active), "min/max", (min(active), max(active)) if active else None, flush=True)
    if args.dry:
        return 0
    if not active:
        print("no residual found; abort")
        return 1

    st.require_cuda()
    inp = st.STTNInpainter(cfg)
    # group active frames (with CTX context) into windows
    hdr = clean_cache[active[0]]
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "1080x1920", "-r", str(FPS), "-i", "-", "-an",
           "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "19", "-pix_fmt", "yuv420p", "-r", str(FPS), args.out]
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    # process active frames in groups of nearby frames
    active_sorted = sorted(active)
    groups = []
    for f in active_sorted:
        if groups and f - groups[-1][-1] <= CTX:
            groups[-1].append(f)
        else:
            groups.append([f])
    out_override = {}
    for g in groups:
        a0 = max(0, g[0] - CTX)
        b0 = min(nb, g[-1] + CTX + 1)
        frames = [clean_cache.get(f) for f in range(a0, b0)]
        if any(fr is None for fr in frames):
            # need frames outside cache: read again
            cap2 = cv2.VideoCapture(args.clean)
            frames = []
            for f in range(a0, b0):
                cap2.set(cv2.CAP_PROP_POS_FRAMES, f)
                ok, fr = cap2.read()
                frames.append(fr)
            cap2.release()
        fm = []
        for f in range(a0, b0):
            fm.append(masks.get(f, np.zeros((1920, 1080), dtype=np.uint8)))
        class _MaskerStub:
            c = cfg
        out = st.process_block(frames, fm, _MaskerStub(), inp)
        for k, f in enumerate(range(a0, b0)):
            if f in masks:
                out_override[f] = out[k]
        print("patched group", g[0], g[-1], "frames", len(g), flush=True)

    # stream all frames and encode
    cap2 = cv2.VideoCapture(args.clean)
    for f in range(nb):
        ok, fr = cap2.read()
        if not ok:
            break
        enc.stdin.write((out_override.get(f, fr)).tobytes())
    cap2.release()
    enc.stdin.close()
    rc = enc.wait()
    print("ffmpeg rc", rc, "->", args.out, "frames", nb, flush=True)
    return 0 if rc == 0 else rc


if __name__ == "__main__":
    sys.exit(main())
