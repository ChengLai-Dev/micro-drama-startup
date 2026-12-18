# -*- coding: utf-8 -*-
"""
去字幕稳健掩码（通用模块，2026-12-18 固化《我靠囤货救全家》V5 实战经验）
=====================================================================
解决的问题（旧 SubtitleMasker 的两个盲区）：
  1) 灰描边/细笔画漏 seed：旧逻辑只把「白芯且近黑描边 dark_thresh」的点当种子，
     描边偏灰（实测最低灰度 ~103）的笔画完全不进掩码 → 原白字整块留在母带；
  2) 单字/双字字幕整帧漏检：旧逻辑要求一行 >=2 个主字形（min_primary=2），
     「爸」「一天」「这」这类 1–2 字字幕整帧 mask=0 → V1 从未处理。
本模块提供：
  - RobustMasker：基础掩码活跃帧 → 在 bbox 内放宽 seed（白芯 min>200/sat<75 且 dark<135 的 21×21 邻域，
    并集原掩码）再 15×15×2 膨胀；基础掩码整帧=0 但命中 forced_rects 的源帧 → 整行矩形掩码（整段连续帧全掩码，
    避免 STTN 参考邻帧字幕「抄字」）。
  - discover_missed_subtitle_candidates：基础掩码=0 但白芯像素明显、字形几何像字幕的帧段候选提示
    （只报告，不自动乱掩人物白衬衫；写 JSON 供人工确认后填 forced_rects，配置 auto_forced_apply 才自动并入）。
  - selftest()：纯 CPU 逻辑自检（不依赖 GPU/STTN 权重）。

配置（tools\\去字幕_STTN_通用_配置模板.json 的 robust_mask 块，旧剧缺省时用本文件 ROBUST_DEFAULTS）：
  enabled                    bool   默认 true（设 false 退化为旧 SubtitleMasker）
  seed_white_min             200    放宽 seed 白芯阈值 min(rgb)
  seed_white_sat_max         75     放宽 seed 饱和度上限 max-min
  seed_dark_thresh           135    放宽 seed 近黑描边阈值（旧 dark_thresh=95）
  seed_near_dark_kernel      21     放宽 seed 描边邻域核（奇数）
  bbox_pad_left/right/top/bottom 16/17/8/9  在基础掩码 bbox 外扩的范围
  forced_rects               []     [{"ep":5,"start_frame":7,"end_frame_excl":11,"note":"「爸」单字"}]
  forced_pad_left/right/top/bottom 18/19/10/11  强制整行矩形按白芯连通域 bbox 外扩
  forced_comp_min_area       15     强制矩形内白芯连通域最小面积
  forced_y_min_margin        4      强制矩形白芯连通域过滤：底边 >= row_y0 - 4
  forced_y_max_margin        11     强制矩形白芯连通域过滤：顶边 <= row_y1 + 11
  forced_fallback_half_w     0.28   无白芯连通域时兜底矩形半宽（占 W 比例，绕 center_x）
  forced_fallback_y_pad_top  3      兜底矩形上沿 = row_y0 - pad_top
  forced_fallback_y_pad_bot  12     兜底矩形下沿 = row_y1 + pad_bot
  auto_discover_forced       true   发现候选（报告用）
  auto_forced_min_white_px   1500   候选帧最小白芯像素数（单字字幕实测 >=2000）
  auto_forced_apply          false  是否自动把高置信候选当 forced_rects（默认否：宁保守，不乱掩白衬衫）
参考值来源：《我靠囤货救全家》V5 稳健掩码全片重跑（2026-12-18）；换剧可沿用参考值，但字幕带/字高参数
必须用该剧标定值（tools\\字幕带标定.py），硬样本小样通过后再跑全片。
"""
import json
import os

import cv2
import numpy as np

ROBUST_DEFAULTS = {
    "enabled": True,
    "seed_white_min": 200,
    "seed_white_sat_max": 75,
    "seed_dark_thresh": 135,
    "seed_near_dark_kernel": 21,
    "bbox_pad_left": 16,
    "bbox_pad_right": 17,
    "bbox_pad_top": 8,
    "bbox_pad_bottom": 9,
    "forced_rects": [],
    "forced_pad_left": 18,
    "forced_pad_right": 19,
    "forced_pad_top": 10,
    "forced_pad_bottom": 11,
    "forced_comp_min_area": 15,
    "forced_y_min_margin": 4,
    "forced_y_max_margin": 11,
    "forced_fallback_half_w": 0.28,
    "forced_fallback_y_pad_top": 3,
    "forced_fallback_y_pad_bot": 12,
    "auto_discover_forced": True,
    "auto_forced_min_white_px": 1500,
    "auto_forced_apply": False,
    "auto_forced_extend_min_white_px": 120,
    "auto_forced_extend_max_frames": 8,
}


