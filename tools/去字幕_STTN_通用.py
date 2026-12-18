# -*- coding: utf-8 -*-
"""
STTN-det 去原片烧录字幕 通用版（配置驱动｜CUDA 强制｜NVENC 强制｜支持小样验收）
================================================================================
用法示例：
  1) 小样验收（硬规则32：必须先用小样确认，再跑全片）：
     python tools\\去字幕_STTN_通用.py --config tools\\去字幕_STTN_通用_配置模板.json ^
       --source-dir "工作区\\某剧\\原片" --sample 1:1391,1:1455,2:541,2:1062 ^
       --sample-out-dir "工作区\\某剧\\中间产物\\去字幕小样"

  2) 全片（按 EDL 只处理入选画面，只对检出字幕字形的帧跑 STTN，其余帧原样保留；输出新路径拒绝覆盖）：
     python tools\\去字幕_STTN_通用.py --config tools\\去字幕_STTN_通用_配置模板.json ^
       --edl "工作区\\某剧\\中间产物\\EDL_决策.json" --source-dir "工作区\\某剧\\原片" ^
       --out "工作区\\某剧\\中间产物\\发布版_去字幕_视频_V1.mp4" ^
       --progress "工作区\\某剧\\中间产物\\进度_去字幕.json"

  3) 整条视频模式（不再按 EDL 拼源）：
     python tools\\去字幕_STTN_通用.py --config ... --video "input.mp4" --out "clean.mp4"

换剧注意：分辨率/帧率/字幕带 y 范围/字心/白芯阈值/主字形尺寸等都必须按新剧实测改 config，
先跑小样看图通过后才许全片；母带按 _V1/_V2 版本化，不覆盖唯一可用母带（AGENTS 硬规则32）。
"""
import argparse
import json
import os
import subprocess
import sys
import time

import cv2
import numpy as np
import torch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
from GPU队列 import gpu_slot  # noqa: E402

DEFAULT_CFG = {
    # ---- 画面/帧率 ----
    "width": 1080,
    "height": 1920,
    "fps": 25,
    # ---- STTN 模型/目录（可改成自己机器上的路径）----
    "sttn_code_dir": r"D:\Code\temp\narr_v1\sttn_test",
    "model_weights": r"D:\Code\temp\vsr_src\backend\models\sttn-det\sttn.pth",
    # ---- 输出编码（强制 NVENC，不回退 x264）----
    "nvenc_preset": "p4",
    "nvenc_cq": 19,
    # ---- 固定窗口 & 模型输入 ----
    "window_y0": 1260,
    "window_h": 300,
    "model_w": 432,
    "model_h": 240,
    "stride": 5,
    "ref_len": 10,
    "chunk": 80,
    "model_mask_thresh": 6,          # 低分辨率 mask 阈值(0-255)，>6 即保留并再膨胀，防细笔画丢点
    "model_mask_dilate": 1,          # 低分辨率 3x3 膨胀次数
    "blend_sigma": 1.2,
    # ---- 可选：镜头边界表（若有，EDL 段在镜头边界处再切块，避免 STTN 跨切镜混帧；格式同 索引\镜头表.json）----
    "shot_table": None,
    # ---- 处理粒度 ----
    "max_task_frames": 420,          # 单个内存块最大帧数（EDL 长段/整视频自动切块）
    # ---- 字幕掩码标定参数（本模板为《月薪八千被嫌弃》1080x1920 标定值，新剧必须重标）----
    "band_y0": 1345,
    "band_y1": 1445,
    "white_thresh": 225,             # 判主字形白芯的 min(rgb) 阈值
    "sat_max": 55,                   # 判白芯的 max-min 饱和度阈值
    "primary_min_area": 250,
    "primary_min_w": 6,
    "primary_max_w": 135,
    "primary_min_h": 32,
    "primary_max_h": 95,
    "primary_max_fill": 0.90,
    "glyph_bottom_min": 1418,
    "glyph_bottom_max": 1434,
    "glyph_center_y_min": 1362,
    "glyph_center_y_max": 1430,
    "glyph_top_split_y": 1358,       # 字顶高于此值的须高≥ glyph_top_min_h（收白底/白裙粘连整字）
    "glyph_top_min_h": 60,
    "cluster_gap": 200,              # 主字形按 x 聚类最大间隔
    "min_primary": 2,                # 一行至少几个主字形才判有字幕
    "center_x": 540,                 # 字幕行为居中对称时用；非居中字幕把 center_symmetry=false
    "center_symmetry": True,
    "line_x_pad_left": 16,
    "line_x_pad_right": 18,
    "row_y0": 1350,                  # 行包围盒纵向固定范围（覆盖字幕白芯全高）
    "row_y1": 1443,
    "low_white_thresh": 205,         # 行盒内种子白芯阈值（略放宽收细笔画）
    "low_sat_max": 70,
    "dark_thresh": 95,               # 近黑描边判定
    "near_dark_kernel": 19,          # 描边邻域膨胀核
    "dilate_kernel": 15,             # 宽掩码 15×15（硬规则：模型掩码与合成掩码同宽）
    "dilate_iters": 2,
    "source_pattern": "第{ep}集.mp4",
}

