# -*- coding: utf-8 -*-
# V7 前置扫描：遍历 EDL 全片 6887 帧，对比 旧掩码(v2.1) vs 新掩码(V5) 的有字幕帧判定/行包围盒/居中对称性
# 输出 中间产物\去字幕V7小样\mask_scan.json，用于开全片前确认：N007 等无字幕帧不误触、白底白字行被覆盖、居中假设成立
import json
import os
import sys
import time
import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from 去字幕_掩码V5 import glyph_mask_v5, find_primaries, BAND_Y0, BAND_Y1, W, H, CENTER_X

ROOT = os.path.dirname(HERE)
SRC_DIR = os.path.join(ROOT, "原片")
SHOT_JSON = os.path.join(ROOT, "索引", "镜头表.json")
K15 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))


def old_mask(fr):
    band = fr[BAND_Y0:BAND_Y1].astype(np.int16)
    white = ((band.min(axis=2) > 225) & ((band.max(axis=2) - band.min(axis=2)) < 55)).astype(np.uint8)
    n, labels, stats, cent = cv2.connectedComponentsWithStats(white, 8)
    prim = []
    for i in range(1, n):
        x, y, ww, hh, area = [int(v) for v in stats[i]]
        if area < 30 or ww < 6 or ww > 135 or hh < 35 or hh > 82:
            continue
        if area / float(ww * hh) > 0.85:
            continue
        cy = float(cent[i][1]) + BAND_Y0
        if cy < 1358 or cy > 1436:
            continue
        prim.append(i)
    if len(prim) < 2:
        return False
    xs0 = min(int(stats[i][0]) for i in prim)
    xs1 = max(int(stats[i][0] + stats[i][2]) for i in prim)
    ys0 = min(int(stats[i][1]) for i in prim)
    ys1 = max(int(stats[i][1] + stats[i][3]) for i in prim)
    keep = np.zeros_like(white)
    for i in range(1, n):
        x, y, ww, hh, area = [int(v) for v in stats[i]]
        if area < 3 or ww > 135 or hh > 90:
            continue
        if x + ww < xs0 - 14 or x > xs1 + 14 or y + hh < ys0 - 10 or y > ys1 + 10:
            continue
        if area / float(ww * hh) > 0.92:
            continue
        keep[labels == i] = 1
    return bool(keep.any())


def build_tasks(edl, shot_tables):
    tasks = []
    for s in edl["segments"]:
        ep = int(s["source"]["ep"])
        seg_s, seg_e = int(s["source"]["start_frame"]), int(s["source"]["end_frame_excl"])
        shots = shot_tables["ep%02d" % ep]["shots"]
        cuts = [seg_s]
        for sh in shots:
            if seg_s < sh["start_frame"] < seg_e:
                cuts.append(int(sh["start_frame"]))
        cuts.append(seg_e)
        cuts = sorted(set(cuts))
        for a, b in zip(cuts[:-1], cuts[1:]):
            if b > a:
                tasks.append({"seg": s["id"], "type": s["type"], "ep": ep, "s": a, "e": b})
    return tasks


def main():
    t0 = time.time()
    edl = json.load(open(os.path.join(ROOT, "中间产物", "EDL_决策.json"), encoding="utf-8"))
    shot_tables = json.load(open(SHOT_JSON, encoding="utf-8"))
    tasks = build_tasks(edl, shot_tables)
    caps = {}
    rows = []
    out_idx = 0
    seg_stat = {}
    for t in tasks:
        ep = t["ep"]
        if ep not in caps:
            caps[ep] = cv2.VideoCapture(os.path.join(SRC_DIR, "第%d集.mp4" % ep))
        cap = caps[ep]
        cap.set(cv2.CAP_PROP_POS_FRAMES, t["s"])
        for fi in range(t["s"], t["e"]):
            ok, fr = cap.read()
            if not ok:
                raise SystemExit("decode fail %s ep%d f%d" % (t["seg"], ep, fi))
            m, parts = glyph_mask_v5(fr, True)
            old = old_mask(fr)
            prim, xs0, xs1, ys0, ys1 = find_primaries(fr)
            new = parts["active"]
            st = seg_stat.setdefault(t["seg"], {"type": t["type"], "ep": ep, "frames": 0, "new": 0, "old": 0, "disagree": []})
            st["frames"] += 1
            st["new"] += int(new)
            st["old"] += int(old)
            if new != old:
                st["disagree"].append({"src": fi, "out": out_idx, "new": new, "old": old})
            if new:
                cx_line = (xs0 + xs1) / 2.0
                rows.append({"out": out_idx, "seg": t["seg"], "ep": ep, "src": fi,
                             "n_prim": parts["n_primary"], "rect": parts["rect"],
                             "seed_px": parts["seed_px"], "mask_px": parts["mask_px"],
                             "center": round(cx_line, 1), "left": xs0, "right": xs1})
            out_idx += 1
        if (tasks.index(t) % 8) == 0:
            print("scan %d/%d out=%d active_new=%d elapsed=%.0fs" % (tasks.index(t) + 1, len(tasks), out_idx, len(rows), time.time() - t0), flush=True)
        del fr, m
    for c in caps.values():
        c.release()
    centers = np.array([r["center"] for r in rows])
    deltas = np.array([abs(r["left"] - (W - r["right"])) for r in rows])
    summary = {
        "total_frames": out_idx,
        "active_new": len(rows),
        "active_old": sum(s["old"] for s in seg_stat.values()),
        "center_stats": {"mean": round(float(centers.mean()), 2), "std": round(float(centers.std()), 2),
                         "p1": round(float(np.percentile(centers, 1)), 1), "p99": round(float(np.percentile(centers, 99)), 1),
                         "min": round(float(centers.min()), 1), "max": round(float(centers.max()), 1)},
        "symmetry_stats": {"mean": round(float(deltas.mean()), 2), "p99": round(float(np.percentile(deltas, 99)), 1),
                           "max": int(deltas.max()), "gt30_count": int((deltas > 30).sum())},
        "segments": seg_stat,
        "active_out_frames": [r["out"] for r in rows],
        "rows": rows,
        "elapsed_s": round(time.time() - t0, 1),
    }
    os.makedirs(os.path.join(ROOT, "中间产物", "去字幕V7小样"), exist_ok=True)
    outp = os.path.join(ROOT, "中间产物", "去字幕V7小样", "mask_scan.json")
    json.dump(summary, open(outp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("DONE active_new=%d active_old=%d center_mean=%.2f std=%.2f sym_p99=%.1f sym_gt30=%d elapsed=%.1fs" % (
        len(rows), summary["active_old"], centers.mean(), centers.std(), np.percentile(deltas, 99), int((deltas > 30).sum()),
        time.time() - t0), flush=True)
    # print disagree summary
    for sid, st in seg_stat.items():
        if st["disagree"]:
            print("DISAGREE seg %s type=%s ep%d n=%d new_only=%d old_only=%d" % (
                sid, st["type"], st["ep"], len(st["disagree"]),
                sum(1 for d in st["disagree"] if d["new"] and not d["old"]),
                sum(1 for d in st["disagree"] if d["old"] and not d["new"])), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
