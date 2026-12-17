# -*- coding: utf-8 -*-
# 去字幕掩码 V5（V7 母带用）：只认字幕字形行；白芯连通域找主字形→按居中行包围盒取回该行全部白芯笔画
#（不设 fill/area 碎片门槛、不按连通域过滤合并块）；细笔画/白底白字按“近黑描边”归属；15×15 椭圆膨胀 2 次。
# 口径：无主字形帧 mask=0（白评论气泡/白衣大块、无字幕帧一律原样保留）。
import os
import cv2
import numpy as np

W, H = 1080, 1920
BAND_Y0, BAND_Y1 = 1345, 1445      # 原字幕白芯带（实测白芯 y1361–1429）
CENTER_X = 540
K15 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
K19 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (19, 19))
K3 = np.ones((3, 3), np.uint8)


def _band_info(fr):
    band = fr[BAND_Y0:BAND_Y1].astype(np.int16)
    mn = band.min(axis=2)
    mx = band.max(axis=2)
    return mn, mx


def find_primaries(fr):
    """返回 (primaries_indices, xs0, xs1, ys0, ys1)；坐标相对 BAND_Y0（y 已加回）。
    v5.2：主字形=面积≥250、宽 6..135、高 32..95、fill≤0.90、字底落在 y1418..1434、字心 y1362..1430；
    字顶高于 1358 的（白底/白裙与字顶粘连）须高≥60（整字）才算。该组几何挡住白衣/亮钻/椅轮等白色高光碎片，
    又能收下亮墙碎片（N012 只露下半截）与白裙上的双字行（O011「场面」字顶与白裙粘连）。"""
    mn, mx = _band_info(fr)
    white_hi = ((mn > 225) & ((mx - mn) < 55)).astype(np.uint8)
    n, labels, stats, cent = cv2.connectedComponentsWithStats(white_hi, 8)
    prim = []
    for i in range(1, n):
        x, y, w, h, area = [int(v) for v in stats[i]]
        if area < 250 or w < 6 or w > 135 or h < 32 or h > 95:
            continue
        y_abs = y + BAND_Y0
        bottom = y_abs + h
        if bottom < 1418 or bottom > 1434:
            continue
        if y_abs < 1358 and h < 60:
            continue
        if area / float(w * h) > 0.90:
            continue
        cy = float(cent[i][1]) + BAND_Y0
        if cy < 1362 or cy > 1430:
            continue
        prim.append(i)
    if not prim:
        return prim, 0, 0, 0, 0
    # 按水平位置聚类（相邻字心间隔≤130px），取最大簇为字幕行；孤立白块（如画面边角高光）不参与行包围盒
    prim.sort(key=lambda i: float(cent[i][0]))
    clusters = [[prim[0]]]
    for i in prim[1:]:
        if float(cent[i][0]) - float(cent[clusters[-1][-1]][0]) > 200.0:
            clusters.append([i])
        else:
            clusters[-1].append(i)
    best = max(clusters, key=lambda c: (len(c), sum(int(stats[i][4]) for i in c)))
    if len(best) < 2:
        return best, 0, 0, 0, 0
    xs0 = min(int(stats[i][0]) for i in best)
    xs1 = max(int(stats[i][0]) + int(stats[i][2]) for i in best)
    ys0 = min(int(stats[i][1]) for i in best)
    ys1 = max(int(stats[i][1]) + int(stats[i][3]) for i in best)
    return best, xs0, xs1, ys0, ys1


def glyph_mask_v5(fr, return_parts=False):
    """V5 掩码：主字形(高≥30、宽≤135、非实心块)≥2 认定有字幕行；
    行包围盒按画面居中对称外扩到整行（覆盖白底合并字）；盒内 高亮低饱和 且 近黑描边 的白芯全部作种子；
    15×15 椭圆膨胀 2 次。无字幕帧返回全 0。"""
    mn, mx = _band_info(fr)
    prim, xs0, xs1, ys0, ys1 = find_primaries(fr)
    if len(prim) < 2:
        m = np.zeros((H, W), dtype=np.uint8)
        if return_parts:
            return m, {"active": False, "n_primary": len(prim)}
        return m
    xl = min(xs0, 2 * CENTER_X - xs1)
    xr = max(xs1, 2 * CENTER_X - xs0)
    x0 = max(0, xl - 16)
    x1 = min(W, xr + 18)
    # 行纵向固定取字幕白芯带全高（1350..1442）：N012 亮墙帧只露半截碎片，不能按碎片 bbox 截掉字顶
    y0 = 1350
    y1 = 1443
    rect = np.zeros((BAND_Y1 - BAND_Y0, W), dtype=np.uint8)
    rect[y0 - BAND_Y0:y1 - BAND_Y0, x0:x1] = 1
    # 高亮低饱和白芯（略放宽阈值，防细笔画掉芯；由“近黑描边”限定只取字形附近）
    white = ((mn > 205) & ((mx - mn) < 70))
    dark = (mn < 95).astype(np.uint8)
    near_dark = cv2.dilate(dark, K19) > 0
    seed = (white & near_dark & (rect > 0)).astype(np.uint8)
    d = cv2.dilate(seed * 255, K15, iterations=2)
    m = np.zeros((H, W), dtype=np.uint8)
    m[BAND_Y0:BAND_Y1] = d
    if return_parts:
        parts = {
            "active": True, "n_primary": len(prim),
            "rect": [int(x0), int(y0), int(x1), int(y1)],
            "seed_px": int(seed.sum()), "mask_px": int((d > 0).sum()),
            "white_in_rect_unmasked": int(((white & (rect > 0)) & (d == 0)).sum()),
        }
        return m, parts
    return m