K3 = np.ones((3, 3), np.uint8)


def deep_update(base, override):
    out = dict(base)
    for k, v in (override or {}).items():
        out[k] = v
    return out


def require_cuda():
    if not torch.cuda.is_available():
        raise SystemExit("CUDA 不可用：禁止回退 CPU，退出(exit=2)")
    x = torch.ones(16, 16, device="cuda")
    _ = float((x @ x).sum().item())
    torch.cuda.synchronize()
    print("GPU_OK device=cuda name=%s" % torch.cuda.get_device_name(0), flush=True)


def check_nvenc(cfg, tmp_mp4):
    r = subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
         "color=black:s=%dx%d:r=%d:d=0.2" % (cfg["width"], cfg["height"], cfg["fps"]),
         "-c:v", "h264_nvenc", "-preset", str(cfg["nvenc_preset"]), "-cq", str(cfg["nvenc_cq"]),
         "-pix_fmt", "yuv420p", "-y", tmp_mp4], capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise SystemExit("NVENC 不可用：禁止回退 x264，退出(exit=3): " + r.stderr[:300])


class SubtitleMasker:
    def __init__(self, cfg):
        self.c = cfg
        self.W, self.H = int(cfg["width"]), int(cfg["height"])
        self.band_y0, self.band_y1 = int(cfg["band_y0"]), int(cfg["band_y1"])
        self.k_dil = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(cfg["dilate_kernel"]), int(cfg["dilate_kernel"])))
        self.k_dark = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(cfg["near_dark_kernel"]), int(cfg["near_dark_kernel"])))

    def mask(self, fr):
        c = self.c
        W, H = self.W, self.H
        m = np.zeros((H, W), dtype=np.uint8)
        band = fr[self.band_y0:self.band_y1].astype(np.int16)
        mn = band.min(axis=2)
        mx = band.max(axis=2)
        white_hi = ((mn > int(c["white_thresh"])) & ((mx - mn) < int(c["sat_max"]))).astype(np.uint8)
        n, labels, stats, cent = cv2.connectedComponentsWithStats(white_hi, 8)
        prim = []
        for i in range(1, n):
            x, y, w, h, area = [int(v) for v in stats[i]]
            if area < int(c["primary_min_area"]) or w < int(c["primary_min_w"]) or w > int(c["primary_max_w"]):
                continue
            if h < int(c["primary_min_h"]) or h > int(c["primary_max_h"]):
                continue
            y_abs = y + self.band_y0
            bottom = y_abs + h
            if bottom < int(c["glyph_bottom_min"]) or bottom > int(c["glyph_bottom_max"]):
                continue
            if y_abs < int(c["glyph_top_split_y"]) and h < int(c["glyph_top_min_h"]):
                continue
            if area / float(max(1, w * h)) > float(c["primary_max_fill"]):
                continue
            cy = float(cent[i][1]) + self.band_y0
            if cy < int(c["glyph_center_y_min"]) or cy > int(c["glyph_center_y_max"]):
                continue
            prim.append(i)
        if not prim:
            return m
        prim.sort(key=lambda i: float(cent[i][0]))
        clusters = [[prim[0]]]
        for i in prim[1:]:
            if float(cent[i][0]) - float(cent[clusters[-1][-1]][0]) > float(c["cluster_gap"]):
                clusters.append([i])
            else:
                clusters[-1].append(i)
        best = max(clusters, key=lambda cl: (len(cl), sum(int(stats[i][4]) for i in cl)))
        if len(best) < int(c["min_primary"]):
            return m
        xs0 = min(int(stats[i][0]) for i in best)
        xs1 = max(int(stats[i][0]) + int(stats[i][2]) for i in best)
        if c.get("center_symmetry", True):
            cx = float(c["center_x"])
            xl = min(xs0, 2 * cx - xs1)
            xr = max(xs1, 2 * cx - xs0)
        else:
            xl, xr = xs0, xs1
        x0 = max(0, int(xl - int(c["line_x_pad_left"])))
        x1 = min(W, int(xr + int(c["line_x_pad_right"])))
        y0 = max(self.band_y0, min(self.band_y1 - 1, int(c["row_y0"])))
        y1 = max(y0 + 1, min(self.band_y1, int(c["row_y1"])))
        rect = np.zeros((self.band_y1 - self.band_y0, W), dtype=np.uint8)
        rect[y0 - self.band_y0:y1 - self.band_y0, x0:x1] = 1
        white = ((mn > int(c["low_white_thresh"])) & ((mx - mn) < int(c["low_sat_max"])))
        dark = (mn < int(c["dark_thresh"])).astype(np.uint8)
        near_dark = cv2.dilate(dark, self.k_dark) > 0
        seed = (white & near_dark & (rect > 0)).astype(np.uint8)
        if not seed.any():
            return m
        d = cv2.dilate(seed * 255, self.k_dil, iterations=int(c["dilate_iters"]))
        m[self.band_y0:self.band_y1] = d
        return m