def deep_update(base, override):
    out = dict(base)
    for k, v in (override or {}).items():
        out[k] = v
    return out


def _scaled_robust_defaults(cfg):
    """默认像素参数按 cfg.height/1920 等比缩放（1080x1920 标定基准）；显式写在 robust_mask 里的值不缩放。"""
    H = float(cfg.get("height") or 0)
    r = dict(ROBUST_DEFAULTS)
    if H <= 0:
        return r
    s = H / 1920.0
    for k in ("bbox_pad_left", "bbox_pad_right", "bbox_pad_top", "bbox_pad_bottom",
              "forced_pad_left", "forced_pad_right", "forced_pad_top", "forced_pad_bottom",
              "forced_y_min_margin", "forced_y_max_margin",
              "forced_fallback_y_pad_top", "forced_fallback_y_pad_bot"):
        r[k] = max(1, int(round(r[k] * s)))
    for k in ("forced_comp_min_area", "auto_forced_min_white_px", "auto_forced_extend_min_white_px"):
        r[k] = max(1, int(round(r[k] * s * s)))
    r["seed_near_dark_kernel"] = max(3, int(round(r["seed_near_dark_kernel"] * s)) | 1)
    return r


def get_robust_cfg(cfg):
    r = _scaled_robust_defaults(cfg)
    if isinstance(cfg.get("robust_mask"), dict):
        for k, v in cfg["robust_mask"].items():
            if not str(k).startswith("_"):
                r[k] = v
    return r


def normalize_forced_rects(cfg):
    """接受 dict 或 [ep,start,end_excl] 列表，统一成 dict 列表。"""
    r = get_robust_cfg(cfg)
    out = []
    for e in r.get("forced_rects") or []:
        if isinstance(e, dict):
            ep = int(e.get("ep", e.get("episode", 0)))
            a = int(e.get("start_frame", e.get("start", 0)))
            b = int(e.get("end_frame_excl", e.get("end", 0)))
            note = str(e.get("note", ""))
        else:
            ep, a, b = int(e[0]), int(e[1]), int(e[2])
            note = str(e[3]) if len(e) > 3 else ""
        if ep > 0 and b > a:
            out.append({"ep": ep, "start_frame": a, "end_frame_excl": b, "note": note})
    return out


def forced_range_hit(ep, src_frame, cfg):
    for e in normalize_forced_rects(cfg):
        if e["ep"] == ep and e["start_frame"] <= src_frame < e["end_frame_excl"]:
            return e
    return None


