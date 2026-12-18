# -*- coding: utf-8 -*-
# 重提取镜头中帧（分批 select，避免命令行过长）
import os
import json
import subprocess
import importlib.util

spec = importlib.util.spec_from_file_location("p1c", r"script\阶段1_抽帧与接触表.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
os.makedirs(m.SHEET_DIR, exist_ok=True)
B = 25
for ep in m.discover_eps():
    src = os.path.join(m.SRC_DIR, "第%d集.mp4" % ep)
    with open(os.path.join(m.SHOT_DIR, "ep%02d.json" % ep), encoding="utf-8") as f:
        table = json.load(f)
    out_dir = os.path.join(m.SHOTMID_DIR, "ep%02d" % ep)
    os.makedirs(out_dir, exist_ok=True)
    mids = [s["start_frame"] + max(0, (s["len_frames"] - 1) // 2) for s in table["shots"]]
    idx = 0
    while idx < len(mids):
        chunk = mids[idx:idx + B]
        expr = "+".join("eq(n\\,%d)" % x for x in chunk)
        cmd = ["ffmpeg", "-v", "error", "-i", src,
               "-vf", "select='%s',scale=540:960" % expr, "-vsync", "0", "-q:v", "4",
               "-y", os.path.join(out_dir, "_b%03d_%%03d.jpg" % idx)]
        subprocess.run(cmd, check=True)
        idx += B
    for i in range(len(mids)):
        batch = (i // B) * B
        j = i % B + 1
        sp = os.path.join(out_dir, "_b%03d_%03d.jpg" % (batch, j))
        dp = os.path.join(out_dir, "shot%03d.jpg" % (i + 1))
        if os.path.exists(sp):
            os.replace(sp, dp)
    open(os.path.join(out_dir, "_done"), "w").close()
    m.build_shot_sheet(ep, out_dir, table)
    print("ep%02d shots=%d done" % (ep, table["shot_count"]), flush=True)
