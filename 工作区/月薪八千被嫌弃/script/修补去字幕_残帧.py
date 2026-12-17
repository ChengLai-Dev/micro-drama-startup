# -*- coding: utf-8 -*-
# 修补发布版去字幕母带的 3 个残字幕段（N012 ep02 539-575 / N026 ep10 2161-2247 / O009 ep12 1313-1508）
# 仅对这些已确认无白评论气泡的镜头用宽掩码(整带白芯15x15x2) STTN-det 重跑去字幕后，替换干净母带对应帧并 NVENC 重封装。
import json, os, subprocess, sys, time
sys.path.insert(0, r"D:\Code\temp\narr_v1\sttn_test")
import cv2, numpy as np, torch
from network_sttn import InpaintGenerator

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEIGHTS = r"D:\Code\temp\vsr_src\backend\models\sttn-det\sttn.pth"
W, H, FPS = 1080, 1920, 25
WIN_Y0, SPLIT_H = 1260, 300
MW, MH = 432, 240
STRIDE, REF_LEN = 5, 10
BAND_Y0, BAND_Y1 = 1320, 1500
CHUNK = 80
K15 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
PATCH_IDS = ["N012", "N026", "O009"]

def broad_mask(fr):
    r = fr[BAND_Y0:BAND_Y1].astype(np.int16)
    core = ((r.min(axis=2) > 180) & ((r.max(axis=2) - r.min(axis=2)) < 45)).astype(np.uint8) * 255
    m = np.zeros((H, W), dtype=np.uint8)
    if core.any():
        m[BAND_Y0:BAND_Y1] = cv2.dilate(core, K15, iterations=2)
    return m

def main():
    t0 = time.time()
    if not torch.cuda.is_available():
        raise SystemExit("CUDA unavailable")
    x = torch.ones(16, 16, device="cuda"); _ = float((x @ x).sum().item()); torch.cuda.synchronize()
    print("GPU_OK", torch.cuda.get_device_name(0), flush=True)
    edl = json.load(open(os.path.join(ROOT, "中间产物", "EDL_决策.json"), encoding="utf-8"))
    task = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:s=1080x1920:r=25:d=0.2",
                           "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "19", "-pix_fmt", "yuv420p",
                           "-y", os.path.join(ROOT, "中间产物", "_nvenc_probe.mp4")], capture_output=True)
    if task.returncode != 0:
        raise SystemExit("NVENC unavailable")
    model = InpaintGenerator().to("cuda")
    model.load_state_dict(torch.load(WEIGHTS, map_location="cuda")["netG"])
    model.eval()

    def det_chunk(frames):
        n = len(frames)
        crops, masks = [], []
        for fr in frames:
            crops.append(cv2.cvtColor(cv2.resize(fr[WIN_Y0:WIN_Y0 + SPLIT_H], (MW, MH)), cv2.COLOR_BGR2RGB))
            masks.append(cv2.resize(broad_mask(fr)[WIN_Y0:WIN_Y0 + SPLIT_H], (MW, MH)))
        arr = np.stack(crops, axis=0).astype(np.float32) / 255.0
        feats = torch.from_numpy(np.transpose(arr, (0, 3, 1, 2))).contiguous() * 2 - 1
        mt = torch.from_numpy(np.stack(masks, axis=0).astype(np.float32) / 255.0).unsqueeze(1).contiguous()
        mt = (mt > 0.05).float().to("cuda")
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
                pred = torch.tanh(model.decoder(pred_feat[:len(neigh)]))
                pred = ((pred + 1) / 2).cpu().permute(0, 2, 3, 1).numpy() * 255
                for k, idx in enumerate(neigh):
                    img = pred[k].astype(np.uint8)
                    bm = masks[idx] > 127
                    img = img * bm[:, :, None] + crops[idx] * (1 - bm[:, :, None])
                    comps[idx] = img.astype(np.uint8) if comps[idx] is None else (comps[idx].astype(np.float32) * 0.5 + img.astype(np.float32) * 0.5).astype(np.uint8)
        return comps

    patch = {}
    for s in edl["segments"]:
        if s["id"] not in PATCH_IDS:
            continue
        ep = int(s["source"]["ep"]); S = int(s["source"]["start_frame"]); F = int(s["frames"])
        cap = cv2.VideoCapture(os.path.join(ROOT, "原片", "第%d集.mp4" % ep)); cap.set(cv2.CAP_PROP_POS_FRAMES, S)
        frames = [cap.read()[1] for _ in range(F)]; cap.release()
        outs = []
        for cs in range(0, len(frames), CHUNK):
            part = frames[cs:cs + CHUNK]
            masks = [broad_mask(fr) for fr in part]
            comps = det_chunk(part)
            for k, fr in enumerate(part):
                mfull = masks[k][WIN_Y0:WIN_Y0 + SPLIT_H]
                if not mfull.any():
                    outs.append(fr); continue
                alpha = cv2.GaussianBlur((mfull > 0).astype(np.float32), (0, 0), 1.2)
                cbgr = cv2.cvtColor(cv2.resize(comps[k], (W, SPLIT_H)), cv2.COLOR_RGB2BGR)
                out = fr.copy(); win = out[WIN_Y0:WIN_Y0 + SPLIT_H].astype(np.float32)
                out[WIN_Y0:WIN_Y0 + SPLIT_H] = (win * (1 - alpha[:, :, None]) + cbgr.astype(np.float32) * alpha[:, :, None]).astype(np.uint8)
                outs.append(out)
            torch.cuda.empty_cache()
        for k, fr in enumerate(outs):
            patch[int(s["out_start_frame"]) + k] = fr
        print("patched seg", s["id"], ep, S, F, "elapsed", round(time.time() - t0, 1), flush=True)
    src_clean = os.path.join(ROOT, "中间产物", "发布版_去字幕_视频.mp4")
    tmp_out = os.path.join(ROOT, "中间产物", "发布版_去字幕_视频_patch.mp4")
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "%dx%d" % (W, H), "-r", "25",
           "-i", "-", "-an", "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "19", "-pix_fmt", "yuv420p", "-r", "25", tmp_out]
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    cap = cv2.VideoCapture(src_clean)
    n = 0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        if n in patch:
            fr = patch[n]
        enc.stdin.write(fr.tobytes()); n += 1
    cap.release(); enc.stdin.close(); rc = enc.wait()
    if rc != 0:
        raise SystemExit("encode fail rc=%d" % rc)
    print("rewrote clean frames", n, "patched", len(patch), flush=True)
    if n != edl["total_frames"]:
        raise SystemExit("frame count mismatch %d" % n)
    os.replace(src_clean, os.path.join(ROOT, "中间产物", "发布版_去字幕_视频_before_patch.mp4"))
    os.replace(tmp_out, src_clean)
    print("DONE", round(time.time() - t0, 1), "s", flush=True)
    return 0

if __name__ == "__main__":
    sys.exit(main())
