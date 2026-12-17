# -*- coding: utf-8 -*-
# 阶段8 去原片烧录字幕 V7（掩码 V5.2）：STTN-det 宽掩码 15×15×2 + 行包围盒内全部白芯笔画 + 低分辨率 mask 放宽阈值并膨胀
# 用法: python script\去字幕_STTNdet_V7.py [--edl 中间产物\EDL_决策.json] [--out 中间产物\发布版_去字幕_视频_V7.mp4]
# 口径：只处理 EDL 入选画面；只对判定有字幕字形的帧(+前后各3帧上下文)跑 STTN，无字形帧原样输出（保护白评论气泡/白衣）；
#      STTN 强制 CUDA、编码强制 NVENC（失败非零退出，禁止回退 CPU/x264）；不覆盖旧母带，输出写新路径 V7。
import argparse
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import cv2
import numpy as np
import torch

from 去字幕_掩码V5 import glyph_mask_v5, W, H
from 去字幕_V7推理 import require_cuda, load_model, det_chunk, apply_inpaint, WIN_Y0, SPLIT_H, FPS

ROOT = os.path.dirname(HERE)
SRC_DIR = os.path.join(ROOT, "原片")
SHOT_JSON = os.path.join(ROOT, "索引", "镜头表.json")
WEIGHTS = r"D:\Code\temp\vsr_src\backend\models\sttn-det\sttn.pth"
CHUNK = 80


def check_nvenc():
    probe = os.path.join(ROOT, "中间产物", "_nvenc_probe.mp4")
    r = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:s=1080x1920:r=25:d=0.2",
                        "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "19", "-pix_fmt", "yuv420p", "-y", probe],
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise SystemExit("NVENC 不可用，禁止回退 x264，退出(exit=3): " + r.stderr[:300])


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
    ap = argparse.ArgumentParser()
    ap.add_argument("--edl", default=os.path.join(ROOT, "中间产物", "EDL_决策.json"))
    ap.add_argument("--out", default=os.path.join(ROOT, "中间产物", "发布版_去字幕_视频_V7.mp4"))
    ap.add_argument("--progress", default=os.path.join(ROOT, "中间产物", "进度_去字幕_V7.json"))
    args = ap.parse_args()
    t0 = time.time()
    require_cuda()
    check_nvenc()
    edl = json.load(open(args.edl, encoding="utf-8"))
    shot_tables = json.load(open(SHOT_JSON, encoding="utf-8"))
    tasks = build_tasks(edl, shot_tables)
    total_frames = sum(t["e"] - t["s"] for t in tasks)
    if total_frames != edl["total_frames"]:
        raise SystemExit("task frames != EDL total_frames")
    if os.path.abspath(args.out) in (
            os.path.abspath(os.path.join(ROOT, "中间产物", "发布版_去字幕_视频.mp4")),
            os.path.abspath(os.path.join(ROOT, "中间产物", "发布版_去字幕_视频_V6.mp4"))):
        raise SystemExit("禁止覆盖旧母带，--out 必须写新路径")
    print("tasks=%d total_frames=%d out=%s" % (len(tasks), total_frames, args.out), flush=True)
    model = load_model(WEIGHTS)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "%dx%d" % (W, H), "-r", str(FPS),
           "-i", "-", "-an", "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "19", "-pix_fmt", "yuv420p",
           "-r", str(FPS), args.out]
    enc_p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    done = 0
    active_total = 0
    prog_path = args.progress

    def write_prog(stage, extra=None):
        d = {"stage": stage, "done_frames": done, "total_frames": total_frames,
             "percent": round(done / total_frames * 100, 2), "elapsed_s": round(time.time() - t0, 1),
             "last_update": time.strftime("%Y-%m-%d %H:%M:%S")}
        if extra:
            d.update(extra)
        tmp = prog_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
        os.replace(tmp, prog_path)

    caps = {}
    write_prog("running")
    for ti, t in enumerate(tasks):
        ep = t["ep"]
        if ep not in caps:
            caps[ep] = cv2.VideoCapture(os.path.join(SRC_DIR, "第%d集.mp4" % ep))
        cap = caps[ep]
        cap.set(cv2.CAP_PROP_POS_FRAMES, t["s"])
        frames = []
        for _ in range(t["e"] - t["s"]):
            ok, fr = cap.read()
            if not ok:
                break
            frames.append(fr)
        if len(frames) != t["e"] - t["s"]:
            raise SystemExit("decode source fail %s ep%d %d-%d got %d" % (t["seg"], ep, t["s"], t["e"], len(frames)))
        masks = [glyph_mask_v5(fr) for fr in frames]
        active = [i for i, m in enumerate(masks) if m.any()]
        active_total += len(active)
        if active:
            groups = []
            for idx in active:
                a, b = max(0, idx - 3), min(len(frames), idx + 4)
                if groups and a <= groups[-1][1]:
                    groups[-1][1] = max(groups[-1][1], b)
                else:
                    groups.append([a, b])
            for a, b in groups:
                for cs in range(a, b, CHUNK):
                    ce = min(b, cs + CHUNK)
                    if not any(masks[j].any() for j in range(cs, ce)):
                        continue
                    part = frames[cs:ce]
                    comps = det_chunk(model, part, masks[cs:ce])
                    for k in range(len(part)):
                        gi = cs + k
                        if not masks[gi].any():
                            continue
                        frames[gi] = apply_inpaint(frames[gi], comps[k], masks[gi])
                    del comps
            torch.cuda.empty_cache()
        for fr in frames:
            enc_p.stdin.write(fr.tobytes())
        done += len(frames)
        el = time.time() - t0
        write_prog("running", {"task_index": ti, "task_total": len(tasks), "current": "%s ep%d %d-%d" % (t["seg"], ep, t["s"], t["e"]),
                               "masked_frames_in_task": len(active), "frames_in_task": len(frames),
                               "active_frames_total": active_total,
                               "fps_eff": round(done / max(el, 0.1), 2), "eta_s": round((total_frames - done) / max(done / max(el, 0.1), 0.01), 0)})
        if ti % 4 == 0:
            print("task %d/%d %s ep%d %d-%d active=%d/%d done=%d/%d elapsed=%.0fs fps=%.2f" % (
                ti + 1, len(tasks), t["seg"], ep, t["s"], t["e"], len(active), len(frames), done, total_frames, el,
                done / max(el, 0.1)), flush=True)
        del frames
        torch.cuda.empty_cache()
    for c in caps.values():
        c.release()
    enc_p.stdin.close()
    rc = enc_p.wait()
    if rc != 0:
        write_prog("failed", {"error": "ffmpeg nvenc rc=%d" % rc})
        raise SystemExit(rc if rc else 3)
    ok = os.path.exists(args.out) and os.path.getsize(args.out) > 1000
    if not ok:
        raise SystemExit("output missing")
    write_prog("done", {"output": args.out, "active_frames_total": active_total})
    print("DONE frames=%d active=%d elapsed=%.1fs -> %s" % (done, active_total, time.time() - t0, args.out), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