class STTNInpainter:
    def __init__(self, cfg, model=None):
        self.c = cfg
        self.W, self.H = int(cfg["width"]), int(cfg["height"])
        self.WIN_Y0, self.SPLIT_H = int(cfg["window_y0"]), int(cfg["window_h"])
        self.MW, self.MH = int(cfg["model_w"]), int(cfg["model_h"])
        if model is not None:
            self.model = model
            return
        sys.path.insert(0, cfg["sttn_code_dir"])
        from network_sttn import InpaintGenerator
        weights = cfg["model_weights"]
        if not os.path.exists(weights):
            raise SystemExit("STTN 权重不存在: " + weights)
        model = InpaintGenerator().to("cuda")
        model.load_state_dict(torch.load(weights, map_location="cuda")["netG"])
        model.eval()
        self.model = model

    def det_chunk(self, frames, masks):
        c = self.c
        n = len(frames)
        crops, lb, low_masks = [], [], []
        for fr, m in zip(frames, masks):
            crops.append(cv2.cvtColor(cv2.resize(fr[self.WIN_Y0:self.WIN_Y0 + self.SPLIT_H], (self.MW, self.MH)), cv2.COLOR_BGR2RGB))
            lm = cv2.resize(m[self.WIN_Y0:self.WIN_Y0 + self.SPLIT_H], (self.MW, self.MH), interpolation=cv2.INTER_AREA)
            b = (lm > int(c["model_mask_thresh"])).astype(np.uint8)
            for _ in range(int(c["model_mask_dilate"])):
                b = cv2.dilate(b, K3, iterations=1)
            lb.append(b)
            low_masks.append(lm)
        arr = np.stack(crops, axis=0).astype(np.float32) / 255.0
        feats = torch.from_numpy(np.transpose(arr, (0, 3, 1, 2))).contiguous() * 2 - 1
        mt = torch.from_numpy(np.stack(lb, axis=0).astype(np.float32)).unsqueeze(1).contiguous().to("cuda")
        feats = feats.to("cuda")
        comps = [None] * n
        stride = int(c["stride"])
        ref_len = int(c["ref_len"])
        with torch.no_grad():
            enc = self.model.encoder((feats * (1 - mt)).view(n, 3, self.MH, self.MW))
            _, ch, fh, fw = enc.size()
            enc = enc.view(1, n, ch, fh, fw)
            for f in range(0, n, stride):
                neigh = [i for i in range(max(0, f - stride), min(n, f + stride + 1))]
                refs = [i for i in range(0, n, ref_len) if i not in neigh]
                pred_feat = self.model.infer(enc[0, neigh + refs], mt[neigh + refs])
                pred_img = torch.tanh(self.model.decoder(pred_feat[:len(neigh)]))
                pred_img = ((pred_img + 1) / 2).cpu().permute(0, 2, 3, 1).numpy() * 255
                for k, idx in enumerate(neigh):
                    img = pred_img[k].astype(np.uint8)
                    bm = lb[idx] > 0
                    img = img * bm[:, :, None] + crops[idx] * (1 - bm[:, :, None])
                    img = img.astype(np.uint8)
                    if comps[idx] is None:
                        comps[idx] = img
                    else:
                        comps[idx] = (comps[idx].astype(np.float32) * 0.5 + img.astype(np.float32) * 0.5).astype(np.uint8)
        return comps

    def apply(self, fr, comp, mask):
        mfull = mask[self.WIN_Y0:self.WIN_Y0 + self.SPLIT_H]
        if not mfull.any():
            return fr
        alpha = cv2.GaussianBlur((mfull > 0).astype(np.float32), (0, 0), float(self.c["blend_sigma"]))
        cbgr = cv2.cvtColor(cv2.resize(comp, (self.W, self.SPLIT_H)), cv2.COLOR_RGB2BGR)
        out = fr.copy()
        win = out[self.WIN_Y0:self.WIN_Y0 + self.SPLIT_H].astype(np.float32)
        out[self.WIN_Y0:self.WIN_Y0 + self.SPLIT_H] = (win * (1 - alpha[:, :, None]) + cbgr.astype(np.float32) * alpha[:, :, None]).astype(np.uint8)
        return out


