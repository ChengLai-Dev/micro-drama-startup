# -*- coding: utf-8 -*-
# 发布版去字幕母带 V5（2026-12-18 稳健掩码全片重跑）：修复 V1–V4 原字幕残字/涂抹
#   - 原 SubtitleMasker 只认「白芯+近黑描边 seed」（dark_thresh=95）且要求 >=2 主字形：
#     对描边偏灰的笔画漏 seed（如「缠」竖笔）、对单字/双字字幕（「爸」「一天」「这」）整帧返回 0
#     → V1–V4 母带残留大量白笔画/整字（N007/N009/N014/N015/N019/N020/N021/N025/O004/O007/O008 尾「这」/N046 等）。
#   - 本脚本按当前 EDL（含 2026-12-18 N001→ep13 f930–978、N014→ep05 f97–150 两处换镜）从原片整片重跑 STTN-det：
#     1) 基础掩码活跃帧：在基础掩码 bbox 内放宽 seed 条件（white mn>200/sat<75 且 dark<135 的 21×21 邻域），保留原掩码并并集，
#        15×15×2 膨胀 → 覆盖灰描边笔画与细笔画；
#     2) 基础掩码整帧为 0 的已知单字/双字字幕帧（强制段 FORCED_RANGES）：按白芯连通域 bbox 外扩做整行矩形掩码（整段连续帧全掩码，
#        避免 STTN 参考邻帧字幕产生「抄字」鬼影）。
#   - CUDA/NVENC 强制；输出 3813 帧 / 24fps / 1080×1920 / 158.875s；不覆盖旧母带 V1..V4。
# 用法: python script\重跑发布版去字幕_稳健掩码_V5.py --out 中间产物\发布版_去字幕_视频_V5_new.mp4
import argparse
import importlib.util
import json
import os
import subprocess
import sys

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.dirname(os.path.dirname(ROOT))
TOOLS = os.path.join(BASE, "tools")
FPS = 24

# 基础 SubtitleMasker 整帧=0、但原片确有单字/双字字幕的源帧区间（ep, start, end_excl）——由 全片 mask_miss 扫描 + 逐帧目检确认：
#   ep05 f7–10「爸」、ep05 f234–249「一天」、ep15 f749–763「这」（O008 尾 749–754 与 N046 首 755–763 连成一句，含淡出尾帧）
FORCED_RANGES = [(5, 7, 11), (5, 234, 250), (15, 749, 764)]


def load_tool():
    spec = importlib.util.spec_from_file_location("sttn_tool", os.path.join(TOOLS, "去字幕_STTN_通用.py"))
    st = importlib.util.module_from_spec(spec)
    sys.modules["sttn_tool"] = st
    spec.loader.exec_module(st)
    return st


