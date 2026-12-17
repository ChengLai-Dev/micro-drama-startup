# -*- coding: utf-8 -*-
"""观片辅助 OCR：抽帧识别烧录字幕（RapidOCR/ONNX，GPU 必须，禁止静默回退 CPU）。

结果落 观看笔记\\_ocr_epNN.json；同集已有结果默认跳过，--force 重跑。
用法：python 观片OCR_字幕.py --ep 1 [--fps-sample 2] [--force]
"""
import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import torch

TORCH_LIB = os.path.join(os.path.dirname(torch.__file__), "lib")
os.environ["PATH"] = TORCH_LIB + os.pathsep + os.environ.get("PATH", "")
os.add_dll_directory(TORCH_LIB)

from rapidocr_onnxruntime import RapidOCR  # noqa: E402

DRAMA_DIR = Path(__file__).resolve().parents[1]
NOTE_DIR = DRAMA_DIR / "观看笔记"
MANIFEST = DRAMA_DIR / "分析" / "素材清单.json"

SCORE_MIN = 0.5


def require_cuda_providers(engine):
    pairs = [
        ("det", engine.text_det.infer),
        ("cls", engine.text_cls.infer),
        ("rec", engine.text_rec.session),
    ]
    for name, sess in pairs:
        providers = sess.session.get_providers()
        if not providers or providers[0] != "CUDAExecutionProvider":
            raise SystemExit(f"[FATAL] OCR {name} provider={providers}，未走 CUDA，禁止 CPU 回退")
        print(f"[gpu] {name}: {providers[0]}")


def norm_text(text):
    return re.sub(r"[\s，。！？、,.!?：:；;“”\"'‘’…\-]", "", text)


def merge_runs(samples, sample_dt):
    """samples: [(t, text, score, box)]；连续相同文本合并为时间区间。"""
    runs = []
    for t, text, score, box in samples:
        key = norm_text(text)
        if not key:
            continue
        if runs and runs[-1]["key"] == key and t - runs[-1]["end"] <= sample_dt * 1.6:
            runs[-1]["end"] = t + sample_dt
            runs[-1]["score"] = max(runs[-1]["score"], score)
            runs[-1]["hits"] += 1
        else:
            runs.append({
                "key": key, "text": text, "start": t, "end": t + sample_dt,
                "score": score, "hits": 1, "box": box,
            })
    return runs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ep", type=int, required=True)
    ap.add_argument("--fps-sample", type=float, default=2.0)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    out_path = NOTE_DIR / f"_ocr_ep{args.ep:02d}.json"
    if out_path.exists() and not args.force:
        print(f"[skip] {out_path} 已存在（--force 重跑）")
        return

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    ep_info = next(e for e in manifest["episodes"] if e["ep"] == args.ep)
    video_path = Path(ep_info["path"])
    fps = ep_info["fps"]
    duration = ep_info["duration"]

    engine = RapidOCR(det_use_cuda=True, cls_use_cuda=True, rec_use_cuda=True)
    require_cuda_providers(engine)

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise SystemExit(f"[FATAL] 打不开视频 {video_path}")
    step = max(1, int(round(fps / args.fps_sample)))
    sample_dt = step / fps
    frame_idx = 0
    todo = []
    while True:
        ok = cap.grab()
        if not ok:
            break
        if frame_idx % step == 0:
            todo.append(frame_idx)
        frame_idx += 1
    cap.release()
    print(f"[plan] ep{args.ep:02d} duration={duration}s fps={fps} 采样={len(todo)} 帧（{args.fps_sample}fps）")

    cap = cv2.VideoCapture(str(video_path))
    subs, others = [], []
    t0 = time.time()
    for n, idx in enumerate(todo):
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok:
            continue
        t = idx / fps
        result, _ = engine(frame)
        if not result:
            continue
        for box, text, score in result:
            if score < SCORE_MIN:
                continue
            ys = [p[1] for p in box]
            rec = (round(t, 2), text.strip(), round(float(score), 3), [int(min(p[0] for p in box)), int(min(ys))])
            if min(ys) > frame.shape[0] * 0.55:
                subs.append(rec)
            else:
                others.append(rec)
        if (n + 1) % 20 == 0:
            print(f"[ocr] {n + 1}/{len(todo)}  {(time.time() - t0):.0f}s", flush=True)
    cap.release()

    sub_runs = merge_runs(subs, sample_dt)
    other_runs = merge_runs(others, sample_dt)
    payload = {
        "ep": args.ep,
        "source": str(video_path),
        "fps": fps,
        "fps_sample": args.fps_sample,
        "duration": duration,
        "frames_ocr": len(todo),
        "elapsed_s": round(time.time() - t0, 1),
        "subtitles": sub_runs,
        "other_text": other_runs,
    }
    NOTE_DIR.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[done] {out_path}  字幕行={len(sub_runs)} 其他文本={len(other_runs)}")
    for r in sub_runs:
        print(f"  {r['start']:6.2f}-{r['end']:6.2f}  {r['text']}")


if __name__ == "__main__":
    main()
