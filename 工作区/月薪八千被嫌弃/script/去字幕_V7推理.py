# -*- coding: utf-8 -*-
# 去字幕 V7 共用 STTN-det 推理核心（CUDA 强制；低分辨率模型掩码阈值放宽+膨胀，禁止丢点）
import os
import sys
import cv2
import numpy as np
import torch

sys.path.insert(0, r"D:\Code\temp\narr_v1\sttn_test")

W, H, FPS = 1080, 1920, 25
WIN_Y0, SPLIT_H = 1260, 300
MW, MH = 432, 240
STRIDE, REF_LEN = 5, 10
K3 = np.ones((3, 3), np.uint8)


def require_cuda():
    if not torch.cuda.is_available():
        raise SystemExit("CUDA 不可用，禁止回退 CPU，退出(exit=2)")
    x = torch.ones(16, 16, device="cuda")
    _ = float((x @ x).sum().item())
    torch.cuda.synchronize()
    print("GPU_OK device=cuda name=%s" % torch.cuda.get_device_name(0), flush=True)


def load_model(weights):
    if not os.path.exists(weights):
        raise SystemExit("STTN 权重不存在: " + weights)
    from network_sttn import InpaintGenerator
    model = InpaintGenerator().to("cuda")
    model.load_state_dict(torch.load(weights, map_location="cuda")["netG"])
    model.eval()
    return model


def det_chunk(model, frames, masks):
    """frames: list[BGR HxW]; masks: list[uint8 HxW 0/255]。返回低分辨率干净候选 comps（RGB uint8）。
    低分辨率 mask 阈值 6/255 + 3x3 膨胀 1 次（防细笔画/小碎片缩放后丢点），合成时仍以高分辨率 masks 控 alpha。"""
    n = len(frames)
    crops, lb = [], []
    for fr, m in zip(frames, masks):
        crops.append(cv2.cvtColor(cv2.resize(fr[WIN_Y0:WIN_Y0 + SPLIT_H], (MW, MH)), cv2.COLOR_BGR2RGB))
        lm = cv2.resize(m[WIN_Y0:WIN_Y0 + SPLIT_H], (MW, MH), interpolation=cv2.INTER_AREA)
        b = (lm > 6).astype(np.uint8)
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
                if comps[idx] is None:
                    comps[idx] = img
                else:
                    comps[idx] = (comps[idx].astype(np.float32) * 0.5 + img.astype(np.float32) * 0.5).astype(np.uint8)
    return comps


def apply_inpaint(fr, comp, mask):
    """把低分辨率候选 comp 按高分辨率 mask（高斯 1.2 柔边）合成回原帧；mask 全 0 返回原帧。"""
    mfull = mask[WIN_Y0:WIN_Y0 + SPLIT_H]
    if not mfull.any():
        return fr
    alpha = cv2.GaussianBlur((mfull > 0).astype(np.float32), (0, 0), 1.2)
    cbgr = cv2.cvtColor(cv2.resize(comp, (W, SPLIT_H)), cv2.COLOR_RGB2BGR)
    out = fr.copy()
    win = out[WIN_Y0:WIN_Y0 + SPLIT_H].astype(np.float32)
    out[WIN_Y0:WIN_Y0 + SPLIT_H] = (win * (1 - alpha[:, :, None]) + cbgr.astype(np.float32) * alpha[:, :, None]).astype(np.uint8)
    return out
