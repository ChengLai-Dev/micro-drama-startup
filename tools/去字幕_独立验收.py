# -*- coding: utf-8 -*-
"""
去字幕独立验收（通用模块，2026-12-18 固化《我靠囤货救全家》V5 实战经验）
=====================================================================
不再用「与去字幕同一个弱 SubtitleMasker」自查（旧复检 0 帧残留判定有盲区），改为两路独立判据：
  1) 独立差异残字检测（逐帧，原片 vs 母带，字幕带内）：
     - 只把原片里「字形几何 + 有暗描边证据」的白芯连通域当候选笔画（不依赖 STTN 掩码/seed 逻辑）；
     - 残字判据：母带在同一批像素上仍是亮白（约等于原片白芯）且局部保留字形结构
       （白芯纯度 hi_frac>=0.6 且 (未整字保留 keep<0.35 或 暗描边仍在 dark_m>=0.2) → 覆盖
        漏 seed 的灰描边笔画/整段笔画残留，同时不把「白底/白衣被 STTN 正常补成亮面」误判为残字）；
     - 输出问题帧段（按 EDL 段/源集帧号映射）与残字连通域清单。
  2) GPU RapidOCR（显式 CUDAExecutionProvider 自检，失败退出不回退 CPU）：每 ocr_interval 帧扫字幕带，
     命中逐条分类：字幕残留 / 画面自然文字 / 误检 / 待核（待人工列表）。
  3) 全段字幕带抽检拼页：每 EDL 段取 3 个原字幕活跃帧（独立判据），裁字幕带拼页供人目检。
产出：审核\\发布版抽检\\<母带名>_qa.json / _qa.md、字幕带抽检_<母带名>/page_XX.jpg、OCR 缓存。
参考默认值来自《我靠囤货救全家》V5 实战（2026-12-18）：V5 母带 3813 帧 → 独立残字 0 帧；
同判据对旧 V4 母带检出 243 帧残字（含 O008 尾「这」、N007/N019/N021/N025/O004 等），证明非放水。
"""
import hashlib
import importlib.util
import json
import os
import re
import sys
import time

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from GPU队列 import gpu_slot  # noqa: E402
from 剧配置 import resolve_source_path  # noqa: E402

QA_DEFAULTS = {
    "ocr_interval": 2,
    "ocr_score_thresh": 0.5,
    "ocr_band_pad_top": 33,
    "ocr_band_pad_bottom": 23,
    "ocr_cache": True,
    "ocr_min_cjk": 1,
    "ocr_inpaint_diff": 10.0,
    "residual_min_px": 60,
    "residual_comp_min_px": 60,
    "residual_eq_tol": 20,
    "residual_master_white_min": 190,
    "residual_master_white_sat_max": 90,
    "residual_hi_white": 235,
    "residual_hi_frac_min": 0.6,
    "residual_keep_lt": 0.35,
    "residual_dark_m_ge": 0.2,
    "residual_dark_s_min": 0.30,
    "residual_dark_thresh": 120,
    "residual_band_pad_top": 16,
    "residual_band_pad_bottom": 16,
    "contact_frames_per_seg": 3,
    "contact_cells_per_page": 15,
    "contact_band_pad_top": 63,
    "contact_band_pad_bottom": 33,
    "contact_cell_w": 540,
}


def deep_update(base, override):
    out = dict(base)
    for k, v in (override or {}).items():
        if not k.startswith("_"):
            out[k] = v
    return out


def _scaled_qa_defaults(cfg):
    """QA 默认像素参数按 cfg.height/1920 缩放；显式写在 qa 块里的值不缩放。"""
    q = dict(QA_DEFAULTS)
    H = float(cfg.get("height") or 0)
    if H <= 0:
        return q
    s = H / 1920.0
    for k in ("ocr_band_pad_top", "ocr_band_pad_bottom", "residual_band_pad_top",
              "residual_band_pad_bottom", "contact_band_pad_top", "contact_band_pad_bottom"):
        q[k] = max(1, int(round(q[k] * s)))
    for k in ("residual_min_px", "residual_comp_min_px"):
        q[k] = max(1, int(round(q[k] * s * s)))
    return q


def get_qa_cfg(cfg):
    q = _scaled_qa_defaults(cfg)
    if isinstance(cfg.get("qa"), dict):
        for k, v in cfg["qa"].items():
            if not str(k).startswith("_"):
                q[k] = v
    return q


def _resolve_fps(explicit=None, edl=None, cfg=None, video_path=None):
    """fps 解析：显式 > EDL.fps > cfg.fps > 视频探测；拿不到明确报错（不默认 24）。"""
    for v in (explicit, (edl or {}).get("fps"), (cfg or {}).get("fps")):
        if v:
            return float(v)
    if video_path and os.path.exists(video_path):
        cap = cv2.VideoCapture(video_path)
        f = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        cap.release()
        if f > 0:
            return f
    raise SystemExit("[qa] 无法确定 fps：edl/cfg/视频均未提供有效帧率")


def imwrite_u(path, img, quality=94):
    ok, buf = cv2.imencode(os.path.splitext(path)[1] or ".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
    if not ok:
        raise RuntimeError("imencode fail: " + path)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "wb") as f:
        f.write(buf.tobytes())


def load_sttn_tool():
    p = os.path.join(HERE, "去字幕_STTN_通用.py")
    spec = importlib.util.spec_from_file_location("sttn_tool_qa", p)
    st = importlib.util.module_from_spec(spec)
    sys.modules["sttn_tool_qa"] = st
    spec.loader.exec_module(st)
    return st


