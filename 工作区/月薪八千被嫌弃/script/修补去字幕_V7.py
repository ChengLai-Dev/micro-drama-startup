# -*- coding: utf-8 -*-
# V7 母带补丁（基于首轮主输出 发布版_去字幕_视频_V7_prepatch.mp4 一次性重封装，替换 4 帧）：
#  1) out 3022  ← 源 ep09 f2515：镜头44→45 切点首帧叠着上一镜字幕「怎么是你」，行包围盒过窄+跨镜上下文→鬼影；单帧宽掩码 STTN 重建。
#  2) out 5414/5415/5416 ← 源 ep20 f1561/1562/1563：亮底白裙上「我来拿下」尾3帧，多帧 STTN 预测残影（高频相关系数 0.45/0.78/0.83）；单帧宽掩码 STTN 重建。
# 首轮输出已备份为 发布版_去字幕_视频_V7_prepatch.mp4；新输出仍写 发布版_去字幕_视频_V7.mp4（NVENC cq19，6887 帧校验）。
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

from 去字幕_掩码V5 import _band_info, BAND_Y0, BAND_Y1, W, H, K15, K19
from 去字幕_V7推理 import require_cuda, load_model, det_chunk, apply_inpaint

ROOT = os.path.dirname(HERE)
WEIGHTS = r"D:\Code\temp\vsr_src\backend\models\sttn-det\sttn.pth"
V7 = os.path.join(ROOT, "中间产物", "发布版_去字幕_视频_V7.mp4")
V7_BASE = os.path.join(ROOT, "中间产物", "发布版_去字幕_视频_V7_prepatch.mp4")
V7_TMP = os.path.join(ROOT, "中间产物", "发布版_去字幕_视频_V7_patched.mp4")
OUT_DIR = os.path.join(ROOT, "中间产物", "去字幕V7小样")
# (out_frame, ep, src_frame, rect_x0, rect_x1, 说明)
PATCHES = [
    (3022, 9, 2515, 376, 716, "O007 切点首帧 怎么是你(白底)"),
    (5414, 20, 1561, 370, 712, "O011 亮底尾帧 我来拿下"),
    (5415, 20, 1562, 370, 712, "O011 亮底尾帧 我来拿下"),
    (5416, 20, 1563, 370, 712, "O011 亮底尾帧 我来拿下"),
]


def wide_mask(fr, x0, x1):
    mn, mx = _band_info(fr)
    white_loose = (mn > 205) & ((mx - mn) < 70)
    dark = (mn < 95).astype(np.uint8)
    near_dark = cv2.dilate(dark, K19) > 0
    rect = np.zeros((BAND_Y1 - BAND_Y0, W), dtype=bool)
    rect[1350 - BAND_Y0:1443 - BAND_Y0, x0:x1] = True
    seed = white_loose & near_dark & rect
    d = cv2.dilate(seed.astype(np.uint8) * 255, K15, iterations=2)
    m = np.zeros((H, W), dtype=np.uint8)
    m[BAND_Y0:BAND_Y1] = d
    return m


def imwrite(p, img):
    ext = os.path.splitext(p)[1].lower()
    if ext == ".png":
        ok, buf = cv2.imencode(".png", img)
    else:
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 93])
    if not ok:
        raise SystemExit("imencode fail " + p)
    with open(p, "wb") as f:
        f.write(buf.tobytes())