def load_frames_from_source(source_dir, pattern, ep, s, e):
    path = os.path.join(source_dir, pattern.format(ep=ep))
    if not os.path.exists(path):
        raise SystemExit("源视频不存在: " + path)
    cap = cv2.VideoCapture(path)
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(s))
    frames = []
    for _ in range(int(e) - int(s)):
        ok, fr = cap.read()
        if not ok:
            break
        frames.append(fr)
    cap.release()
    if len(frames) != int(e) - int(s):
        raise SystemExit("源解码帧数不足: %s %s-%s got %d" % (path, s, e, len(frames)))
    return frames


def load_frames_from_video(cap, n):
    frames = []
    for _ in range(n):
        ok, fr = cap.read()
        if not ok:
            break
        frames.append(fr)
    return frames


def process_block(frames, masks, masker, inp):
    """只对有字形的帧跑 STTN（含上下文分组），其他帧原样返回。"""
    c = masker.c
    n = len(frames)
    active = [i for i, m in enumerate(masks) if m.any()]
    if not active:
        return list(frames)
    if int(c.get("selective_context", 0)) < 0:
        active = list(range(n))
    out = list(frames)
    ctx = max(0, int(c.get("selective_context", 3)))
    chunk = max(1, int(c["chunk"]))
    groups = []
    for idx in active:
        a, b = max(0, idx - ctx), min(n, idx + ctx + 1)
        if groups and a <= groups[-1][1]:
            groups[-1][1] = max(groups[-1][1], b)
        else:
            groups.append([a, b])
    for a, b in groups:
        for cs in range(a, b, chunk):
            ce = min(b, cs + chunk)
            if not any(masks[j].any() for j in range(cs, ce)):
                continue
            part = frames[cs:ce]
            parts_masks = masks[cs:ce]
            comps = inp.det_chunk(part, parts_masks)
            for k in range(len(part)):
                gi = cs + k
                if not masks[gi].any():
                    continue
                out[gi] = inp.apply(frames[gi], comps[k], masks[gi])
            del comps
            torch.cuda.empty_cache()
    return out


