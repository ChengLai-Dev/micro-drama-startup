# -*- coding: utf-8 -*-
# V7 残影复核（全片 active 帧）：在掩码内部比较 源帧字幕带高频结构 与 V7 输出高频结构的归一化相关系数
# corr 高 = 输出仍带源字形纹理（残影/鬼影）；干净=相关性≈0。不依赖背景明暗，白底/亮底帧同样有效。
import json
import os
import sys
import time
import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from 去字幕_掩码V5 import glyph_mask_v5, BAND_Y0, BAND_Y1

ROOT = os.path.dirname(HERE)
V7 = os.path.join(ROOT, "中间产物", "发布版_去字幕_视频_V7.mp4")
SCAN = os.path.join(ROOT, "中间产物", "去字幕V7小样", "mask_scan.json")
EDL = os.path.join(ROOT, "中间产物", "EDL_决策.json")
OUT = os.path.join(ROOT, "中间产物", "去字幕V7验收", "残影复核.json")
K9 = np.ones((9, 9), np.uint8)


def main():
    t0 = time.time()
    scan = json.load(open(SCAN, encoding="utf-8"))
    rows = {int(r["out"]): r for r in scan["rows"]}
    edl = json.load(open(EDL, encoding="utf-8"))
    cap7 = cv2.VideoCapture(V7)
    caps = {}
    corrs = []
    flagged = []
    low = []
    n = 0
    for s in edl["segments"]:
        ep = int(s["source"]["ep"])
        S = int(s["source"]["start_frame"])
        F = int(s["frames"])
        out0 = int(s["out_start_frame"])
        if ep not in caps:
            caps[ep] = cv2.VideoCapture(os.path.join(ROOT, "原片", "第%d集.mp4" % ep))
        cs = caps[ep]
        cs.set(cv2.CAP_PROP_POS_FRAMES, S)
        for k in range(F):
            ok7, f7 = cap7.read()
            oks, fs = cs.read()
            of = out0 + k
            if not (ok7 and oks):
                raise SystemExit("decode fail out=%d" % of)
            if of not in rows:
                continue
            n += 1
            m = glyph_mask_v5(fs)
            inner = cv2.erode((m[BAND_Y0:BAND_Y1] > 0).astype(np.uint8), K9) > 0
            if int(inner.sum()) < 100:
                low.append({"out": of, "seg": s["id"], "src": S + k, "inner_px": int(inner.sum())})
                continue
            gs = cv2.cvtColor(fs[BAND_Y0:BAND_Y1], cv2.COLOR_BGR2GRAY).astype(np.float32)
            go = cv2.cvtColor(f7[BAND_Y0:BAND_Y1], cv2.COLOR_BGR2GRAY).astype(np.float32)
            hs = gs - cv2.GaussianBlur(gs, (0, 0), 12)
            ho = go - cv2.GaussianBlur(go, (0, 0), 12)
            a = hs[inner]
            b = ho[inner]
            corr = float((a * b).sum() / np.sqrt((a * a).sum() * (b * b).sum() + 1e-9))
            erat = float((b * b).sum() / ((a * a).sum() + 1e-9))
            rec = {"out": of, "seg": s["id"], "type": s["type"], "ep": ep, "src": S + k,
                   "corr": round(corr, 4), "energy_ratio": round(erat, 4), "inner_px": int(inner.sum())}
            corrs.append((corr, of))
            if corr > 0.25 or erat > 0.12:
                flagged.append(rec)
    for c in caps.values():
        c.release()
    cap7.release()
    flagged.sort(key=lambda x: -x["corr"])
    cvals = np.array([c for c, _ in corrs])
    rep = {"active_scanned": n, "frames_evaluated": len(corrs), "low_inner_skipped": len(low),
           "corr_stats": {"mean": round(float(cvals.mean()), 4), "std": round(float(cvals.std()), 4),
                          "p50": round(float(np.percentile(cvals, 50)), 4), "p95": round(float(np.percentile(cvals, 95)), 4),
                          "p99": round(float(np.percentile(cvals, 99)), 4), "max": round(float(cvals.max()), 4),
                          "count_gt_0.25": int((cvals > 0.25).sum()), "count_gt_0.35": int((cvals > 0.35).sum()),
                          "count_gt_0.50": int((cvals > 0.5).sum())},
           "flagged_count": len(flagged), "flagged": flagged[:120],
           "low_inner_examples": low[:10], "elapsed_s": round(time.time() - t0, 1)}
    json.dump(rep, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("REVIEW_DONE evaluated=%d mean=%.3f p99=%.3f max=%.3f gt0.25=%d gt0.5=%d flagged=%d elapsed=%.1fs" % (
        len(corrs), cvals.mean(), np.percentile(cvals, 99), cvals.max(), int((cvals > 0.25).sum()),
        int((cvals > 0.5).sum()), len(flagged), time.time() - t0), flush=True)
    for r in flagged[:40]:
        print("  FLAG", r, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