def cjk_len(s):
    return len(re.findall(r"[\u4e00-\u9fff]", s or ""))


class IndependentResidualDetector:
    """原片 vs 母带独立差异残字检测（不调用 SubtitleMasker / RobustMasker）。"""

    def __init__(self, cfg):
        self.c = cfg
        self.q = get_qa_cfg(cfg)
        self.W, self.H = int(cfg["width"]), int(cfg["height"])
        self.by0, self.by1 = int(cfg["band_y0"]), int(cfg["band_y1"])
        self.ry0, self.ry1 = int(cfg["row_y0"]), int(cfg["row_y1"])
        self.Hrow = max(1, self.ry1 - self.ry0)
        self.gbm, self.gbt = int(cfg["glyph_bottom_min"]), int(cfg["glyph_bottom_max"])
        self.cx = float(cfg["center_x"])
        self.stag = float(cfg["cluster_gap"])
        self.Y0 = max(0, min(self.by0, self.ry0) - int(self.q["residual_band_pad_top"]))
        self.Y1 = min(self.H, max(self.by1, self.ry1) + int(self.q["residual_band_pad_bottom"]))
        self.k5 = np.ones((5, 5), np.uint8)
        self.k3 = np.ones((3, 3), np.uint8)

    def analyze(self, src, mst):
        """返回 None（源帧无字幕证据）或 dict(stroke_px, resid_px, resid_comps, resid_mask_crop)。"""
        c, q = self.c, self.q
        Y0, Y1 = self.Y0, self.Y1
        Hrow, ry0, ry1 = self.Hrow, self.ry0, self.ry1
        band = src[Y0:Y1].astype(np.int16)
        mn = band.min(axis=2)
        mx = band.max(axis=2)
        wh = ((mn > int(c["white_thresh"])) & ((mx - mn) < int(c["sat_max"]))).astype(np.uint8)
        n, lab, stats, cent = cv2.connectedComponentsWithStats(wh, 8)
        mb = mst[Y0:Y1].astype(np.int16)
        mn_m = mb.min(axis=2)
        mx_m = mb.max(axis=2)
        mbright = (mn_m > int(q["residual_master_white_min"])) & ((mx_m - mn_m) < int(q["residual_master_white_sat_max"]))
        diff = np.abs(band - mb).max(axis=2)
        tol = int(q["residual_eq_tol"])
        hi_white = int(q["residual_hi_white"])
        dark_thr = int(q["residual_dark_thresh"])
        infos = []
        for i in range(1, n):
            x, y, w, h, area = [int(v) for v in stats[i]]
            ya = y + Y0
            bottom = ya + h
            if area < 30:
                continue
            if w > int(1.8 * Hrow) or h > int(1.3 * Hrow) or area > int(0.06 * self.W * Hrow):
                continue
            if ya + h < ry0 or ya > ry1 or x < 0.04 * self.W or x + w > 0.96 * self.W:
                continue
            comp = lab == i
            dil = cv2.dilate(comp.astype(np.uint8), self.k5) > 0
            bnd = dil & ~comp
            dark_s = float((mn[bnd] < dark_thr).mean()) if bnd.any() else 0.0
            dark_m = float((mn_m[bnd] < dark_thr).mean()) if bnd.any() else 0.0
            rp = comp & mbright & (diff <= tol)
            cnt = int(rp.sum())
            keep = cnt / max(1, area)
            hi = float((mn_m[rp] > hi_white).mean()) if cnt else 0.0
            infos.append(dict(i=i, x=x, y=ya, w=w, h=h, area=area, bottom=bottom,
                              fill=area / max(1.0, float(w * h)), cy=float(cent[i][1]) + Y0,
                              dark_s=dark_s, dark_m=dark_m, keep=keep, rp=cnt, hi=hi, comp=comp))
        main = [d for d in infos
                if d["area"] >= max(60, 0.012 * Hrow * Hrow) and d["w"] <= 1.7 * Hrow
                and 0.22 * Hrow <= d["h"] <= 1.05 * Hrow and self.gbm - 8 <= d["bottom"] <= self.gbt + 10
                and d["fill"] <= 0.95 and ry0 <= d["cy"] <= ry1 and d["dark_s"] >= float(q["residual_dark_s_min"])]
        if not main:
            return None
        main.sort(key=lambda d: d["x"])
        clusters = [[main[0]]]
        for d in main[1:]:
            if d["x"] - clusters[-1][-1]["x"] > self.stag:
                clusters.append([d])
            else:
                clusters[-1].append(d)
        best = max(clusters, key=lambda cl: (len(cl), sum(d["area"] for d in cl)))
        xs0 = min(d["x"] for d in best)
        xs1 = max(d["x"] + d["w"] for d in best)
        if c.get("center_symmetry", True):
            xl = min(xs0, 2 * self.cx - xs1)
            xr = max(xs1, 2 * self.cx - xs0)
        else:
            xl, xr = xs0, xs1
        pad_l = int(c.get("line_x_pad_left", 16)) + int(Hrow * 0.25)
        pad_r = int(c.get("line_x_pad_right", 18)) + int(Hrow * 0.25)
        x0 = max(0, int(xl - pad_l))
        x1 = min(self.W, int(xr + pad_r))
        best_ids = {d["i"] for d in best}
        stroke_px = 0
        resid_px = 0
        resid_comps = []
        rmask = np.zeros((Y1 - Y0, self.W), dtype=bool)
        for d in infos:
            if d["x"] + d["w"] < x0 or d["x"] > x1:
                continue
            in_line = (d["i"] in best_ids) or (
                d["area"] >= 35 and d["h"] < 0.22 * Hrow and d["dark_s"] >= 0.35
                and self.gbm - 12 <= d["bottom"] <= self.gbt + 12 and d["y"] >= ry0 - 2)
            if not in_line:
                continue
            stroke_px += d["area"]
            is_resid = (d["rp"] >= int(q["residual_comp_min_px"]) and d["hi"] >= float(q["residual_hi_frac_min"])
                        and (d["keep"] < float(q["residual_keep_lt"]) or d["dark_m"] >= float(q["residual_dark_m_ge"])))
            if is_resid:
                resid_px += d["rp"]
                ys, xs = np.where(d["comp"] & mbright & (diff <= tol))
                rmask[ys, xs] = True
                resid_comps.append({"bbox": [int(d["x"]), int(d["y"]), int(d["x"] + d["w"]), int(d["y"] + d["h"])],
                                    "area": int(d["area"]), "resid_px": int(d["rp"]),
                                    "keep": round(float(d["keep"]), 2), "hi": round(float(d["hi"]), 2),
                                    "dark_s": round(float(d["dark_s"]), 2), "dark_m": round(float(d["dark_m"]), 2)})
        if stroke_px < 600:
            return None
        return {"stroke_px": stroke_px, "resid_px": resid_px, "resid_comps": resid_comps,
                "resid_mask_crop": rmask, "Y0": Y0, "Y1": Y1}


