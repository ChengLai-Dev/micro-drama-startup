# -*- coding: utf-8 -*-
# 阶段8 渲染发布版无字幕底片（EDL 单 pass 帧精确，归一 1920x1080，no ASS，no audio，NVENC p4 cq19）
# 用法: python script\阶段8_渲染无字幕底片.py [--out 中间产物\发布版_底片_无字幕_V5.mp4]
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = os.path.join(ROOT, "中间产物")
FPS = 30


def main():
    args = sys.argv[1:]
    out = os.path.join(ROOT, args[args.index("--out") + 1] if "--out" in args else os.path.join("中间产物", "发布版_底片_无字幕_V5.mp4"))
    edl = json.load(open(os.path.join(TMP, "EDL_决策.json"), encoding="utf-8"))
    segs = edl["segments"]
    cmd = ["ffmpeg", "-v", "error", "-stats", "-y"]
    fg = []
    for idx, sg in enumerate(segs):
        ep = sg["source"]["ep"]
        src = os.path.join(ROOT, "原片", "第%d集.mp4" % ep)
        S = sg["source"]["start_frame"]
        L = sg["frames"]
        pre = min(3, S)
        ss = 0.0 if S == pre else max(0.0, (S - pre) / FPS - 0.002)
        cmd += ["-ss", "%.4f" % ss, "-i", src]
        fg.append("[%d:v]trim=start_frame=%d:end_frame=%d,setpts=PTS-STARTPTS,"
                  "scale=1920:1080:force_original_aspect_ratio=decrease,"
                  "pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1[v%d]" % (idx, pre, pre + L, idx))
    concat_in = "".join("[v%d]" % i for i in range(len(segs)))
    fg.append("%sconcat=n=%d:v=1:a=0[vout]" % (concat_in, len(segs)))
    cmd += ["-filter_complex", ";".join(fg), "-map", "[vout]", "-an",
            "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "19", "-pix_fmt", "yuv420p",
            "-r", "30", "-t", "%.4f" % (edl["total_frames"] / FPS), "-movflags", "+faststart", out]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise SystemExit("render clean master failed: " + r.stderr[:800])
    print("CLEAN MASTER ->", out, "frames=", edl["total_frames"], "dur=%.2f" % (edl["total_frames"] / FPS))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
