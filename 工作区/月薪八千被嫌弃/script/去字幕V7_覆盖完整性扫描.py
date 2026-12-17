# -*- coding: utf-8 -*-
# V7 掩码覆盖完整性扫描：对全部 active 帧，检查掩码之外是否还有“高亮低饱和白芯 + 近黑描边”的字形样碎片（可能被漏抹/泄漏给 STTN）
# 条件：离掩码>7px、在字幕行 y1350..1443、距行包围盒 x 左右各 150px 内、连通域 h≥18、area≥80、底部 y≥1395
import json
import os
import sys
import time
import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from 去字幕_掩码V5 import glyph_mask_v5, _band_info, BAND_Y0, BAND_Y1, W, K19, CENTER_X

ROOT = os.path.dirname(HERE)
SCAN = os.path.join(ROOT, "中间产物", "去字幕V7小样", "mask_scan.json")
K17 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 17))


def main():
    t0 = time.time()
    scan = json.load(open(SCAN, encoding="utf-8"))
    rows = {int(r["out"]): r for r in scan["rows"]}
    edl = json.load(open(os.path.join(ROOT, "中间产物", "EDL_决策.json"), encoding="utf-8"))
    caps = {}
    flagged = []
    low_prim = []
    n_act = 0
    for s in edl["segments"]:
        ep = int(s["source"]["ep"])
        S = int(s["source"]["start_frame"])
        F = int(s["frames"])
        out0 = int(s["out_start_frame"])
        if ep not in caps:
            caps[ep] = cv2.VideoCapture(os.path.join(ROOT, "原片", "第%d集.mp4" % ep))
        cap = caps[ep]
        cap.set(cv2.CAP_PROP_POS_FRAMES, S)
        for k in range(F):
            ok, fr = cap.read()
            of = out0 + k
            if of not in rows:
                continue
            n_act += 1
            r = rows[of]
            m, parts = glyph_mask_v5(fr, True)
            nprim = parts["n_primary"]
            if nprim <= 2:
                low_prim.append({"out": of, "seg": s["id"], "ep": ep, "src": S + k, "n_prim": nprim, "rect": parts["rect"]})
            mn, mx = _band_info(fr)
            white_loose = (mn > 205) & ((mx - mn) < 70)
            dark = (mn < 95).astype(np.uint8)
            near_dark = cv2.dilate(dark, K19) > 0
            mb = m[BAND_Y0:BAND_Y1] > 0
            far_out = ~(cv2.dilate(mb.astype(np.uint8), K17) > 0)
            cand = (white_loose & near_dark & far_out).astype(np.uint8)
            # 限制 y 1350..1443 与 x 包围盒±150
            y0 = 1350 - BAND_Y0
            y1 = 1443 - BAND_Y0
            x0 = max(0, r["rect"][0] - 150)
            x1 = min(W, r["rect"][2] + 150)
            reg = np.zeros_like(cand)
            reg[y0:y1, x0:x1] = cand[y0:y1, x0:x1]
            if reg.any():
                n, lab, st, cent = cv2.connectedComponentsWithStats(reg, 8)
                hits = []
                for i in range(1, n):
                    x, y, w, h, area = [int(v) for v in st[i]]
                    if h >= 18 and area >= 80 and (y + h + BAND_Y0) >= 1395:
                        hits.append([x, y + BAND_Y0, w, h, area])
                if hits:
                    flagged.append({"out": of, "seg": s["id"], "ep": ep, "src": S + k, "n_prim": nprim,
                                    "rect": parts["rect"], "hits": hits[:8], "n_hits": len(hits)})
    for c in caps.values():
        c.release()
    rep = {"active_scanned": n_act, "flagged_frames": len(flagged),
           "flagged_by_seg": {}, "flagged": flagged[:300],
           "low_prim_frames": len(low_prim), "low_prim_by_seg": {}, "low_prim": low_prim[:300],
           "elapsed_s": round(time.time() - t0, 1)}
    from collections import Counter
    rep["flagged_by_seg"] = dict(Counter(x["seg"] for x in flagged))
    rep["low_prim_by_seg"] = dict(Counter(x["seg"] for x in low_prim))
    json.dump(rep, open(os.path.join(ROOT, "中间产物", "去字幕V7小样", "覆盖完整性扫描.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("DONE active=%d flagged=%d segs=%s low_prim=%d segs=%s elapsed=%.1fs" % (
        n_act, len(flagged), rep["flagged_by_seg"], len(low_prim), rep["low_prim_by_seg"], time.time() - t0), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