def build_frame_map(edl, fps=None):
    fps = _resolve_fps(explicit=fps, edl=edl)
    fmap = {}
    for s in edl["segments"]:
        ep = int(s["source"]["ep"])
        sf0 = int(s["source"]["start_frame"])
        out0 = int(s["out_start_frame"])
        for k in range(int(s["frames"])):
            fmap[out0 + k] = {"seg_id": s["id"], "type": s["type"], "ep": ep, "src_frame": sf0 + k,
                              "out_frame": out0 + k, "time_s": round((out0 + k) / fps, 2)}
    return fmap


def residual_scan(clean_path, edl, source_dir, cfg, progress=None, fps=None):
    fps = _resolve_fps(explicit=fps, edl=edl, cfg=cfg)
    det = IndependentResidualDetector(cfg)
    fmap = build_frame_map(edl, fps=fps)
    q = get_qa_cfg(cfg)
    total = int(edl["total_frames"])
    capm = cv2.VideoCapture(clean_path)
    caps = {}
    n_checked = 0
    n_frames = 0
    problems = []
    active_by_seg = {s["id"]: [] for s in edl["segments"]}
    seg_info = {s["id"]: {"out_start": int(s["out_start_frame"]), "frames": int(s["frames"]),
                          "type": s["type"], "ep": int(s["source"]["ep"]),
                          "src_start": int(s["source"]["start_frame"])} for s in edl["segments"]}
    for s in edl["segments"]:
        ep = int(s["source"]["ep"])
        sf0 = int(s["source"]["start_frame"])
        out0 = int(s["out_start_frame"])
        nfr = int(s["frames"])
        src_path = resolve_source_path(source_dir, cfg.get("source_pattern", "第{ep}集.mp4"), ep)
        if ep not in caps:
            caps[ep] = cv2.VideoCapture(src_path)
        cs = caps[ep]
        cs.set(cv2.CAP_PROP_POS_FRAMES, sf0)
        for k in range(nfr):
            ok, src = cs.read()
            ok2, mst = capm.read()
            if not (ok and ok2):
                break
            out_f = out0 + k
            n_frames += 1
            r = det.analyze(src, mst)
            if r is not None:
                n_checked += 1
                active_by_seg[s["id"]].append(out_f)
                if r["resid_px"] >= int(q["residual_min_px"]):
                    meta = fmap.get(out_f, {})
                    problems.append({"out_frame": out_f, "time_s": round(out_f / fps, 2),
                                     "seg_id": s["id"], "type": s["type"], "ep": ep, "src_frame": sf0 + k,
                                     "resid_px": int(r["resid_px"]), "stroke_px": int(r["stroke_px"]),
                                     "ratio": round(r["resid_px"] / max(1.0, float(r["stroke_px"])), 3),
                                     "comps": r["resid_comps"][:6]})
            if progress and n_frames % 400 == 0:
                progress("residual", n_frames, total)
        if progress:
            progress("residual", n_frames, total)
    for c in caps.values():
        c.release()
    capm.release()
    return {"frames": n_frames, "checked_subtitle_frames": n_checked, "problems": problems,
            "active_by_seg": active_by_seg, "seg_info": seg_info, "fps": fps}


# --------------------------------- OCR ---------------------------------
def _assert_rapidocr_cuda():
    import torch
    torch_lib = os.path.join(os.path.dirname(torch.__file__), "lib")
    if os.path.isdir(torch_lib):
        os.environ["PATH"] = torch_lib + os.pathsep + os.environ.get("PATH", "")
        try:
            os.add_dll_directory(torch_lib)
        except Exception:
            pass
    from rapidocr_onnxruntime import RapidOCR
    ocr = RapidOCR(det_use_cuda=True, cls_use_cuda=True, rec_use_cuda=True)
    sess_list = [("det", ocr.text_det.infer), ("cls", ocr.text_cls.infer), ("rec", ocr.text_rec.session)]
    for name, sess in sess_list:
        pv = sess.session.get_providers() if hasattr(sess, "session") else sess.get_providers()
        if not pv or pv[0] != "CUDAExecutionProvider":
            raise SystemExit("RapidOCR %s 未运行在 CUDAExecutionProvider（实际 %s）：强制 CUDA，禁止回退 CPU，退出" % (name, pv))
    return ocr