def write_progress(path, stage, done, total, extra=None, t0=None):
    d = {"stage": stage, "done_frames": int(done), "total_frames": int(total),
         "percent": round(done * 100.0 / max(1, total), 2),
         "elapsed_s": round(time.time() - (t0 or time.time()), 1),
         "last_update": time.strftime("%Y-%m-%d %H:%M:%S")}
    if t0:
        d["fps_eff"] = round(done / max(time.time() - t0, 0.1), 2)
    if extra:
        d.update(extra)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def imwrite_u(path, img, quality=92):
    """cv2.imwrite 在 Windows 下写中文路径会乱码/失败，统一用 imencode + Python 写文件。"""
    ok, buf = cv2.imencode(os.path.splitext(path)[1] or ".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), int(quality)])
    if not ok:
        raise SystemExit("imencode fail: " + path)
    with open(path, "wb") as f:
        f.write(buf.tobytes())


def sample_mode(cfg, args):
    require_cuda()
    masker = SubtitleMasker(cfg)
    inp = STTNInpainter(cfg)
    out_dir = args.sample_out_dir
    os.makedirs(out_dir, exist_ok=True)
    results = []
    samples = []
    for item in args.sample:
        for tok in item.split(","):
            tok = tok.strip()
            if not tok:
                continue
            ep, fr = tok.split(":")
            samples.append((int(ep), int(fr)))
    for ep, f in samples:
        path = os.path.join(args.source_dir, cfg["source_pattern"].format(ep=ep))
        cap = cv2.VideoCapture(path)
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) + 0.5)
        ctx = max(0, int(cfg.get("selective_context", 3)))
        s0, s1 = max(0, f - ctx), min(total, f + ctx + 1)
        cap.set(cv2.CAP_PROP_POS_FRAMES, s0)
        frames = load_frames_from_video(cap, s1 - s0)
        cap.release()
        masks = [masker.mask(fr) for fr in frames]
        mid = f - s0
        comps = inp.det_chunk(frames, masks) if masks[mid].any() else None
        clean = inp.apply(frames[mid], comps[mid], masks[mid]) if comps is not None else frames[mid].copy()
        # 对比图：源/掩码/去字（只截字幕窗口带，便于目检）
        y0, y1 = int(cfg["window_y0"]), int(cfg["window_y0"]) + int(cfg["window_h"])
        src_crop = frames[mid][y0:y1].copy()
        m_crop = cv2.cvtColor(masks[mid][y0:y1], cv2.COLOR_GRAY2BGR)
        cl_crop = clean[y0:y1].copy()
        cmp_img = np.vstack([src_crop, m_crop, cl_crop])
        tag = "ep%02d_f%05d" % (ep, f)
        out_path = os.path.join(out_dir, tag + "_compare.jpg")
        imwrite_u(out_path, cmp_img)
        full_path = os.path.join(out_dir, tag + "_clean.jpg")
        imwrite_u(full_path, clean)
        row = {"sample": "%d:%d" % (ep, f), "mask_px": int((masks[mid] > 0).sum()),
               "mask_active": bool(masks[mid].any()), "compare": out_path, "clean_full": full_path}
        results.append(row)
        print("SAMPLE %s mask_active=%s mask_px=%d -> %s" % (row["sample"], row["mask_active"], row["mask_px"], out_path), flush=True)
    with open(os.path.join(out_dir, "sample_check.json"), "w", encoding="utf-8") as f:
        json.dump({"config": cfg, "samples": results,
                   "note": "小样只供目检，不自动判PASS；必须人看对比图确认字清干净且非字幕内容未误伤后，才可跑全片（AGENTS硬规则32）"},
                  f, ensure_ascii=False, indent=2)
    print("小样输出目录:", out_dir, "（请逐张看 *_compare.jpg：上=源 / 中=掩码 / 下=去字；通过后再跑全片）")
    return 0