class RobustMasker:
    """包装旧 SubtitleMasker，提供稳健 seed 扩张 + 强制整行矩形掩码。"""

    def __init__(self, cfg, base_masker):
        self.c = cfg
        self.r = get_robust_cfg(cfg)
        self.base = base_masker
        self.W = int(cfg["width"])
        self.H = int(cfg["height"])
        self.by0 = int(cfg.get("band_y0", 0))
        self.by1 = int(cfg.get("band_y1", self.H))
        # 兼容旧工具：dilate_kernel / dilate_iters 在顶层；稳健块可覆盖
        self.dil_k = int(self.r.get("dilate_kernel", cfg.get("dilate_kernel", 15)))
        self.dil_it = int(self.r.get("dilate_iters", cfg.get("dilate_iters", 2)))
        self.k_dil = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (self.dil_k, self.dil_k))
        nk = int(self.r.get("seed_near_dark_kernel", 21)) | 1
        self.k_near = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (nk, nk))
        self.forced_ids = {(e["ep"], e["start_frame"], e["end_frame_excl"]) for e in normalize_forced_rects(cfg)}

    def _forced_rect(self, fr):
        c, r = self.c, self.r
        band = fr[self.by0:self.by1].astype(np.int16)
        mn = band.min(axis=2)
        mx = band.max(axis=2)
        wh = ((mn > int(c.get("white_thresh", 225))) & ((mx - mn) < int(c.get("sat_max", 55)))).astype(np.uint8)
        n, lab, stats, cent = cv2.connectedComponentsWithStats(wh, 8)
        ry0, ry1 = int(c.get("row_y0", self.by0)), int(c.get("row_y1", self.by1))
        ymin = ry0 - int(r.get("forced_y_min_margin", 4))
        ymax = ry1 + int(r.get("forced_y_max_margin", 11))
        min_area = int(r.get("forced_comp_min_area", 15))
        boxes = []
        max_h_comp = max(8, int(round(120 * self.H / 1920.0)))
        for i in range(1, n):
            x, y, w, h, area = [int(v) for v in stats[i]]
            ya = y + self.by0
            if area >= min_area and x >= int(0.04 * self.W) and x + w <= int(0.96 * self.W) \
                    and ya + h >= ymin and ya <= ymax and h <= max_h_comp:
                boxes.append((x, x + w, ya, ya + h))
        m = np.zeros((self.H, self.W), dtype=np.uint8)
        if boxes:
            x0 = max(0, min(b[0] for b in boxes) - int(r.get("forced_pad_left", 18)))
            x1 = min(self.W, max(b[1] for b in boxes) + int(r.get("forced_pad_right", 19)))
            y0 = max(0, min(b[2] for b in boxes) - int(r.get("forced_pad_top", 10)))
            y1 = min(self.H, max(b[3] for b in boxes) + int(r.get("forced_pad_bottom", 11)))
        else:
            cx = float(c.get("center_x", self.W / 2.0))
            hw = float(r.get("forced_fallback_half_w", 0.28)) * self.W
            x0 = max(0, int(round(cx - hw)))
            x1 = min(self.W, int(round(cx + hw)))
            y0 = max(0, ry0 - int(r.get("forced_fallback_y_pad_top", 3)))
            y1 = min(self.H, ry1 + int(r.get("forced_fallback_y_pad_bot", 12)))
        m[y0:y1, x0:x1] = 255
        return m

    def mask(self, fr, ep=None, src_frame=None):
        """返回 uint8 全帧掩码。ep/src_frame 给定才会启用 forced_rects。"""
        if not self.r.get("enabled", True):
            return self.base.mask(fr)
        m0 = self.base.mask(fr)
        if m0.any():
            c, r = self.c, self.r
            ys, xs = np.where(m0 > 0)
            x0 = max(0, int(xs.min()) - int(r.get("bbox_pad_left", 16)))
            x1 = min(self.W, int(xs.max()) + 1 + int(r.get("bbox_pad_right", 17)))
            y0 = max(self.by0, int(ys.min()) - int(r.get("bbox_pad_top", 8)))
            y1 = min(self.by1, int(ys.max()) + 1 + int(r.get("bbox_pad_bottom", 9)))
            band = fr[self.by0:self.by1].astype(np.int16)
            mn = band.min(axis=2)
            mx = band.max(axis=2)
            white = (mn > int(r.get("seed_white_min", 200))) & ((mx - mn) < int(r.get("seed_white_sat_max", 75)))
            dark = (mn < int(r.get("seed_dark_thresh", 135))).astype(np.uint8)
            near = cv2.dilate(dark, self.k_near) > 0
            rect = np.zeros((self.by1 - self.by0, self.W), dtype=bool)
            rect[y0 - self.by0:y1 - self.by0, x0:x1] = True
            seed = np.zeros((self.H, self.W), dtype=np.uint8)
            seed[self.by0:self.by1] = ((white & near & rect) | (m0[self.by0:self.by1] > 0)).astype(np.uint8) * 255
            return cv2.dilate(seed, self.k_dil, iterations=self.dil_it)
        if ep is not None and src_frame is not None and forced_range_hit(ep, src_frame, self.c):
            return self._forced_rect(fr)
        return m0