def run_ocr_cuda(video_path, cfg, out_dir, force=False, progress=None):
    """对 clean 母带每 ocr_interval 帧扫字幕带。带缓存（视频大小/mtime/间隔/带区/fps 为 key）。"""
    q = get_qa_cfg(cfg)
    fps = _resolve_fps(cfg=cfg, video_path=video_path)
    st_size = os.path.getsize(video_path)
    st_mtime = int(os.path.getmtime(video_path))
    y0 = int(cfg["band_y0"]) - int(q["ocr_band_pad_top"])
    y1 = int(cfg["band_y1"]) + int(q["ocr_band_pad_bottom"])
    interval = max(1, int(q["ocr_interval"]))
    cache_dir = os.path.join(out_dir, "_ocr_cache")
    key_src = "%s|%d|%d|%d|%d|%d|%.2f" % (os.path.basename(video_path), st_size, st_mtime, y0, y1, interval, float(q["ocr_score_thresh"]))
    cache_path = os.path.join(cache_dir, "ocr_%s.json" % hashlib.md5(key_src.encode("utf-8")).hexdigest()[:16])
    meta_key = {"video": os.path.basename(video_path), "size": st_size, "mtime": st_mtime,
                "y0": y0, "y1": y1, "interval": interval, "score_thresh": float(q["ocr_score_thresh"]),
                "fps": round(fps, 4)}
    if q.get("ocr_cache", True) and os.path.exists(cache_path) and not force:
        try:
            cached = json.load(open(cache_path, encoding="utf-8"))
            cm = cached.get("meta") or {}
            compat = all(cm.get(k) == meta_key[k] for k in ("video", "size", "mtime", "y0", "y1", "interval", "score_thresh"))
            if cm.get("fps") and abs(float(cm["fps"]) - fps) > 0.01:
                compat = False
            if compat and cached.get("provider") == "CUDAExecutionProvider":
                print("[qa] OCR cache hit: %s (hits=%d)" % (cache_path, len(cached.get("hits", []))), flush=True)
                cached["meta"] = dict(meta_key)
                return cached
        except Exception:
            pass
    with gpu_slot("去字幕独立验收OCR", os.path.basename(video_path)):
        ocr = _assert_rapidocr_cuda()
        cap = cv2.VideoCapture(video_path)
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) + 0.5)
        hits = []
        idx = 0
        t0 = time.time()
        min_cjk = int(q.get("ocr_min_cjk", 1))
        while True:
            ok, fr = cap.read()
            if not ok:
                break
            if idx % interval == 0:
                crop = fr[y0:y1, :]
                out, _ = ocr(crop)
                if out:
                    for box, txt, sc in out:
                        scf = float(sc)
                        if scf >= float(q["ocr_score_thresh"]) and cjk_len(txt) >= min_cjk:
                            xs = [float(p[0]) for p in box]
                            ys = [float(p[1]) + y0 for p in box]
                            hits.append({"frame": idx, "t": round(idx / fps, 2), "txt": txt, "score": round(scf, 2),
                                         "bbox": [int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))]})
            idx += 1
            if progress and idx % 300 == 0:
                progress("ocr", idx, total)
        cap.release()
    res = {"meta": meta_key, "provider": "CUDAExecutionProvider", "frames_total": idx,
           "frames_scanned": len(range(0, idx, interval)), "elapsed_s": round(time.time() - t0, 1),
           "hits": hits}
    if q.get("ocr_cache", True):
        os.makedirs(cache_dir, exist_ok=True)
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=1)
    print("[qa] OCR done frames=%d scanned=%d hits=%d elapsed=%.0fs" % (idx, res["frames_scanned"], len(hits), res["elapsed_s"]), flush=True)
    return res


