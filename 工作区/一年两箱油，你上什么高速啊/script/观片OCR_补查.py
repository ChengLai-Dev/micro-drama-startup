# -*- coding: utf-8 -*-
"""争议区间补查：裁字幕带（默认 y 55%-92%）放大 2x，4fps 加密 OCR，不落缓存。
用法：python 观片OCR_补查.py --ep 2 --start 36 --end 41
"""
import argparse
import os
from pathlib import Path

import cv2
import torch

TORCH_LIB = os.path.join(os.path.dirname(torch.__file__), "lib")
os.environ["PATH"] = TORCH_LIB + os.pathsep + os.environ.get("PATH", "")
os.add_dll_directory(TORCH_LIB)

from rapidocr_onnxruntime import RapidOCR  # noqa: E402

DRAMA_DIR = Path(__file__).resolve().parents[1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ep", type=int, required=True)
    ap.add_argument("--start", type=float, required=True)
    ap.add_argument("--end", type=float, required=True)
    ap.add_argument("--fps-sample", type=float, default=4.0)
    ap.add_argument("--y0", type=float, default=0.55)
    ap.add_argument("--y1", type=float, default=0.92)
    args = ap.parse_args()

    video = DRAMA_DIR / "原片" / f"第{args.ep}集.mp4"
    engine = RapidOCR(det_use_cuda=True, cls_use_cuda=True, rec_use_cuda=True)
    for name, sess in (("det", engine.text_det.infer), ("cls", engine.text_cls.infer), ("rec", engine.text_rec.session)):
        providers = sess.session.get_providers()
        if not providers or providers[0] != "CUDAExecutionProvider":
            raise SystemExit(f"[FATAL] OCR {name} provider={providers}，未走 CUDA")
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS)
    step = max(1, int(round(fps / args.fps_sample)))
    f0, f1 = int(args.start * fps), int(args.end * fps)
    last = None
    for idx in range(f0, f1, step):
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok:
            break
        h = frame.shape[0]
        crop = frame[int(h * args.y0):int(h * args.y1), :]
        crop = cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        result, _ = engine(crop)
        text = " | ".join(r[1] for r in result if r[2] >= 0.5) if result else ""
        if text != last:
            print(f"{idx / fps:6.2f}s f{idx:5d}  {text}")
            last = text
    cap.release()


if __name__ == "__main__":
    main()