class RobustMasker:
    def __init__(self, cfg, base):
        self.c = cfg
        self.base = base
        self.W, self.H = int(cfg["width"]), int(cfg["height"])
        self.by0, self.by1 = int(cfg["band_y0"]), int(cfg["band_y1"])
        self.k_dil = base.k_dil
        self.k_near = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (21, 21))

    def forced_rect(self, fr):
        band = fr[self.by0:self.by1].astype(np.int16)
        mn = band.min(axis=2)
        mx = band.max(axis=2)
        wh = ((mn > int(self.c["white_thresh"])) & ((mx - mn) < int(self.c["sat_max"]))).astype(np.uint8)
        n, lab, stats, cent = cv2.connectedComponentsWithStats(wh, 8)
        boxes = []
        for i in range(1, n):
            x, y, w, h, area = [int(v) for v in stats[i]]
            ya = y + self.by0
            if area >= 15 and 50 <= x <= 1000 and ya + h >= 1235 and ya <= 1345 and h <= 110:
                boxes.append((x, x + w, ya, ya + h))
        m = np.zeros((self.H, self.W), dtype=np.uint8)
        if boxes:
            x0 = max(0, min(b[0] for b in boxes) - 18)
            x1 = min(self.W, max(b[1] for b in boxes) + 19)
            y0 = max(0, min(b[2] for b in boxes) - 10)
            y1 = min(self.H, max(b[3] for b in boxes) + 11)
            m[y0:y1, x0:x1] = 255
        else:
            m[1236:1346, 240:840] = 255
        return m

    def mask(self, fr, ep, src_frame):
        m0 = self.base.mask(fr)
        if m0.any():
            ys, xs = np.where(m0 > 0)
            x0 = max(0, int(xs.min()) - 16)
            x1 = min(self.W, int(xs.max()) + 17)
            y0 = max(self.by0, int(ys.min()) - 8)
            y1 = min(self.by1, int(ys.max()) + 9)
            band = fr[self.by0:self.by1].astype(np.int16)
            mn = band.min(axis=2)
            mx = band.max(axis=2)
            white = (mn > 200) & ((mx - mn) < 75)
            dark = (mn < 135).astype(np.uint8)
            near = cv2.dilate(dark, self.k_near) > 0
            rect = np.zeros((self.by1 - self.by0, self.W), dtype=bool)
            rect[y0 - self.by0:y1 - self.by0, x0:x1] = True
            seed = np.zeros((self.H, self.W), dtype=np.uint8)
            seed[self.by0:self.by1] = ((white & near & rect) | (m0[self.by0:self.by1] > 0)).astype(np.uint8) * 255
            return cv2.dilate(seed, self.k_dil, iterations=int(self.c["dilate_iters"]))
        for fep, fa, fb in FORCED_RANGES:
            if ep == fep and fa <= src_frame < fb:
                return self.forced_rect(fr)
        return m0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--edl", default=os.path.join(ROOT, "中间产物", "EDL_决策.json"))
    ap.add_argument("--shot-table", default=os.path.join(ROOT, "索引", "镜头表.json"))
    ap.add_argument("--source-dir", default=os.path.join(ROOT, "原片"))
    ap.add_argument("--out", default=os.path.join(ROOT, "中间产物", "发布版_去字幕_视频_V5_new.mp4"))
    ap.add_argument("--progress", default=os.path.join(ROOT, "中间产物", "N001排查", "进度_稳健重跑.json"))
    args = ap.parse_args()
    if os.path.exists(args.out):
        raise SystemExit("输出已存在，拒绝覆盖（母带版本化）: " + args.out)
    st = load_tool()
    cfg = json.load(open(os.path.join(ROOT, "分析", "去字幕配置.json"), encoding="utf-8"))
    cfg = st.deep_update(st.DEFAULT_CFG, cfg)
    st.require_cuda()
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    check_tmp = os.path.join(os.path.dirname(os.path.abspath(args.out)), "_nvenc_probe_v5.mp4")
    st.check_nvenc(cfg, check_tmp)
    edl = json.load(open(args.edl, encoding="utf-8"))
    shot_tables = json.load(open(args.shot_table, encoding="utf-8")) if os.path.exists(args.shot_table) else None
    max_t = int(cfg["max_task_frames"])
    blocks = []
    for seg in edl["segments"]:
        ep = int(seg["source"]["ep"])
        seg_s, seg_e = int(seg["source"]["start_frame"]), int(seg["source"]["end_frame_excl"])
        cuts = [seg_s]
        if shot_tables is not None:
            for sh in shot_tables.get("ep%02d" % ep, {}).get("shots", []):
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
    if total_expected != int(edl["total_frames"]):
        raise SystemExit("blocks total %d != edl total_frames %d" % (total_expected, int(edl["total_frames"])))
    masker = RobustMasker(cfg, st.SubtitleMasker(cfg))
    inp = st.STTNInpainter(cfg)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "%dx%d" % (int(cfg["width"]), int(cfg["height"])),
           "-r", str(FPS), "-i", "-", "-an",
           "-c:v", "h264_nvenc", "-preset", str(cfg["nvenc_preset"]), "-cq", str(cfg["nvenc_cq"]),
           "-pix_fmt", "yuv420p", "-r", str(FPS), args.out]
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    done = 0
    t0 = __import__("time").time()
    st.write_progress(args.progress, "running", 0, total_expected, {"output": args.out}, t0)
    active_total = 0
    for bi, (ep, s, e) in enumerate(blocks):
        frames = st.load_frames_from_source(args.source_dir, cfg["source_pattern"], ep, s, e)
        if len(frames) != e - s:
            raise SystemExit("decode fail block ep%d %d-%d got %d" % (ep, s, e, len(frames)))
        masks = [masker.mask(fr, ep, s + k) for k, fr in enumerate(frames)]
        active_total += sum(1 for m in masks if m.any())
        outs = st.process_block(frames, masks, masker, inp)
        for fr in outs:
            enc.stdin.write(fr.tobytes())
        done += len(frames)
        st.write_progress(args.progress, "running", done, total_expected, {"block_index": bi + 1, "block_total": len(blocks), "active_frames": active_total, "current": "ep%d %d-%d" % (ep, s, e)}, t0)
        if bi % 4 == 0:
            print("block %d/%d ep%d %d-%d done=%d/%d active=%d elapsed=%.0fs" % (bi + 1, len(blocks), ep, s, e, done, total_expected, active_total, __import__("time").time() - t0), flush=True)
    enc.stdin.close()
    rc = enc.wait()
    if rc != 0:
        st.write_progress(args.progress, "failed", done, total_expected, {"error": "ffmpeg rc=%d" % rc}, t0)
        return rc
    st.write_progress(args.progress, "done", done, total_expected, {"output": args.out, "active_frames": active_total}, t0)
    print("DONE frames=%d active=%d elapsed=%.0fs -> %s" % (done, active_total, __import__("time").time() - t0, args.out), flush=True)
    return 0 if done == total_expected else 1


if __name__ == "__main__":
    sys.exit(main())