def _loose_glyph_like_components(fr, cfg):
    """独立于 SubtitleMasker 的宽松字形证据：只用于 forced 候选发现，不用于正式掩码。"""
    by0, by1 = int(cfg["band_y0"]), int(cfg["band_y1"])
    Hrow = max(1, int(cfg["row_y1"]) - int(cfg["row_y0"]))
    band = fr[by0:by1].astype(np.int16)
    mn = band.min(axis=2)
    mx = band.max(axis=2)
    wh = ((mn > int(cfg["white_thresh"])) & ((mx - mn) < int(cfg["sat_max"]))).astype(np.uint8)
    n, lab, stats, cent = cv2.connectedComponentsWithStats(wh, 8)
    H = float(cfg.get("height") or 1920)
    s = H / 1920.0
    comps = []
    for i in range(1, n):
        x, y, w, h, area = [int(v) for v in stats[i]]
        ya = y + by0
        bottom = ya + h
        if area < max(40.0, 0.5 * float(cfg.get("primary_min_area", 250))) * s * s:
            continue
        if w < int(cfg.get("primary_min_w", 6)) or w > int(cfg.get("primary_max_w", 142)):
            continue
        if h < 0.45 * float(cfg.get("primary_min_h", 33)) or h > int(cfg.get("primary_max_h", 99)):
            continue
        if bottom < int(cfg.get("glyph_bottom_min", 0)) - 8 or bottom > int(cfg.get("glyph_bottom_max", 10 ** 9)) + 10:
            continue
        if area / float(max(1, w * h)) > float(cfg.get("primary_max_fill", 0.9)) + 0.05:
            continue
        cy = float(cent[i][1]) + by0
        if cy < int(cfg.get("glyph_center_y_min", 0)) - 10 or cy > int(cfg.get("glyph_center_y_max", 10 ** 9)) + 10:
            continue
        comps.append({"x": x, "y": ya, "w": w, "h": h, "area": area, "bottom": bottom})
    return comps, int(wh.sum())


def discover_missed_subtitle_candidates(cfg, base_masker, edl, source_dir, source_pattern="第{ep}集.mp4", progress=None):
    """扫描 EDL 各段源帧：基础掩码整帧=0，但白芯像素多且宽松字形几何像字幕 → 合并连续帧为候选 forced 区间。

    保守策略：只报告候选（不自动改掩码，除非 robust_mask.auto_forced_apply=true）；
    宁少勿滥：白衬衫整片、亮景等若不像单行字幕几何不会进候选。
    """
    r = get_robust_cfg(cfg)
    min_wh = int(r.get("auto_forced_min_white_px", 1500))
    ext_min_wh = int(r.get("auto_forced_extend_min_white_px", 120))
    ext_max = int(r.get("auto_forced_extend_max_frames", 8))
    cand_frames = {}  # (ep, frame) -> info
    zero_wh = {}      # 基础掩码=0 的帧白芯数（用于把字幕淡入淡出邻帧一起并入候选区间）
    seg_bounds = {}
    caps = {}
    total = 0
    for seg in edl.get("segments", []):
        ep = int(seg["source"]["ep"])
        sf0, sf1 = int(seg["source"]["start_frame"]), int(seg["source"]["end_frame_excl"])
        seg_bounds.setdefault(ep, []).append((sf0, sf1))
        if ep not in caps:
            caps[ep] = cv2.VideoCapture(os.path.join(source_dir, source_pattern.format(ep=ep)))
        cap = caps[ep]
        cap.set(cv2.CAP_PROP_POS_FRAMES, sf0)
        for k in range(sf1 - sf0):
            ok, fr = cap.read()
            if not ok:
                break
            total += 1
            f = sf0 + k
            m = base_masker.mask(fr)
            if m.any():
                continue
            band = fr[int(cfg["band_y0"]):int(cfg["band_y1"])].astype(np.int16)
            mn = band.min(axis=2)
            mx = band.max(axis=2)
            wh_total = int(((mn > int(cfg["white_thresh"])) & ((mx - mn) < int(cfg["sat_max"]))).sum())
            zero_wh[(ep, f)] = wh_total
            if wh_total < min_wh:
                continue
            comps, _ = _loose_glyph_like_components(fr, cfg)
            if not comps:
                continue
            # 一行字幕：主字形至少 1 个；所有主字形在水平中心区域且成一个簇
            xs = [c["x"] for c in comps]
            if max(xs) - min(xs) > 0.9 * float(cfg["width"]):
                continue
            Hc = float(cfg.get("height") or 1920)
            big = [c for c in comps if c["h"] >= 0.5 * float(cfg.get("primary_min_h", 33))
                   or c["area"] >= 250.0 * (Hc / 1920.0) ** 2]
            if not big:
                continue
            cand_frames[(ep, f)] = {"white_px": wh_total, "glyph_comps": len(comps),
                                    "big_comps": len(big),
                                    "bbox": [min(xs) - int(cfg.get("line_x_pad_left", 16)),
                                             max(c["x"] + c["w"] for c in comps) + int(cfg.get("line_x_pad_right", 18))]}
            if progress and total % 500 == 0:
                progress("discover", total)
    for c in caps.values():
        c.release()
    # 按集合并相邻帧（允许 3 帧内淡入淡出空隙）
    keys = sorted(cand_frames.keys())
    ranges = []
    for ep, f in keys:
        info = cand_frames[(ep, f)]
        if ranges and ranges[-1]["ep"] == ep and f - ranges[-1]["end_frame_excl"] <= 3:
            g = ranges[-1]
            g["end_frame_excl"] = f + 1
            g["frames"] = g["end_frame_excl"] - g["start_frame"]
            g["white_px_min"] = min(g["white_px_min"], info["white_px"])
            g["white_px_max"] = max(g["white_px_max"], info["white_px"])
            g["glyph_comps_max"] = max(g["glyph_comps_max"], info["glyph_comps"])
        else:
            ranges.append({"ep": ep, "start_frame": f, "end_frame_excl": f + 1, "frames": 1,
                           "white_px_min": info["white_px"], "white_px_max": info["white_px"],
                           "glyph_comps_max": info["glyph_comps"], "note": "候选：基础掩码=0 且白芯/字形几何像单行字幕，待目检后填 forced_rects"})
    # 向两侧扩展：同段内、基础掩码=0、白芯>=ext_min_wh 的淡入淡出邻帧并入（最多 ext_max 帧/侧），防止填 forced 后尾帧残留
    for g in ranges:
        ep = g["ep"]
        bounds = seg_bounds.get(ep, [])
        lo = min(b[0] for b in bounds) if bounds else 0
        hi = max(b[1] for b in bounds) if bounds else 0
        n_ext = 0
        while n_ext < ext_max and g["start_frame"] - 1 >= lo and zero_wh.get((ep, g["start_frame"] - 1), -1) >= ext_min_wh:
            g["start_frame"] -= 1; n_ext += 1
        n_ext = 0
        while n_ext < ext_max and zero_wh.get((ep, g["end_frame_excl"]), -1) >= ext_min_wh:
            g["end_frame_excl"] += 1; n_ext += 1
        g["frames"] = g["end_frame_excl"] - g["start_frame"]
    return {"total_frames_scanned": total, "candidate_ranges": ranges}


