# -*- coding: utf-8 -*-
# 发布版 V5 干净母带全片字幕带肉眼抽检（2026-12-18）：
#   对 EDL 55 段每段从原片解码算 SubtitleMasker 掩码，取 3 个「原字幕活跃」帧（25%/50%/75% 分位），
#   从干净母带裁字幕带 y1170–1370（+上下余量）拼成接触表页（每页 15 格，3 列×5 行），逐页目检残影/涂抹块。
# 用法: python script\抽检发布版字幕带_V5.py --clean 中间产物\发布版_去字幕_视频_V5.mp4 --out-dir 中间产物\N001排查\全片抽检
import argparse
import json
import os
import sys
import importlib.util

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.dirname(os.path.dirname(ROOT))
TOOLS = os.path.join(BASE, "tools")
sys.path.insert(0, TOOLS)

FPS = 24
BAND_Y0, BAND_Y1 = 1170, 1370


def imwrite_u(path, img, quality=95):
    ok, buf = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
    if not ok:
        raise RuntimeError("imencode fail: " + path)
    with open(path, "wb") as f:
        f.write(buf.tobytes())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clean", default=os.path.join(ROOT, "中间产物", "发布版_去字幕_视频_V5.mp4"))
    ap.add_argument("--edl", default=os.path.join(ROOT, "中间产物", "EDL_决策.json"))
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "中间产物", "N001排查", "全片抽检"))
    args = ap.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)
    spec = importlib.util.spec_from_file_location("sttn_tool", os.path.join(TOOLS, "去字幕_STTN_通用.py"))
    st = importlib.util.module_from_spec(spec)
    sys.modules["sttn_tool"] = st
    spec.loader.exec_module(st)
    cfg = json.load(open(os.path.join(ROOT, "分析", "去字幕配置.json"), encoding="utf-8"))
    masker = st.SubtitleMasker(st.deep_update(st.DEFAULT_CFG, cfg))

    edl = json.load(open(args.edl, encoding="utf-8"))
    segs = edl["segments"]
    picks = []  # (seg_id, out_frame, src_frame, mask_px)
    seg_reports = []
    src_caps = {}

    def get_cap(ep):
        if ep not in src_caps:
            src_caps[ep] = cv2.VideoCapture(os.path.join(ROOT, "原片", "第%d集.mp4" % ep))
        return src_caps[ep]

    for s in segs:
        ep = int(s["source"]["ep"])
        sf0, sf1 = int(s["source"]["start_frame"]), int(s["source"]["end_frame_excl"])
        cap = get_cap(ep)
        cap.set(cv2.CAP_PROP_POS_FRAMES, sf0)
        act = []
        for k in range(sf1 - sf0):
            ok, fr = cap.read()
            if not ok:
                break
            m = masker.mask(fr)
            px = int((m > 0).sum())
            if px > 0:
                act.append((k, px))
        if not act:
            # 理论上不会发生（每段原字幕区间都有字），保底取段中点
            act = [(max(0, (sf1 - sf0) // 2), 0)]
        idxs = []
        for q in (0.25, 0.5, 0.75):
            j = min(len(act) - 1, max(0, int(round((len(act) - 1) * q))))
            if act[j][0] not in [x[0] for x in idxs]:
                idxs.append(act[j])
            if len(idxs) < 3:
                pass
        # 去重后不足 3 个时按等距补齐
        used = {x[0] for x in idxs}
        for j in range(len(act)):
            if len(idxs) >= 3:
                break
            if act[j][0] not in used:
                idxs.append(act[j])
                used.add(act[j][0])
        idxs.sort(key=lambda x: x[0])
        for k, px in idxs:
            out_f = int(s["out_start_frame"]) + k
            picks.append({"id": s["id"], "type": s["type"], "out_frame": out_f, "src_frame": sf0 + k, "mask_px": px,
                          "time_s": round(out_f / FPS, 2)})
        seg_reports.append({"id": s["id"], "type": s["type"], "src": [ep, sf0, sf1], "frames": s["frames"],
                            "active_frames": len(act), "active_min_px": min(x[1] for x in act),
                            "active_max_px": max(x[1] for x in act),
                            "picked_src_frames": [sf0 + k for k, _ in idxs]})
    for c in src_caps.values():
        c.release()

    # 读干净母带抽取选中帧的字幕带
    capc = cv2.VideoCapture(args.clean)
    need = {p["out_frame"]: p for p in picks}
    max_need = max(need)
    bands = {}
    idx = 0
    while idx <= max_need:
        ok, fr = capc.read()
        if not ok:
            break
        if idx in need:
            bands[idx] = fr[BAND_Y0:BAND_Y1].copy()
        idx += 1
    capc.release()
    print("picks=%d bands=%d clean_frames_read=%d" % (len(picks), len(bands), idx), flush=True)

    # 拼页：每页 15 格（3 列 × 5 行），单格 540×100（带宽 200 半缩）
    CELL_W, CELL_H = 540, 100
    PER_PAGE = 15
    pages = []
    for p0 in range(0, len(picks), PER_PAGE):
        page = np.zeros((5 * CELL_H, 3 * CELL_W, 3), dtype=np.uint8)
        for n, p in enumerate(picks[p0:p0 + PER_PAGE]):
            b = bands.get(p["out_frame"])
            if b is None:
                continue
            small = cv2.resize(b, (CELL_W, CELL_H), interpolation=cv2.INTER_AREA)
            label = "%s %s f%d %.2fs" % (p["id"], p["type"], p["out_frame"], p["time_s"])
            cv2.putText(small, label, (4, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 0), 1, cv2.LINE_AA)
            r, c = n // 3, n % 3
            page[r * CELL_H:(r + 1) * CELL_H, c * CELL_W:(c + 1) * CELL_W] = small
        pages.append("page_%02d.jpg" % (len(pages) + 1))
        imwrite_u(os.path.join(args.out_dir, pages[-1]), page)
    rep = {"clean": args.clean, "edl": args.edl, "band_y": [BAND_Y0, BAND_Y1], "per_page": PER_PAGE,
           "pages": pages, "picks": picks, "segments": seg_reports}
    with open(os.path.join(args.out_dir, "抽检清单.json"), "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=2)
    print("pages=%d -> %s" % (len(pages), args.out_dir), flush=True)
    for p in picks:
        print("%s %s out=%d t=%.2f src=%d mask_px=%d" % (p["id"], p["type"], p["out_frame"], p["time_s"], p["src_frame"], p["mask_px"]), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