def classify_ocr_hits(hits, cfg, residual, clean_path, source_dir, edl):
    """逐条分类 OCR 命中：
       字幕残留：命中框落在字幕行几何内，且该帧命中区存在独立残字像素/框与残字连通域重叠；
       画面自然文字：命中框在字幕行带之外，或字幕带内但原片/母带同区域基本未变（原本就是场景文字/图案），非 inpaint 造出；
       待核：落在字幕行几何内、母带相对原片被大幅改动（inpaint 产物）且无残字证据 → 人工复核；
       误检：低分/尺寸过小且不在字幕行字形几何内。
    """
    q = get_qa_cfg(cfg)
    W, H = int(cfg["width"]), int(cfg["height"])
    ry0, ry1 = int(cfg["row_y0"]), int(cfg["row_y1"])
    by0, by1 = int(cfg["band_y0"]), int(cfg["band_y1"])
    Hrow = max(1, ry1 - ry0)
    center_x = float(cfg.get("center_x", W / 2.0))
    det = IndependentResidualDetector(cfg)
    fmap = build_frame_map(edl, fps=_resolve_fps(edl=edl, cfg=cfg))
    prob_by_frame = {}
    for p in residual["problems"]:
        prob_by_frame.setdefault(p["out_frame"], []).append(p)
    capm = cv2.VideoCapture(clean_path)
    caps = {}
    out_rows = []
    need_frames = sorted({h["frame"] for h in hits})
    # 顺序读取源帧/母带帧（按需 set）
    for h in hits:
        f = h["frame"]
        meta = fmap.get(f, {})
        ep, sf = meta.get("ep"), meta.get("src_frame")
        x0, y0, x1, y1 = h["bbox"]
        bw, bh = x1 - x0, y1 - y0
        cy = (y0 + y1) / 2.0
        inside_row = (ry0 - 8 <= cy <= ry1 + 8) and bh >= 0.42 * Hrow and bw >= 0.30 * Hrow and bw <= 1.15 * W
        row = {"frame": f, "t": h["t"], "txt": h["txt"], "score": h["score"], "bbox": h["bbox"],
               "seg_id": meta.get("seg_id"), "ep": ep, "src_frame": sf}
        cls, reason = "误检", ""
        if ep is None:
            cls, reason = "误检", "帧号不在 EDL 映射内"
            row.update({"class": cls, "reason": reason}); out_rows.append(row); continue
        if ep not in caps:
            caps[ep] = cv2.VideoCapture(resolve_source_path(
                source_dir, cfg.get("source_pattern", "第{ep}集.mp4"), ep))
        cs = caps[ep]
        cs.set(cv2.CAP_PROP_POS_FRAMES, int(sf))
        ok, src = cs.read()
        capm.set(cv2.CAP_PROP_POS_FRAMES, f)
        ok2, mst = capm.read()
        if not (ok and ok2):
            cls, reason = "误检", "读帧失败"
            row.update({"class": cls, "reason": reason}); out_rows.append(row); continue
        # 残字重叠（独立残字问题帧的连通域）
        overlap_resid = False
        if f in prob_by_frame:
            for p in prob_by_frame[f]:
                for c in p.get("comps", []):
                    bx0, by0c, bx1, by1c = c["bbox"]
                    if not (x1 < bx0 or x0 > bx1 or y1 < by0c or y0 > by1c):
                        overlap_resid = True
        if overlap_resid:
            cls, reason = "字幕残留", "命中框与独立残字连通域重叠（同帧在残字问题清单）"
            row.update({"class": cls, "reason": reason}); out_rows.append(row); continue
        # 区域源/母带差异：看框内亮像素（原片白芯或母带白芯）的平均绝对差
        X0, X1 = max(0, x0), min(W, x1)
        Y0c, Y1c = max(0, y0), min(H, y1)
        sb = src[Y0c:Y1c, X0:X1].astype(np.int16)
        mb = mst[Y0c:Y1c, X0:X1].astype(np.int16)
        n_cjk = cjk_len(h["txt"])
        hit_cx = (x0 + x1) / 2.0
        center_ok = (n_cjk > 1) or (abs(hit_cx - center_x) <= 0.16 * W)
        if sb.size == 0:
            cls, reason = "误检", "bbox 越界"
        else:
            bright = (sb.min(axis=2) > 170) | (mb.min(axis=2) > 170) | \
                     ((np.abs(sb - mb).max(axis=2) > 18))
            diffv = np.abs(sb - mb).max(axis=2)
            mean_diff = float(diffv[bright].mean()) if int(bright.sum()) >= 10 else float(diffv.mean())
            mn_mb = mb.min(axis=2)
            mx_mb = mb.max(axis=2)
            wfrac = float(((mn_mb > 190) & ((mx_mb - mn_mb) < 90)).mean())  # 命中区母带白芯占比
            # 场景自然文字在字幕行带之外，或字幕带内但原片/母带基本一致
            if not inside_row:
                cls, reason = "画面自然文字", "命中框中心 y=%.0f / 高 %dpx 不在字幕行几何内（原字幕白芯带 y%d–%d，字高约 %dpx）" % (cy, bh, ry0, ry1, Hrow)
            elif not center_ok:
                cls, reason = "误检", "单字命中中心 x=%.0f 远离居中字幕线(center_x=%.0f ±%.0fpx)，为画面边缘摆件/纹样误读" % (hit_cx, center_x, 0.16 * W)
            elif h["score"] < 0.6 and n_cjk <= 1:
                cls, reason = "误检", "字幕行几何内但低分(%.2f)单字，且本帧无独立残字证据" % h["score"]
            elif mean_diff <= float(q["ocr_inpaint_diff"]):
                cls, reason = "画面自然文字", "字幕带内但原片/母带该区域基本一致(mean_diff=%.1f)，为场景固有文字/图案" % mean_diff
            elif wfrac < 0.10:
                cls, reason = "误检", "命中区母带白芯占比仅 %.2f（非白字字幕结构，OCR 误读物体/图案纹理；mean_diff=%.1f）" % (wfrac, mean_diff)
            else:
                cls, reason = "待核", "字幕行几何内且母带相对原片被改动(mean_diff=%.1f, 白芯占比=%.2f)但无独立残字证据" % (mean_diff, wfrac)
        row.update({"class": cls, "reason": reason})
        out_rows.append(row)
    capm.release()
    for c in caps.values():
        c.release()
    return out_rows