def resid_corr(fs, out, m):
    mm = m[BAND_Y0:BAND_Y1]
    inner = cv2.erode((mm > 0).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    gs = cv2.cvtColor(fs[BAND_Y0:BAND_Y1], cv2.COLOR_BGR2GRAY).astype(np.float32)
    go = cv2.cvtColor(out[BAND_Y0:BAND_Y1], cv2.COLOR_BGR2GRAY).astype(np.float32)
    hs = gs - cv2.GaussianBlur(gs, (0, 0), 12)
    ho = go - cv2.GaussianBlur(go, (0, 0), 12)
    a, b = hs[inner], ho[inner]
    return round(float((a * b).sum() / np.sqrt((a * a).sum() * (b * b).sum() + 1e-9)), 4)


def main():
    t0 = time.time()
    if not os.path.exists(V7_BASE):
        raise SystemExit("首轮主输出备份不存在: " + V7_BASE)
    require_cuda()
    probe = os.path.join(ROOT, "中间产物", "_nvenc_probe.mp4")
    r = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:s=1080x1920:r=25:d=0.2",
                        "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "19", "-pix_fmt", "yuv420p", "-y", probe],
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise SystemExit("NVENC 不可用，禁止回退 x264: " + r.stderr[:200])
    model = load_model(WEIGHTS)
    fixed, recs = {}, []
    cap_base = cv2.VideoCapture(V7_BASE)
    caps_src = {}
    for of, ep, srcf, x0, x1, note in PATCHES:
        if ep not in caps_src:
            caps_src[ep] = cv2.VideoCapture(os.path.join(ROOT, "原片", "第%d集.mp4" % ep))
        cs = caps_src[ep]
        cs.set(cv2.CAP_PROP_POS_FRAMES, srcf)
        ok, fs = cs.read()
        if not ok:
            raise SystemExit("decode source fail ep%d f%d" % (ep, srcf))
        m = wide_mask(fs, x0, x1)
        comps = det_chunk(model, [fs], [m])
        out = apply_inpaint(fs, comps[0], m)
        torch.cuda.empty_cache()
        fixed[of] = out
        corr_after = resid_corr(fs, out, m)
        cap_base.set(cv2.CAP_PROP_POS_FRAMES, of)
        ok, old7 = cap_base.read()
        if not ok:
            raise SystemExit("decode base V7 out %d fail" % of)
        corr_old = round(float(np.corrcoef(fs[BAND_Y0:BAND_Y1].astype(np.float32).ravel(),
                                           old7[BAND_Y0:BAND_Y1].astype(np.float32).ravel())[0, 1]), 4) if False else None
        # 对比图：源 / 旧V7 / 修补（2x 放大 x360..730,y1340..1455）
        def zoom(img):
            c = img[1340:1455, 360:730]
            return cv2.resize(c, (c.shape[1] * 2, c.shape[0] * 2), interpolation=cv2.INTER_NEAREST)
        sep = np.full((6, zoom(fs).shape[1], 3), (0, 0, 255), dtype=np.uint8)
        imwrite(os.path.join(OUT_DIR, "patch_out%d_ep%02d_f%d_修复对比_上源中旧V7下修复.png" % (of, ep, srcf)),
                np.vstack([zoom(fs), sep, zoom(old7), sep, zoom(out)]))
        imwrite(os.path.join(OUT_DIR, "patch_out%d_ep%02d_f%d_修复三行带.jpg" % (of, ep, srcf)),
                np.vstack([fs[1320:1500], np.full((5, W, 3), (0, 0, 255), dtype=np.uint8),
                           old7[1320:1500], np.full((5, W, 3), (0, 0, 255), dtype=np.uint8), out[1320:1500]]))
        recs.append({"out": of, "ep": ep, "src": srcf, "note": note, "rect_x": [x0, x1], "mask_px": int((m > 0).sum()),
                     "resid_corr_after": corr_after})
        print("fixed out=%d ep%d f%d mask_px=%d corr_after=%.4f" % (of, ep, srcf, int((m > 0).sum()), corr_after), flush=True)
    cap_base.release()
    for c in caps_src.values():
        c.release()
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "%dx%d" % (W, H), "-r", "25",
           "-i", "-", "-an", "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "19", "-pix_fmt", "yuv420p", "-r", "25", V7_TMP]
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    cap = cv2.VideoCapture(V7_BASE)
    n = 0
    while True:
        okr, fr = cap.read()
        if not okr:
            break
        if n in fixed:
            fr = fixed[n]
        enc.stdin.write(fr.tobytes())
        n += 1
        if n % 2000 == 0:
            print("reencode %d elapsed=%.0fs" % (n, time.time() - t0), flush=True)
    cap.release()
    enc.stdin.close()
    rc = enc.wait()
    if rc != 0:
        raise SystemExit("nvenc patch encode fail rc=%d" % rc)
    if n != 6887:
        raise SystemExit("frame count mismatch %d" % n)
    pr = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames", "-show_entries",
                         "stream=nb_read_frames,width,height,r_frame_rate,pix_fmt", "-of", "json", V7_TMP],
                        capture_output=True, text=True)
    st = json.loads(pr.stdout)["streams"][0]
    if int(st["nb_read_frames"]) != 6887 or int(st["width"]) != 1080 or int(st["height"]) != 1920:
        raise SystemExit("patched probe fail " + json.dumps(st))
    os.replace(V7_TMP, V7)
    json.dump({"base": os.path.relpath(V7_BASE, ROOT), "method": "single-frame wide-mask STTN (CUDA) per frame + NVENC cq19 re-mux",
               "patches": recs, "frames": n, "probe": st, "elapsed_s": round(time.time() - t0, 1)},
              open(os.path.join(ROOT, "中间产物", "修补去字幕_V7记录.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("PATCH_DONE patches=%d frames=%d elapsed=%.1fs" % (len(recs), n, time.time() - t0), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