def append_auto_forced(cfg, candidates):
    """把候选区间并入 cfg['robust_mask']['forced_rects']（仅当 auto_forced_apply=true 时在 run 使用）。"""
    r = get_robust_cfg(cfg)
    merged = normalize_forced_rects(cfg)
    have = {(e["ep"], e["start_frame"], e["end_frame_excl"]) for e in merged}
    for c in candidates.get("candidate_ranges", []):
        key = (int(c["ep"]), int(c["start_frame"]), int(c["end_frame_excl"]))
        if key not in have:
            merged.append({"ep": key[0], "start_frame": key[1], "end_frame_excl": key[2], "note": "auto_candidate"})
    r2 = dict(r)
    r2["forced_rects"] = merged
    out = dict(cfg)
    out["robust_mask"] = r2
    return out


def imwrite_u(path, img, quality=95):
    ok, buf = cv2.imencode(os.path.splitext(path)[1] or ".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
    if not ok:
        raise RuntimeError("imencode fail: " + path)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as f:
        f.write(buf.tobytes())


# ------------------------------- selftest -------------------------------
def selftest():
    """纯 CPU 逻辑自检：不依赖 GPU / 模型权重 / 真实剧集。"""
    # 构造 cfg（1080x1920 布局，参考囤货）
    cfg = {
        "width": 1080, "height": 1920, "band_y0": 1233, "band_y1": 1337,
        "white_thresh": 225, "sat_max": 55, "row_y0": 1239, "row_y1": 1334,
        "glyph_bottom_min": 1309, "glyph_bottom_max": 1325,
        "glyph_center_y_min": 1250, "glyph_center_y_max": 1320,
        "primary_min_area": 277, "primary_min_w": 6, "primary_max_w": 142,
        "primary_min_h": 33, "primary_max_h": 99, "primary_max_fill": 0.9,
        "dilate_kernel": 15, "dilate_iters": 2, "center_x": 538,
        "line_x_pad_left": 16, "line_x_pad_right": 18,
        "robust_mask": {"enabled": True, "forced_rects": [{"ep": 5, "start_frame": 7, "end_frame_excl": 11, "note": "爸"}]},
    }

    class StubBase:
        def __init__(self):
            self.k_dil = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
            self.c = cfg
            self.mode = "zero"

        def mask(self, fr):
            m = np.zeros((cfg["height"], cfg["width"]), dtype=np.uint8)
            if self.mode == "bbox":
                # 模拟旧掩码：行 bbox 覆盖整行高度，但灰描边笔画（右侧 560..600）漏 seed 未进掩码
                m[1250:1325, 300:640] = 255
            return m

    base = StubBase()
    rm = RobustMasker(cfg, base)
    # 1) 基础掩码=0 + forced 命中 → 整行矩形掩码覆盖白字
    fr = np.full((1920, 1080, 3), 20, dtype=np.uint8)
    fr[1250:1321, 530:602] = 250  # 白色「爸」方块
    base.mode = "zero"
    m_hit = rm.mask(fr, ep=5, src_frame=8)
    m_miss = rm.mask(fr, ep=5, src_frame=12)
    assert m_hit[1250:1321, 530:602].min() == 255, "forced rect 应覆盖整字"
    assert int((m_hit > 0).sum()) > 2000, "forced rect 面积应远大于字形"
    assert int(m_miss.sum()) == 0, "非 forced 帧且基础掩码=0 应返回 0（宁保守）"
    # 2) 基础掩码活跃帧：放宽 seed 应覆盖描边偏灰（min=110）的笔画
    base.mode = "bbox"
    fr2 = np.full((1920, 1080, 3), 30, dtype=np.uint8)
    fr2[1255:1300, 300:420] = 250
    fr2[1250:1321, 560:600] = 252  # 旧掩码漏掉的右侧白笔画（框内的漏 seed 区域）
    fr2[1248:1250, 558:602] = 110  # 灰描边（110 介于旧 dark_thresh=95 与 放宽 135 之间）
    fr2[1321:1323, 558:602] = 110
    fr2[1248:1323, 558:560] = 110
    fr2[1248:1323, 600:602] = 110
    m_act = rm.mask(fr2, ep=5, src_frame=100)
    assert m_act[1250:1321, 560:600].min() == 255, "放宽 seed 应把灰描边白笔画纳入掩码"
    assert int((m_act > 0).sum()) > int((base.mask(fr2) > 0).sum()), "稳健掩码应大于旧掩码"
    # 3) robust enabled=false 退化为旧掩码
    cfg_off = dict(cfg); cfg_off["robust_mask"] = {"enabled": False}
    rm_off = RobustMasker(cfg_off, base)
    assert np.array_equal(rm_off.mask(fr2, ep=5, src_frame=100), base.mask(fr2)), "enabled=false 应等价旧掩码"
    # 4) normalize_forced_rects 两种写法
    cfg2 = {"robust_mask": {"forced_rects": [[5, 7, 11, "爸"], {"ep": 15, "start_frame": 749, "end_frame_excl": 764}]}}
    nr = normalize_forced_rects(cfg2)
    assert len(nr) == 2 and nr[0]["ep"] == 5 and nr[1]["end_frame_excl"] == 764
    # 5) 候选发现用组件函数：单字「爸」应被认出宽松字形（镂空环状模拟字形，fill≈0.7）
    fr3 = np.full((1920, 1080, 3), 20, dtype=np.uint8)
    fr3[1250:1321, 530:602] = 250
    fr3[1265:1305, 545:587] = 20
    comps, wh_total = _loose_glyph_like_components(fr3, cfg)
    assert wh_total > 1500 and len(comps) >= 1, "单字字幕白芯应被宽松字形识别"
    # 6) append_auto_forced 合并去重
    merged = append_auto_forced(cfg2, {"candidate_ranges": [{"ep": 5, "start_frame": 7, "end_frame_excl": 11},
                                                            {"ep": 3, "start_frame": 1, "end_frame_excl": 3}]})
    assert len(normalize_forced_rects(merged)) == 3
    print("SELFTEST 去字幕_稳健掩码 PASS (6 cases)")
    return 0


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "--selftest":
        sys.exit(selftest())
    print("usage: python tools\\去字幕_稳健掩码.py --selftest（模块，由 工具_去字幕一键.py / 去字幕_独立验收.py 调用）")