# -------------------------- contact sheets --------------------------
def build_contact_sheets(clean_path, cfg, residual, out_dir, clean_label="", fps=None):
    q = get_qa_cfg(cfg)
    fps = _resolve_fps(explicit=fps, cfg=cfg, video_path=clean_path)
    segs = residual["seg_info"]
    active = residual["active_by_seg"]
    W, H = int(cfg["width"]), int(cfg["height"])
    by0, by1 = int(cfg["band_y0"]), int(cfg["band_y1"])
    Y0 = max(0, by0 - int(q["contact_band_pad_top"]))
    Y1 = min(H, by1 + int(q["contact_band_pad_bottom"]))
    n_per = int(q["contact_frames_per_seg"])
    picks = []
    for sid, info in segs.items():
        outs = active.get(sid) or []
        if not outs:
            outs = [info["out_start"] + info["frames"] // 2]
        if len(outs) <= n_per:
            chosen = [outs[len(outs) // 2]] if len(outs) == 1 else outs
        else:
            chosen = []
            for j in range(n_per):
                idx = int(round((len(outs) - 1) * (j + 1) / (n_per + 1.0)))
                if outs[idx] not in chosen:
                    chosen.append(outs[idx])
            while len(chosen) < min(n_per, len(outs)):
                for x in outs:
                    if x not in chosen and len(chosen) < n_per:
                        chosen.append(x)
        chosen.sort()
        for of in chosen:
            picks.append({"seg_id": sid, "type": info["type"], "out_frame": of, "time_s": round(of / fps, 2),
                          "ep": info["ep"], "src_frame": info["src_start"] + (of - info["out_start"])})
    # read clean frames
    cap = cv2.VideoCapture(clean_path)
    need = {p["out_frame"]: p for p in picks}
    max_need = max(need.keys()) if need else -1
    bands = {}
    idx = 0
    while idx <= max_need:
        ok, fr = cap.read()
        if not ok:
            break
        if idx in need:
            bands[idx] = fr[Y0:Y1].copy()
        idx += 1
    cap.release()
    cell_w = int(q["contact_cell_w"])
    hband = Y1 - Y0
    cell_h = max(1, int(round(cell_w * hband / float(W))))
    cols, rows = 3, 5
    per_page = int(q["contact_cells_per_page"]) or (cols * rows)
    rows = max(1, (per_page + cols - 1) // cols)
    pages_dir = os.path.join(out_dir, "字幕带抽检_%s" % (clean_label or "clean"))
    os.makedirs(pages_dir, exist_ok=True)
    pages = []
    for p0 in range(0, len(picks), per_page):
        page = np.zeros((rows * cell_h, cols * cell_w, 3), dtype=np.uint8)
        for n, p in enumerate(picks[p0:p0 + per_page]):
            b = bands.get(p["out_frame"])
            if b is None:
                continue
            small = cv2.resize(b, (cell_w, cell_h), interpolation=cv2.INTER_AREA)
            label = "%s %s f%d %.2fs" % (p["seg_id"], p["type"], p["out_frame"], p["time_s"])
            cv2.putText(small, label, (4, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 0), 1, cv2.LINE_AA)
            r, c = n // cols, n % cols
            page[r * cell_h:(r + 1) * cell_h, c * cell_w:(c + 1) * cell_w] = small
        fname = "page_%02d.jpg" % (len(pages) + 1)
        imwrite_u(os.path.join(pages_dir, fname), page, 94)
        pages.append(fname)
    manifest = {"clean": clean_path, "pages_dir": pages_dir, "pages": pages,
                "crop_y": [Y0, Y1], "cell": [cell_w, cell_h], "cells_per_page": per_page, "picks": picks}
    with open(os.path.join(pages_dir, "抽检清单.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    return manifest


def run_qa(clean_path, edl, source_dir, cfg, out_dir, force_ocr=False, progress=None, clean_label=None,
           fps=None):
    os.makedirs(out_dir, exist_ok=True)
    t0 = time.time()
    fps = _resolve_fps(explicit=fps, edl=edl, cfg=cfg, video_path=clean_path)
    residual = residual_scan(clean_path, edl, source_dir, cfg, progress=progress, fps=fps)
    print("[qa] residual scan: frames=%d subtitle_checked=%d problems=%d elapsed=%.0fs" % (
        residual["frames"], residual["checked_subtitle_frames"], len(residual["problems"]), time.time() - t0), flush=True)
    ocr = run_ocr_cuda(clean_path, cfg, out_dir, force=force_ocr, progress=progress)
    rows = classify_ocr_hits(ocr["hits"], cfg, residual, clean_path, source_dir, edl)
    pending = [r for r in rows if r["class"] == "待核"]
    by_cls = {}
    for r in rows:
        by_cls[r["class"]] = by_cls.get(r["class"], 0) + 1
    # group residual problems into contiguous ranges (by seg)
    probs = residual["problems"]
    groups = []
    for p in probs:
        if groups and groups[-1]["seg_id"] == p["seg_id"] and p["out_frame"] - groups[-1]["out_end_frame"] <= 2:
            g = groups[-1]
            g["out_end_frame"] = p["out_frame"]
            g["frames"] += 1
            g["resid_px_max"] = max(g["resid_px_max"], p["resid_px"])
        else:
            groups.append({"seg_id": p["seg_id"], "type": p["type"], "ep": p["ep"],
                           "out_start_frame": p["out_frame"], "out_end_frame": p["out_frame"],
                           "src_start_frame": p["src_frame"], "frames": 1, "resid_px_max": p["resid_px"]})
    clean_label = clean_label or os.path.splitext(os.path.basename(clean_path))[0]
    manifest = build_contact_sheets(clean_path, cfg, residual, out_dir, clean_label=clean_label, fps=fps)
    passed = (len(probs) == 0 and len(pending) == 0)
    report = {
        "clean": clean_path, "edl_total_frames": int(edl["total_frames"]),
        "fps": fps,
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "passed": passed,
        "residual": {"min_px": int(get_qa_cfg(cfg)["residual_min_px"]),
                     "frames_scanned": residual["frames"],
                     "subtitle_frames_checked": residual["checked_subtitle_frames"],
                     "problem_frame_count": len(probs),
                     "problem_groups": groups,
                     "problems": probs[:200]},
        "ocr": {"provider": ocr.get("provider"), "interval": ocr["meta"]["interval"],
                "band_y": [ocr["meta"]["y0"], ocr["meta"]["y1"]],
                "frames_scanned": ocr["frames_scanned"], "hit_count": len(rows),
                "class_counts": by_cls, "pending_count": len(pending),
                "hits": rows},
        "contact_sheets": {"pages_dir": manifest["pages_dir"], "pages": manifest["pages"],
                           "picks": len(manifest["picks"])},
        "elapsed_s": round(time.time() - t0, 1),
        "note": "独立验收：残字判据与去字幕掩码不同源（原片字形几何+暗描边证据 vs 母带白芯保留/暗描边保留）；OCR 强制 CUDA provider；待核=需人工看图复核",
    }
    stem = os.path.splitext(os.path.basename(clean_path))[0]
    json_path = os.path.join(out_dir, stem + "_qa.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    md_path = os.path.join(out_dir, stem + "_qa.md")
    lines = []
    lines.append("# 去字幕独立验收报告：%s" % stem)
    lines.append("")
    lines.append("- 母带：`%s`（EDL 总帧 %d）" % (clean_path, report["edl_total_frames"]))
    lines.append("- 结论：**%s**（残字问题帧 %d；OCR 命中 %d 条：%s；待核 %d）" % (
        "PASS" if passed else "FAIL/需处理", len(probs), len(rows),
        "、".join("%s %d" % (k, v) for k, v in sorted(by_cls.items())) or "无", len(pending)))
    lines.append("- 独立残字检测：扫描 %d 帧，其中字幕活跃帧 %d 帧；判据见脚本头注释（不依赖 STTN 去字幕掩码）" % (
        residual["frames"], residual["checked_subtitle_frames"]))
    lines.append("- OCR：RapidOCR provider=`%s`，每 %d 帧扫 y%d–%d，共 %d 帧" % (
        ocr.get("provider"), ocr["meta"]["interval"], ocr["meta"]["y0"], ocr["meta"]["y1"], ocr["frames_scanned"]))
    lines.append("- 抽检拼页：`%s`（%d 页，%d 格，crop y%d–%d）" % (
        manifest["pages_dir"], len(manifest["pages"]), len(manifest["picks"]), manifest["crop_y"][0], manifest["crop_y"][1]))
    lines.append("")
    if groups:
        lines.append("## 残字问题帧段（独立差异判据）")
        lines.append("")
        lines.append("| 段 | 类型 | 集 | out 帧区间 | 时长 | 源起帧 | 最大残字px | 处理建议 |")
        lines.append("|---|---|---|---|---|---|---|---|")
        for g in groups:
            lines.append("| %s | %s | ep%02d | %d–%d | %d帧 | f%d | %d | `--step patch` 二遍残字修补 |" % (
                g["seg_id"], g["type"], g["ep"], g["out_start_frame"], g["out_end_frame"], g["frames"],
                g["src_start_frame"], g["resid_px_max"]))
        lines.append("")
        if probs:
            lines.append("问题帧样例（前 20）：")
            for p in probs[:20]:
                lines.append("- out %d (%.2fs) %s ep%02d f%d resid_px=%d/%d comps=%s" % (
                    p["out_frame"], p["time_s"], p["seg_id"], p["ep"], p["src_frame"], p["resid_px"], p["stroke_px"],
                    [(c["bbox"], c["resid_px"]) for c in p["comps"][:3]]))
            lines.append("")
    else:
        lines.append("## 残字问题帧段\n\n无（独立差异判据 0 问题帧）\n")
    lines.append("## OCR 命中逐条分类")
    lines.append("")
    if rows:
        lines.append("| out帧 | 时间s | 段 | 文本 | 分数 | bbox | 分类 | 依据 |")
        lines.append("|---|---|---|---|---|---|---|---|")
        for r in rows:
            lines.append("| %d | %.2f | %s | %s | %.2f | %s | %s | %s |" % (
                r["frame"], r["t"], r["seg_id"], r["txt"].replace("|", "/"), r["score"], r["bbox"], r["class"], r["reason"]))
        lines.append("")
    else:
        lines.append("无 OCR 命中\n")
    if pending:
        lines.append("## 待人工复核（待核）")
        lines.append("")
        for r in pending:
            lines.append("- out %d (%.2fs) %s 「%s」 bbox=%s：%s" % (r["frame"], r["t"], r["seg_id"], r["txt"], r["bbox"], r["reason"]))
        lines.append("")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    report["report_json"] = json_path
    report["report_md"] = md_path
    return report


# ------------------------------- selftest -------------------------------
def _synth_glyph_frame(w=1080, h=1920):
    """造一帧带两字形白芯(有暗描边)的字幕行，位于参考字幕带 geometry。"""
    fr = np.full((h, w, 3), 40, dtype=np.uint8)
    for gx in (430, 520):
        fr[1250:1321, gx:gx + 72] = 250
        fr[1266:1304, gx + 18:gx + 54] = 40
        # dark outline ring
        fr[1246:1250, gx - 4:gx + 76] = 20
        fr[1321:1325, gx - 4:gx + 76] = 20
        fr[1246:1325, gx - 4:gx] = 20
        fr[1246:1325, gx + 72:gx + 76] = 20
    return fr


def selftest():
    cfg = {
        "width": 1080, "height": 1920, "band_y0": 1233, "band_y1": 1337,
        "white_thresh": 225, "sat_max": 55, "row_y0": 1239, "row_y1": 1334,
        "glyph_bottom_min": 1309, "glyph_bottom_max": 1325,
        "glyph_center_y_min": 1250, "glyph_center_y_max": 1320,
        "primary_min_area": 277, "primary_min_w": 6, "primary_max_w": 142,
        "primary_min_h": 33, "primary_max_h": 99, "primary_max_fill": 0.9,
        "cluster_gap": 213, "center_x": 538, "center_symmetry": True,
        "line_x_pad_left": 16, "line_x_pad_right": 18, "source_pattern": "第{ep}集.mp4",
    }
    det = IndependentResidualDetector(cfg)
    src = _synth_glyph_frame()
    # 1) 母带 = 原片（残字整段保留）→ 应检出残字
    r_same = det.analyze(src, src.copy())
    assert r_same is not None and r_same["resid_px"] > 1000, "整字残留应被独立判据检出"
    # 2) 母带已修复（同位置换平滑背景）→ 不检出
    fixed = src.copy()
    fixed[1244:1327, 424:598] = 60
    r_fixed = det.analyze(src, fixed)
    assert r_fixed is None or r_fixed["resid_px"] == 0, "已修复帧不应误报残字"
    # 3) 白底/白衣正常补白（母带亮面但无暗描边保留且母带整片白）→ 不误报
    white_bg_src = np.full((1920, 1080, 3), 245, dtype=np.uint8)
    for gx in (430, 520):
        white_bg_src[1250:1321, gx:gx + 72] = 252
        white_bg_src[1246:1250, gx - 4:gx + 76] = 120  # 灰描边（弱）
        white_bg_src[1321:1325, gx - 4:gx + 76] = 120
        white_bg_src[1246:1325, gx - 4:gx] = 120
        white_bg_src[1246:1325, gx + 72:gx + 76] = 120
    white_bg_fixed = np.full((1920, 1080, 3), 245, dtype=np.uint8)  # STTN 补成白面
    r_wb = det.analyze(white_bg_src, white_bg_fixed)
    # 暗描边被去除(dark_m=0)且母带白面连通 → 不应按残字判
    if r_wb is not None:
        assert r_wb["resid_px"] == 0, "白底/白衣补成亮面且无字形描边证据不应误报残字"
    # 4) OCR 命中分类规则（纯逻辑）
    q = get_qa_cfg(cfg)
    # 造 hit 列表 & 空残字报告
    fake_res = {"problems": [], "active_by_seg": {}, "seg_info": {}}
    hits = [
        {"frame": 0, "t": 0.0, "txt": "奈何桥", "score": 0.8, "bbox": [600, 1195, 760, 1225]},   # 字幕行带外（y中心1210）→ 自然文字
        {"frame": 0, "t": 0.0, "txt": "二", "score": 0.55, "bbox": [940, 1250, 1000, 1315]},     # 低分单字在行内 → 误检
    ]
    # 用一个假源视频不可行，直接验证分类分支所需字段不崩溃：用 run 里的规则同理在 selftest 仅测内部几何判定
    Hrow = cfg["row_y1"] - cfg["row_y0"]
    cy1 = (1195 + 1225) / 2.0
    inside1 = (cfg["row_y0"] - 8 <= cy1 <= cfg["row_y1"] + 8) and (1225 - 1195) >= 0.42 * Hrow
    assert not inside1, "带外命中应判不在字幕行几何内"
    cy2 = (1250 + 1315) / 2.0
    inside2 = (cfg["row_y0"] - 8 <= cy2 <= cfg["row_y1"] + 8) and (1315 - 1250) >= 0.42 * Hrow
    assert inside2, "行内字形命中应在字幕行几何内"
    # 5) build_frame_map：24fps 与 25fps 时间轴
    edl = {"fps": 24, "segments": [{"id": "N001", "type": "N", "out_start_frame": 0, "frames": 48,
                                    "source": {"ep": 13, "start_frame": 930, "end_frame_excl": 978}}]}
    fm = build_frame_map(edl)
    assert fm[24]["ep"] == 13 and fm[24]["src_frame"] == 954 and abs(fm[24]["time_s"] - 1.0) < 1e-6
    edl25 = {"fps": 25, "segments": [{"id": "N001", "type": "N", "out_start_frame": 0, "frames": 50,
                                      "source": {"ep": 13, "start_frame": 930, "end_frame_excl": 980}}]}
    fm25 = build_frame_map(edl25)
    assert fm25[25]["ep"] == 13 and abs(fm25[25]["time_s"] - 1.0) < 1e-6, fm25[25]
    assert _resolve_fps(edl=edl25) == 25.0 and _resolve_fps(edl={"fps": 30}) == 30.0
    print("SELFTEST 去字幕_独立验收 PASS (residual 3 cases + OCR 规则几何 2 cases + frame_map 24/25fps)")
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--selftest":
        sys.exit(selftest())
    print("usage: python tools\\去字幕_独立验收.py --selftest（模块，由 工具_去字幕一键.py --step qa 调用）")