def full_mode(cfg, args):
    t0 = time.time()
    require_cuda()
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    check_nvenc(cfg, os.path.join(os.path.dirname(os.path.abspath(args.out)), "_nvenc_probe.mp4"))
    masker = SubtitleMasker(cfg)
    inp = STTNInpainter(cfg)
    # 构造处理块列表：(ep, s, e) 或 ("video", s, e)
    blocks = []
    if args.edl:
        edl = json.load(open(args.edl, encoding="utf-8"))
        max_t = int(cfg["max_task_frames"])
        shot_tables = None
        shot_path = args.shot_table or cfg.get("shot_table")
        if args.shot_table:
            cfg["shot_table"] = args.shot_table
        if shot_path and os.path.exists(shot_path):
            shot_tables = json.load(open(shot_path, encoding="utf-8"))
            print("shot_table=%s（EDL 段将按镜头边界切块）" % shot_path, flush=True)
        for seg in edl["segments"]:
            ep = int(seg["source"]["ep"])
            seg_s, seg_e = int(seg["source"]["start_frame"]), int(seg["source"]["end_frame_excl"])
            cuts = [seg_s]
            if shot_tables is not None:
                shots = shot_tables.get("ep%02d" % ep, {}).get("shots", [])
                for sh in shots:
                    sf = int(sh["start_frame"])
                    if seg_s < sf < seg_e:
                        cuts.append(sf)
            cuts.append(seg_e)
            cuts = sorted(set(cuts))
            for a, b in zip(cuts[:-1], cuts[1:]):
                cur = a
                while cur < b:
                    ce = min(b, cur + max_t)
                    blocks.append((ep, cur, ce))
                    cur = ce
        total_expected = sum(e - s for _, s, e in blocks)
    elif args.video:
        cap = cv2.VideoCapture(args.video)
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) + 0.5)
        cap.release()
        max_t = int(cfg["max_task_frames"])
        cur = 0
        while cur < total_frames:
            ce = min(total_frames, cur + max_t)
            blocks.append(("video", cur, ce))
            cur = ce
        total_expected = total_frames
    else:
        raise SystemExit("全片模式需 --edl 或 --video")
    if os.path.exists(args.out) and not args.force:
        raise SystemExit("输出已存在，拒绝覆盖（硬规则32：母带版本化，新尝试写新路径；确需覆盖加 --force）: " + args.out)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
           "-s", "%dx%d" % (int(cfg["width"]), int(cfg["height"])), "-r", str(cfg["fps"]), "-i", "-", "-an",
           "-c:v", "h264_nvenc", "-preset", str(cfg["nvenc_preset"]), "-cq", str(cfg["nvenc_cq"]),
           "-pix_fmt", "yuv420p", "-r", str(cfg["fps"]), args.out]
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    done = 0
    write_progress(args.progress, "running", 0, total_expected, {"output": args.out}, t0)
    vcap = cv2.VideoCapture(args.video) if args.video else None
    for bi, (ep, s, e) in enumerate(blocks):
        if ep == "video":
            frames = load_frames_from_video(vcap, e - s)
        else:
            frames = load_frames_from_source(args.source_dir, cfg["source_pattern"], ep, s, e)
        if len(frames) != e - s:
            raise SystemExit("decode fail block %s %s-%s got %d" % (ep, s, e, len(frames)))
        masks = [masker.mask(fr) for fr in frames]
        outs = process_block(frames, masks, masker, inp)
        for fr in outs:
            enc.stdin.write(fr.tobytes())
        done += len(frames)
        write_progress(args.progress, "running", done, total_expected,
                       {"block_index": bi + 1, "block_total": len(blocks), "current": "%s %s-%s" % (ep, s, e),
                        "output": args.out}, t0)
        if bi % 2 == 0:
            print("block %d/%d %s %s-%s done=%d/%d elapsed=%.0fs" % (bi + 1, len(blocks), ep, s, e, done, total_expected, time.time() - t0), flush=True)
    if vcap is not None:
        vcap.release()
    enc.stdin.close()
    rc = enc.wait()
    if rc != 0:
        write_progress(args.progress, "failed", done, total_expected, {"error": "ffmpeg nvenc rc=%d" % rc}, t0)
        raise SystemExit(rc)
    if not os.path.exists(args.out) or os.path.getsize(args.out) < 1000:
        raise SystemExit("output missing")
    write_progress(args.progress, "done", done, total_expected, {"output": args.out}, t0)
    print("DONE frames=%d elapsed=%.1fs -> %s" % (done, time.time() - t0, args.out), flush=True)
    return 0


def main():
    ap = argparse.ArgumentParser(description="STTN-det 去原片烧录字幕 通用版（配置驱动／CUDA强制／NVENC强制）")
    ap.add_argument("--config", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "去字幕_STTN_通用_配置模板.json"),
                    help="配置文件 JSON（不给则用工具同目录模板）")
    ap.add_argument("--source-dir", default=os.path.join(ROOT, "工作区", "月薪八千被嫌弃", "原片"))
    ap.add_argument("--edl", default=None)
    ap.add_argument("--shot-table", default=None,
                    help="可选：镜头边界表 JSON（格式同 索引\\镜头表.json），EDL 段在镜头边界处切块")
    ap.add_argument("--video", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--progress", default=None)
    ap.add_argument("--force", action="store_true", help="允许覆盖输出（默认拒绝，母带版本化）")
    ap.add_argument("--sample", action="append", default=[], help="小样帧 ep:frame，可逗号分隔/多次传，如 --sample 1:1391,2:1062")
    ap.add_argument("--sample-out-dir", default=None)
    args = ap.parse_args()
    cfg = dict(DEFAULT_CFG)
    if args.config and os.path.exists(args.config):
        cfg = deep_update(cfg, json.load(open(args.config, encoding="utf-8")))
    elif args.config and os.path.isfile(args.config):
        raise SystemExit("配置文件不存在: " + args.config)
    if args.progress is None:
        args.progress = os.path.join(os.path.dirname(os.path.abspath(args.out or "out.mp4")), "进度_去字幕.json")
    with gpu_slot("去字幕_STTN", os.path.basename(args.out or args.sample_out_dir or "")):
        if args.sample:
            if not args.sample_out_dir:
                raise SystemExit("小样模式需 --sample-out-dir")
            return sample_mode(cfg, args)
        if not args.out:
            raise SystemExit("全片模式需 --out")
        return full_mode(cfg, args)


if __name__ == "__main__":
    sys.exit(main())
