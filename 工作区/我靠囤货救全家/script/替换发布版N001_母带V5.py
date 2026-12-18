# -*- coding: utf-8 -*-
# 发布版去字幕母带 V5（2026-12-18）：用户反馈片头 N001 原字幕「这一世我投胎成了」被 STTN 抹成灰白残影可见。
# 根治方案：N001 源镜由 ep01 f543–591（婴儿米色床品，STTN 残留明显）换为 ep13 f930–978（贝贝叼棒棒糖近景，深背景 STTN 干净），
#   48 帧同长；本脚本把 中间产物\N001_去字幕_ep13_930-978.mp4 替换进 发布版_去字幕_视频_V4.mp4 的 out 0..47 帧，
#   其余 3765 帧原样；NVENC p4 cq19 帧精确重编整条母带 → 发布版_去字幕_视频_V5.mp4（3813 帧 / 24fps / 158.875s）。
# 用法: python script\替换发布版N001_母带V5.py --base 中间产物\发布版_去字幕_视频_V4.mp4 --seg 中间产物\N001_去字幕_ep13_930-978.mp4 --out 中间产物\发布版_去字幕_视频_V5.mp4
import argparse
import os
import subprocess
import sys

import cv2

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FPS = 24
W, H = 1080, 1920
TOTAL_FRAMES = 3813
N001_FRAMES = 48


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=os.path.join(ROOT, "中间产物", "发布版_去字幕_视频_V4.mp4"))
    ap.add_argument("--seg", default=os.path.join(ROOT, "中间产物", "N001_去字幕_ep13_930-978.mp4"))
    ap.add_argument("--out", default=os.path.join(ROOT, "中间产物", "发布版_去字幕_视频_V5.mp4"))
    args = ap.parse_args()
    if os.path.exists(args.out):
        raise SystemExit("输出已存在，拒绝覆盖（母带版本化）: " + args.out)
    cap_seg = cv2.VideoCapture(args.seg)
    seg_frames = []
    while True:
        ok, fr = cap_seg.read()
        if not ok:
            break
        if fr.shape[0] != H or fr.shape[1] != W:
            raise SystemExit("N001 段分辨率异常: %s" % (fr.shape,))
        seg_frames.append(fr)
    cap_seg.release()
    if len(seg_frames) != N001_FRAMES:
        raise SystemExit("N001 段帧数 %d != %d" % (len(seg_frames), N001_FRAMES))
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "%dx%d" % (W, H),
           "-r", str(FPS), "-i", "-", "-an",
           "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "19", "-pix_fmt", "yuv420p", "-r", str(FPS), args.out]
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    cap = cv2.VideoCapture(args.base)
    n = 0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        if n < N001_FRAMES:
            out_fr = seg_frames[n]
        else:
            out_fr = fr
        enc.stdin.write(out_fr.tobytes())
        n += 1
    cap.release()
    enc.stdin.close()
    rc = enc.wait()
    print("frames_read=%d (expected %d) ffmpeg_rc=%d -> %s" % (n, TOTAL_FRAMES, rc, args.out), flush=True)
    if n != TOTAL_FRAMES or rc != 0:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
