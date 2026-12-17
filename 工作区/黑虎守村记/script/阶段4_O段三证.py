# -*- coding: utf-8 -*-
# 阶段4 O 段三证数据表：对 EDL 草稿每个 O 段，输出候选窗内逐帧
#   字幕带白芯像素数（烧录字幕亮/落帧）、50ms RMS(dB)（起音/气口谷底）
# 用法: python script\阶段4_O段三证.py
# 输出: 中间产物\O段三证数据\O0NN.json 和各段 markdown 摘要
import json
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FPS = 30
W_S, H_S = 270, 480
SUB_Y0, SUB_Y1 = 328, 352          # 270x480 下的烧录字幕带（分析\字幕带标定.json 换算）
WHITE_MIN = 225
SUB_PX_TH = 25
PAD_S = 3.0                        # 候选前后各扩 3 秒
TMP = r"D:\Code\temp\hhsc_ocert"


def load_json(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def decode_range(src, st, en, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    for f in os.listdir(out_dir):
        os.remove(os.path.join(out_dir, f))
    cmd = ["ffmpeg", "-v", "error", "-i", src,
           "-vf", "select='between(n\\,%d\\,%d)',scale=%d:%d" % (st, en - 1, W_S, H_S),
           "-vsync", "0", "-q:v", "3", "-y", os.path.join(out_dir, "c%05d.jpg")]
    subprocess.run(cmd, check=True)


def main():
    edl = load_json(os.path.join(ROOT, "中间产物", "EDL_草稿.json"))
    out_dir = os.path.join(ROOT, "中间产物", "O段三证数据")
    os.makedirs(out_dir, exist_ok=True)
    summary = []
    for sg in [s for s in edl["segments"] if s["type"] == "O"]:
        ep = sg["source"]["ep"]
        st0 = max(0, sg["source"]["start_frame"] - int(PAD_S * FPS))
        en0 = sg["source"]["end_frame_excl"] + int(PAD_S * FPS)
        src = os.path.join(ROOT, "原片", "第%d集.mp4" % ep)
        frames_dir = os.path.join(TMP, sg["id"])
        decode_range(src, st0, en0, frames_dir)
        feat = load_json(os.path.join(ROOT, "索引", "音画特征", "ep%02d.json" % ep))
        rms50 = feat["rms50_db"]
        rows = []
        files = sorted(os.listdir(frames_dir))
        for k, f in enumerate(files):
            n = st0 + k
            a = np.asarray(Image.open(os.path.join(frames_dir, f)).convert("RGB"))
            band = a[SUB_Y0:SUB_Y1, :, :]
            white = (band.min(axis=2) > WHITE_MIN)
            px = int(white.sum())
            t = n / FPS
            w0 = int(t / 0.05)
            rms = rms50[w0] if 0 <= w0 < len(rms50) else None
            rows.append({"frame": n, "t": round(t, 3), "sub_px": px,
                         "sub_on": px >= SUB_PX_TH, "rms_db": rms})
        data = {"id": sg["id"], "ep": ep, "asr_span": [sg["source"]["start_frame"], sg["source"]["end_frame_excl"]],
                "asr_text": sg["asr_text"], "quote": sg["quote"], "rows": rows}
        with open(os.path.join(out_dir, "%s.json" % sg["id"]), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        # 摘要：字幕亮/落段与 RMS 谷底
        sub_on = [r["frame"] for r in rows if r["sub_on"]]
        ones = []
        if sub_on:
            run = [sub_on[0], sub_on[0]]
            for n in sub_on[1:]:
                if n == run[1] + 1:
                    run[1] = n
                else:
                    ones.append(tuple(run))
                    run = [n, n]
            ones.append(tuple(run))
        valleys = [r for i, r in enumerate(rows)
                   if 1 <= i < len(rows) - 1 and r["rms_db"] is not None
                   and r["rms_db"] < -24 and r["rms_db"] <= rows[i - 1]["rms_db"] and r["rms_db"] <= rows[i + 1]["rms_db"]]
        summary.append({
            "id": sg["id"], "ep": ep, "asr_text": sg["asr_text"], "quote": sg["quote"],
            "asr_span_frames": [sg["source"]["start_frame"], sg["source"]["end_frame_excl"]],
            "asr_span_s": [round(sg["source"]["start_frame"] / FPS, 2), round(sg["source"]["end_frame_excl"] / FPS, 2)],
            "sub_on_runs": ones,
            "valley_frames": [v["frame"] for v in valleys[:40]],
        })
        print("%s ep%02d asr=%.2f-%.2fs sub_runs=%s" % (
            sg["id"], ep, sg["source"]["start_frame"] / FPS, sg["source"]["end_frame_excl"] / FPS, ones), flush=True)
    with open(os.path.join(out_dir, "_摘要.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print("DONE ->", out_dir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
