# -*- coding: utf-8 -*-
"""
原片烧录字幕带标定（通用小工具）
====================================================================
作用：自动抽样统计某部剧原片里的白色烧录字幕行，输出“字幕白芯带 + 字形几何”建议参数，
      并可直接生成该剧的 去字幕_STTN_通用.py 配置 JSON（基于 tools\\去字幕_STTN_通用_配置模板.json 合并）。

用法：
  python tools\\字幕带标定.py --source "工作区\\某剧\\原片" --pattern "第{ep}集.mp4" --out-dir "工作区\\某剧\\分析"
  python tools\\字幕带标定.py --source "工作区\\某剧\\原片\\第1集.mp4" --step 2.0
  python tools\\字幕带标定.py --source ... --out-config "工作区\\某剧\\分析\\去字幕配置.json"

宽/高/帧率默认从第一个源视频自动探测（--width/--height/--fps 仅用于显式覆盖）；
输出配置带 _calibrated=true、width/height/fps/source_pattern 与标定时间，供通用去字幕工具校验。

流程（AGENTS 硬规则32）：
  1) 跑本工具得到字幕带测量 + 建议配置；看输出目录里的 *_band_preview.jpg 确认框选的是字幕行；
  2) 人工改好配置（至少核对 band_y0/y1、primary_*、glyph_*、window_y0/h）；
  3) 用新配置跑 去字幕_STTN_通用.py --sample 小样，逐张看对比图；小样过关才跑全片。
"""
import argparse
import glob
import json
import os
import re
import sys
import time

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if os.path.join(ROOT, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "tools"))
from 剧配置 import pattern_glob  # noqa: E402

DEFAULT_TEMPLATE = os.path.join(ROOT, "tools", "去字幕_STTN_通用_配置模板.json")


