# -*- coding: utf-8 -*-
# 阶段8 去原片烧录字幕（STTN-det 强制 CUDA；横屏 1920x1080 / 30fps；中文主行+日文小行同时在 y880-1050 带内）
# 输入: 中间产物\发布版_底片_无字幕_V5.mp4（已归一 1920x1080 无 ASS）
# 输出: 中间产物\发布版_去字幕_V5.mp4（NVENC p4 cq19，失败非零退出，禁止回退 x264/CPU）
# 只对有字幕字形的帧（+前后各3帧上下文）跑 STTN，无字形帧原样输出（保护白衣/亮景）
import json
import os
import subprocess
import sys
import time

import cv2
import numpy as np
import torch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, r"D:\Code\temp\narr_v1\sttn_test")
from network_sttn import InpaintGenerator  # noqa: E402

WEIGHTS = r"D:\Code\temp\vsr_src\backend\models\sttn-det\sttn.pth"
CROP_Y0, CROP_H = 880, 170
W, H, FPS = 1920, 1080, 30
MW, MH = 432, 240
STRIDE, REF_LEN = 5, 10
K15 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
K19 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (19, 19))
K3 = np.ones((3, 3), np.uint8)
SRC = os.path.join(ROOT, "中间产物", "发布版_底片_无字幕_V5.mp4")
OUT = os.path.join(ROOT, "中间产物", "发布版_去字幕_V5.mp4")
PROG = os.path.join(ROOT, "中间产物", "进度_去字幕_V5.json")


def require_cuda():
    if not torch.cuda.is_available():
        raise SystemExit("CUDA 不可用，禁止回退 CPU，退出(exit=2)")
    x = torch.ones(16, 16, device="cuda")
    _ = float((x @ x).sum().item())
    torch.cuda.synchronize()
    print("GPU_OK device=cuda name=%s" % torch.cuda.get_device_name(0), flush=True)


def check_nvenc():
    p = r"D:\Code\temp\sanjie_sttn_probe.mp4"
    r = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:s=1920x1080:r=30:d=0.2",
                        "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "19", "-pix_fmt", "yuv420p", "-y", p],
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise SystemExit("NVENC 不可用，禁止回退 x264，退出(exit=3): " + r.stderr[:300])


def load_model():
    if not os.path.exists(WEIGHTS):
        raise SystemExit("STTN 权重不存在: " + WEIGHTS)
    model = InpaintGenerator().to("cuda")
    model.load_state_dict(torch.load(WEIGHTS, map_location="cuda")["netG"])
    model.eval()
    return model


def glyph_mask(fr):
    band = fr[CROP_Y0:CROP_Y0 + CROP_H].astype(np.int16)
    mn = band.min(axis=2); mx = band.max(axis=2)
    white = ((mn > 200) & ((mx - mn) < 75))
    dark = (mn < 100).astype(np.uint8)
    near_dark = cv2.dilate(dark, K19) > 0
    cand = (white & near_dark).astype(np.uint8)
    n, labels, stats, cent = cv2.connectedComponentsWithStats(cand, 8)
    keep = np.zeros(cand.shape, dtype=np.uint8)
    for i in range(1, n):
        x, y, w, h, area = [int(v) for v in stats[i]]
        y_abs = y + CROP_Y0
        if area < 10:
            continue
        if (896 <= y_abs <= 970) and (6 <= h <= 64) and (2 <= w <= 140):
            keep[labels == i] = 1
    y0, y1 = 972 - CROP_Y0, 1048 - CROP_Y0
    b2 = fr[CROP_Y0 + y0:CROP_Y0 + y1].astype(np.int16)
    mn2 = b2.min(axis=2); mx2 = b2.max(axis=2)
    w2 = ((mn2 > 180) & ((mx2 - mn2) < 90)).astype(np.uint8)
    d2 = (mn2 < 110).astype(np.uint8)
    nd2 = cv2.dilate(d2, K19) > 0
    keep[y0:y1] |= (w2 & nd2).astype(np.uint8)
    if not keep.any():
        return np.zeros(fr.shape[:2], dtype=np.uint8)
    d = cv2.dilate(keep * 255, K15, iterations=2)
    m = np.zeros(fr.shape[:2], dtype=np.uint8)
    m[CROP_Y0:CROP_Y0 + CROP_H] = d
    return m


def det_chunk(model, frames, masks):
    n = len(frames)
    crops, lb = [], []
    for fr, m in zip(frames, masks):
        crops.append(cv2.cvtColor(cv2.resize(fr[CROP_Y0:CROP_Y0 + CROP_H], (MW, MH)), cv2.COLOR_BGR2RGB))
        lm = cv2.resize(m[CROP_Y0:CROP_Y0 + CROP_H], (MW, MH), interpolation=cv2.INTER_AREA)
        b = (lm > 4).astype(np.uint8)
        if b.any():
            b = cv2.dilate(b, K3, iterations=1)
        lb.append(b)
    arr = np.stack(crops, axis=0).astype(np.float32) / 255.0
    feats = torch.from_numpy(np.transpose(arr, (0, 3, 1, 2))).contiguous() * 2 - 1
    mt = torch.from_numpy(np.stack(lb, axis=0).astype(np.float32)).unsqueeze(1).contiguous().to("cuda")
    feats = feats.to("cuda")
    comps = [None] * n
    with torch.no_grad():
        enc = model.encoder((feats * (1 - mt)).view(n, 3, MH, MW))
        _, c_, fh, fw = enc.size()
        enc = enc.view(1, n, c_, fh, fw)
        for f in range(0, n, STRIDE):
            neigh = [i for i in range(max(0, f - STRIDE), min(n, f + STRIDE + 1))]
            refs = [i for i in range(0, n, REF_LEN) if i not in neigh]
            pred_feat = model.infer(enc[0, neigh + refs], mt[neigh + refs])
            pred_img = torch.tanh(model.decoder(pred_feat[:len(neigh)]))
            pred_img = ((pred_img + 1) / 2).cpu().permute(0, 2, 3, 1).numpy() * 255
            for k, idx in enumerate(neigh):
                img = pred_img[k].astype(np.uint8)
                bm = lb[idx] > 0
                img = img * bm[:, :, None] + crops[idx] * (1 - bm[:, :, None])
                img = img.astype(np.uint8)
                comps[idx] = img if comps[idx] is None else (comps[idx].astype(np.float32) * 0.5 + img.astype(np.float32) * 0.5).astype(np.uint8)
    return comps


def apply_inpaint(fr, comp, mask):
    mfull = mask[CROP_Y0:CROP_Y0 + CROP_H]
    if not mfull.any():
        return fr
    alpha = cv2.GaussianBlur((mfull > 0).astype(np.float32), (0, 0), 1.2)
    cbgr = cv2.cvtColor(cv2.resize(comp, (W, CROP_H)), cv2.COLOR_RGB2BGR)
    out = fr.copy()
    win = out[CROP_Y0:CROP_Y0 + CROP_H].astype(np.float32)
    out[CROP_Y0:CROP_Y0 + CROP_H] = (win * (1 - alpha[:, :, None]) + cbgr.astype(np.float32) * alpha[:, :, None]).astype(np.uint8)
    return out


def write_prog(d):
    tmp = PROG + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    os.replace(tmp, PROG)


CHUNK = 40  # 固定 40 帧分块（避免超长连续字幕组一次性进网络爆显存）


def main():
    t0 = time.time()
    require_cuda()
    check_nvenc()
    model = load_model()
    edl = json.load(open(os.path.join(ROOT, "中间产物", "EDL_决策.json"), encoding="utf-8"))
    total = edl["total_frames"]
    print("total_frames=%d chunk=%d" % (total, CHUNK), flush=True)
    cap = cv2.VideoCapture(SRC)
    if not cap.isOpened():
        raise SystemExit("open clean master fail")
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "%dx%d" % (W, H), "-r", str(FPS),
           "-i", "-", "-an", "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "19", "-pix_fmt", "yuv420p",
           "-r", str(FPS), OUT]
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    done = 0
    active_total = 0
    last_prog = 0.0
    k = 0
    while True:
        frames, masks = [], []
        for _ in range(CHUNK):
            ok, fr = cap.read()
            if not ok:
                break
            frames.append(fr)
            masks.append(glyph_mask(fr))
        if not frames:
            break
        act_idx = [i for i, m in enumerate(masks) if m.any()]
        if act_idx:
            comps = det_chunk(model, frames, masks)
            for i, (fr, m) in enumerate(zip(frames, masks)):
                if m.any():
                    out_fr = apply_inpaint(fr, comps[i], m)
                else:
                    out_fr = fr
                enc.stdin.write(out_fr.tobytes())
            active_total += len(act_idx)
        else:
            for fr in frames:
                enc.stdin.write(fr.tobytes())
        done += len(frames)
        k += len(frames)
        now = time.time()
        if now - last_prog > 10:
            last_prog = now
            write_prog({"stage": "running", "frame": k, "total": total, "percent": round(k / total * 100, 1),
                        "active_frames": active_total, "elapsed_s": round(now - t0, 1),
                        "speed_fps": round(k / max(0.1, now - t0), 2)})
            print("progress %d/%d (%.1f%%) active=%d elapsed=%.0fs fps=%.1f" % (
                k, total, k / total * 100, active_total, now - t0, k / max(0.1, now - t0)), flush=True)
    cap.release()
    enc.stdin.close()
    rc = enc.wait()
    if rc != 0:
        raise SystemExit("NVENC encode failed rc=%d" % rc)
    write_prog({"stage": "done", "frame": done, "total": total, "active_frames": active_total,
                "elapsed_s": round(time.time() - t0, 1), "out": OUT})
    print("DONE frames=%d active=%d elapsed=%.0fs -> %s" % (done, active_total, time.time() - t0, OUT), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