def imwrite_u(path, img):
    """cv2.imwrite 在 Windows 下写中文路径会乱码/失败，统一用 imencode + Python 写文件。"""
    ok, buf = cv2.imencode(os.path.splitext(path)[1] or ".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
    if not ok:
        raise SystemExit("imencode fail: " + path)
    with open(path, "wb") as f:
        f.write(buf.tobytes())


def _infer_pattern(files, default):
    if not files:
        return default
    base = os.path.basename(files[0])
    m = re.match(r"^第(0*\d+)集(\.[A-Za-z0-9]+)$", base)
    if m:
        raw = m.group(1)
        pad = len(raw) if raw.startswith("0") else 0
        return ("第{ep:0%dd}集%s" % (pad, m.group(2))) if pad else ("第{ep}集%s" % m.group(2))
    m2 = re.match(r"^ep(0*\d+)(\.[A-Za-z0-9]+)$", base, re.I)
    if m2:
        raw = m2.group(1)
        pad = len(raw) if raw.startswith("0") else 0
        return ("ep{ep:0%dd}%s" % (pad, m2.group(2))) if pad else ("ep{ep}%s" % m2.group(2))
    return default


def list_sources(source, pattern, eps):
    """返回 (files, used_pattern)。始终从实际文件名反推补零宽度（如 第001集→第{ep:03d}集）。"""
    if os.path.isfile(source):
        return [source], pattern
    files = sorted(glob.glob(os.path.join(source, pattern_glob(pattern))))
    used = _infer_pattern(files, pattern)
    if not files:
        vid = (".mp4", ".mov", ".mkv")
        allv = sorted(os.path.join(source, n) for n in os.listdir(source)
                      if os.path.splitext(n)[1].lower() in vid)
        zh = [f for f in allv if re.match(r"^第0*\d+集\.", os.path.basename(f))]
        ep = [f for f in allv if re.match(r"^ep0*\d+\.", os.path.basename(f), re.I)]
        files = zh or ep or allv
        used = _infer_pattern(files, pattern)
    if eps:
        out = []
        for f in files:
            b = os.path.basename(f)
            ok = False
            for e in eps:
                if ("第%d集" % e) in b or ("第%02d集" % e) in b or \
                        re.search(r"ep0*%d\." % e, b, re.I):
                    ok = True
                    break
            if ok:
                out.append(f)
        files = out
    return files, used


def measure_frame(frame, W, H, args):
    if frame.shape[1] != W or frame.shape[0] != H:
        frame = cv2.resize(frame, (W, H))
    bgr = frame.astype(np.int16)
    mn = bgr.min(axis=2)
    mx = bgr.max(axis=2)
    white = ((mn > args.white_thresh) & ((mx - mn) < args.sat_max))
    ystart = int(H * args.region_frac)
    sub = white[ystart:, :]
    rows = sub.sum(axis=1)
    row_min = max(10, int(W * 0.023))
    ys = np.where(rows >= row_min)[0]
    if len(ys) == 0:
        return []
    # 聚类连续行（允许 6 行内间隙，合并字内横画间断）
    bands = []
    s = p = ys[0]
    for y in ys[1:]:
        if y - p <= 6:
            p = y
        else:
            bands.append((s, p))
            s = p = y
    bands.append((s, p))
    min_h, max_h = int(H * 0.010), int(H * 0.075)
    out = []
    for (y0, y1) in bands:
        h = y1 - y0 + 1
        if h < min_h or h > max_h:
            continue
        cols = np.where(sub[y0:y1 + 1].sum(axis=0) > 0)[0]
        if len(cols) == 0:
            continue
        x0, x1 = int(cols.min()), int(cols.max())
        if (x1 - x0 + 1) < W * 0.06:
            continue
        out.append({"y0": int(y0 + ystart), "y1": int(y1 + ystart), "height_px": int(h),
                    "x0": x0, "x1": x1, "width_px": int(x1 - x0 + 1),
                    "center_y": float((y0 + y1) / 2.0 + ystart),
                    "center_x": float((x0 + x1) / 2.0),
                    "white_pixels": int(sub[y0:y1 + 1].sum())})
    return out


def main():
    ap = argparse.ArgumentParser(description="原片烧录字幕带标定（输出建议配置，供 去字幕_STTN_通用.py 使用）")
    ap.add_argument("--source", required=True, help="原片目录或单个视频文件")
    ap.add_argument("--pattern", default="第{ep}集.mp4", help="目录模式下的文件名模板，默认 第{ep}集.mp4")
    ap.add_argument("--ep", default="", help="只测指定集，如 1,2,3（默认目录下全部匹配文件，最多 max-files 个）")
    ap.add_argument("--max-files", type=int, default=3, help="目录模式下最多取几个视频文件")
    ap.add_argument("--step", type=float, default=2.0, help="抽帧间隔秒，默认 2.0")
    ap.add_argument("--width", type=int, default=None, help="画面宽（默认探测第一个源视频）")
    ap.add_argument("--height", type=int, default=None, help="画面高（默认探测第一个源视频）")
    ap.add_argument("--fps", type=float, default=None, help="帧率（默认探测第一个源视频）")
    ap.add_argument("--white-thresh", type=int, default=225, help="白芯阈值 min(r,g,b)，默认 225")
    ap.add_argument("--sat-max", type=int, default=55, help="白芯饱和度上限 max-min，默认 55")
    ap.add_argument("--region-frac", type=float, default=0.55, help="只在下半画面(从该比例往下)找字幕带，默认 0.55")
    ap.add_argument("--out-dir", default=None, help="输出目录（默认 <source 同目录或单文件所在目录>）")
    ap.add_argument("--out-config", default=None, help="可选：把建议参数合并到配置模板并写到该 JSON 路径")
    ap.add_argument("--template", default=DEFAULT_TEMPLATE, help="配置模板 JSON")
    args = ap.parse_args()

    eps = [int(x) for x in args.ep.split(",") if x.strip().isdigit()] if args.ep else []
    srcs, pattern_used = list_sources(args.source, args.pattern, eps)
    srcs = srcs[:args.max_files]
    if not srcs:
        raise SystemExit("找不到源视频: %s (pattern=%s)" % (args.source, args.pattern))
    out_dir = args.out_dir or (os.path.dirname(os.path.abspath(srcs[0])) if len(srcs) == 1 else os.path.abspath(args.source))
    os.makedirs(out_dir, exist_ok=True)

    # 宽/高/帧率：未显式给定时探测第一个源视频，不默认 1080x1920/25fps
    cap0 = cv2.VideoCapture(srcs[0])
    if not cap0.isOpened():
        raise SystemExit("打不开源视频: " + srcs[0])
    detected_w = int(cap0.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    detected_h = int(cap0.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    detected_fps = float(cap0.get(cv2.CAP_PROP_FPS) or 0.0)
    cap0.release()
    if args.width is None:
        if detected_w <= 0:
            raise SystemExit("无法探测源视频宽度，请用 --width 显式指定: " + srcs[0])
        args.width = detected_w
    if args.height is None:
        if detected_h <= 0:
            raise SystemExit("无法探测源视频高度，请用 --height 显式指定: " + srcs[0])
        args.height = detected_h
    if args.fps is None:
        args.fps = detected_fps if detected_fps > 0 else None
    if not args.fps or args.fps <= 0:
        raise SystemExit("无法探测源视频帧率，请用 --fps 显式指定: " + srcs[0])

    samples = []
    preview_done = False
    for src in srcs:
        cap = cv2.VideoCapture(src)
        if not cap.isOpened():
            print("WARN 打不开: " + src, flush=True)
            continue
        fps = float(cap.get(cv2.CAP_PROP_FPS) or args.fps)
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) + 0.5)
        step_frames = max(1, int(round(fps * args.step)))
        idx = int(round(fps * 0.5))
        while idx < total:
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ok, fr = cap.read()
            if not ok:
                break
            bands = measure_frame(fr, args.width, args.height, args)
            if bands:
                # 同一帧取最靠下的高白芯行（字幕通常在最底部；若为双字幕也会记录 n_bands）
                b = max(bands, key=lambda x: (x["white_pixels"], x["y0"]))
                b = dict(b)
                b["source"] = os.path.basename(src)
                b["frame"] = int(idx)
                b["t"] = round(idx / fps, 2)
                b["n_bands_in_frame"] = len(bands)
                samples.append(b)
                if not preview_done:
                    vis = fr.copy()
                    cv2.rectangle(vis, (b["x0"], b["y0"]), (b["x1"], b["y1"]), (0, 255, 0), 4)
                    cv2.putText(vis, "subtitle band preview", (30, max(60, b["y0"] - 30)),
                                cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 255, 0), 3)
                    imwrite_u(os.path.join(out_dir, "字幕带标定_preview.jpg"), vis)
                    preview_done = True
            idx += step_frames
        cap.release()

    if not samples:
        raise SystemExit("没有检到白色字幕行；可调 --white-thresh/--region-frac 或换样本后再试")

    def pct(vals, q):
        vs = sorted(vals)
        return vs[min(len(vs) - 1, max(0, int(round((len(vs) - 1) * q))))]

    hs = [s["height_px"] for s in samples]
    y0s = [s["y0"] for s in samples]
    y1s = [s["y1"] for s in samples]
    cys = [s["center_y"] for s in samples]
    cxs = [s["center_x"] for s in samples]
    h_med = int(round(float(np.median(hs))))
    y0_med = int(round(float(np.median(y0s))))
    y1_med = int(round(float(np.median(y1s))))
    cy_med = float(np.median(cys))
    cx_med = float(np.median(cxs))
    W, H = args.width, args.height
    band_pad = max(8, int(round(h_med * 0.24)))
    band_y0 = max(0, y0_med - band_pad)
    band_y1 = min(H, y1_med + band_pad)
    row_y0 = max(band_y0, y0_med - max(4, int(round(h_med * 0.16))))
    row_y1 = min(band_y1, y1_med + max(6, int(round(h_med * 0.20))))
    top_pad = int(round(h_med * 1.25))
    bot_pad = int(round(h_med * 1.65))
    win_y0 = max(0, band_y0 - top_pad)
    win_h = int(round((band_y1 + bot_pad) - win_y0))
    win_h = max(64, min(H - win_y0, (win_h // 8) * 8))
    suggested = {
        "width": W, "height": H,
        "fps": round(float(args.fps), 4),
        "source_pattern": pattern_used,
        "band_y0": int(band_y0), "band_y1": int(band_y1),
        "white_thresh": args.white_thresh, "sat_max": args.sat_max,
        "primary_min_area": max(60, int(round(0.055 * h_med * h_med))),
        "primary_min_w": max(4, int(round(h_med * 0.09))),
        "primary_max_w": int(round(h_med * 2.0)),
        "primary_min_h": int(round(h_med * 0.47)),
        "primary_max_h": int(round(h_med * 1.40)),
        "primary_max_fill": 0.90,
        "glyph_bottom_min": max(0, y1_med - max(4, int(round(h_med * 0.16)))),
        "glyph_bottom_max": min(H, y1_med + max(2, int(round(h_med * 0.07)))),
        "glyph_center_y_min": max(0, y0_med),
        "glyph_center_y_max": min(H, y1_med),
        "glyph_top_split_y": max(0, y0_med - max(2, int(round(h_med * 0.04)))),
        "glyph_top_min_h": int(round(h_med * 0.88)),
        "cluster_gap": int(round(h_med * 3.0)),
        "min_primary": 2,
        "center_x": int(round(cx_med)),
        "center_symmetry": True,
        "line_x_pad_left": int(round(16 * H / 1920.0)),
        "line_x_pad_right": int(round(18 * H / 1920.0)),
        "row_y0": int(row_y0), "row_y1": int(row_y1),
        "low_white_thresh": max(120, args.white_thresh - 20), "low_sat_max": min(120, args.sat_max + 15),
        "dark_thresh": 95,
        "near_dark_kernel": int(round(h_med * 0.28)) | 1,
        "dilate_kernel": max(3, int(round(15 * H / 1920.0)) | 1),
        "dilate_iters": 2,
        "window_y0": int(win_y0), "window_h": int(win_h),
    }
    res = {
        "sources": [os.path.basename(s) for s in srcs],
        "sample_count": len(samples),
        "width": W, "height": H, "fps": round(float(args.fps), 4),
        "source_pattern": pattern_used,
        "white_thresh": args.white_thresh, "sat_max": args.sat_max, "step_s": args.step,
        "height_px": {"median": h_med, "p10": pct(hs, 0.1), "p90": pct(hs, 0.9), "min": min(hs), "max": max(hs)},
        "band_y0_median": y0_med, "band_y1_median": y1_med,
        "band_center_y_median": round(cy_med, 1), "band_center_x_median": round(cx_med, 1),
        "suggested_config": suggested,
        "note": "suggested_config 是按白芯实测推导的建议值，必须看 字幕带标定_preview.jpg 核对框选是否就是字幕行，再按本剧硬样本(白底白字/白衬衫/评论气泡)调参并跑 --sample 小样；小样通过才可跑全片。",
        "samples": samples[:200],
    }
    out_json = os.path.join(out_dir, "字幕带标定.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print("samples=%d h_med=%dpx band_y=%d..%d center_y=%.1f -> %s" % (
        len(samples), h_med, band_y0, band_y1, cy_med, out_json))
    if args.out_config:
        cfg = {}
        if os.path.exists(args.template):
            cfg = json.load(open(args.template, encoding="utf-8"))
        cfg.update(suggested)
        cfg["_calibrated"] = True
        cfg["_calibrated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        os.makedirs(os.path.dirname(os.path.abspath(args.out_config)), exist_ok=True)
        with open(args.out_config, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        print("配置已写出（仍需核对/小样验收）: " + args.out_config)
    return 0


if __name__ == "__main__":
    sys.exit(main())
