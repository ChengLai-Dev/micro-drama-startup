# -*- coding: utf-8 -*-
# 去字幕 V7 小样强制闸门：硬样本各取 13–19 帧（含上下文）在 CUDA 上跑 STTN-det，保存 源图/结果 字幕带对比图
# 输出目录 中间产物\去字幕V7小样\，结果写 小样验收.json（人工看图后在主 Agent 巡检时确认 PASS 才开全片）
import json
import os
import sys
import time
import cv2
import numpy as np
import torch

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, r"D:\Code\temp\narr_v1\sttn_test")
from 去字幕_掩码V5 import glyph_mask_v5, BAND_Y0, BAND_Y1, W, H
from 去字幕_V7推理 import require_cuda, load_model, det_chunk, apply_inpaint

ROOT = os.path.dirname(HERE)
WEIGHTS = r"D:\Code\temp\vsr_src\backend\models\sttn-det\sttn.pth"
OUT_DIR = os.path.join(ROOT, "中间产物", "去字幕V7小样")

# (id, ep, 中心源帧, 窗口起, 窗口止(excl), 说明)
SAMPLES = [
    ("S01_ep01_f1391_白衬衫细笔画", 1, 1391, 1385, 1398),
    ("S02_ep01_f1455_米色衣服", 1, 1455, 1449, 1462),
    ("S03_ep02_f541_亮墙", 2, 541, 535, 548),
    ("S04_ep02_f1062_N007白气泡", 2, 1062, 1056, 1069),
    ("S05_ep10_f2188_你的答案", 10, 2188, 2182, 2195),
    ("S06_ep12_f1418_三票不合格", 12, 1418, 1412, 1425),
    ("S07_ep22_f1210_北总", 22, 1210, 1204, 1217),
    ("S08_ep22_f1360_白裙粘连了", 22, 1360, 1354, 1367),
    ("S09_ep14_f1390_这位小姐", 14, 1390, 1384, 1397),
    ("S10_ep20_f1518_白裙场面", 20, 1518, 1511, 1534),
]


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


def main():
    t0 = time.time()
    require_cuda()
    model = load_model(WEIGHTS)
    os.makedirs(OUT_DIR, exist_ok=True)
    results = []
    caps = {}
    for sid, ep, cf, a, b in SAMPLES:
        if ep not in caps:
            caps[ep] = cv2.VideoCapture(os.path.join(ROOT, "原片", "第%d集.mp4" % ep))
        cap = caps[ep]
        cap.set(cv2.CAP_PROP_POS_FRAMES, a)
        frames = []
        for _ in range(b - a):
            ok, fr = cap.read()
            if not ok:
                raise SystemExit("decode fail %s" % sid)
            frames.append(fr)
        masks = [glyph_mask_v5(fr) for fr in frames]
        active = [i for i, m in enumerate(masks) if m.any()]
        t1 = time.time()
        comps = None
        if active:
            comps = det_chunk(model, frames, masks)
        outs = []
        for i in range(len(frames)):
            outs.append(apply_inpaint(frames[i], comps[i], masks[i]) if comps is not None and masks[i].any() else frames[i])
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        # 保存对比：中心帧 ±1 等，带源图与结果；上下拼接并加分隔线
        ci = cf - a
        picks = sorted(set([max(0, ci - 1), ci, min(len(frames) - 1, ci + 1)]))
        img_paths = []
        for i in picks:
            src = frames[i][BAND_Y0:BAND_Y1]
            out = outs[i][BAND_Y0:BAND_Y1]
            sep = np.full((6, W, 3), (0, 0, 255), dtype=np.uint8)
            vis = np.vstack([src, sep, out])
            p = os.path.join(OUT_DIR, "%s_f%d_band_上源下V7.png" % (sid, a + i))
            imwrite(p, vis)
            img_paths.append(os.path.relpath(p, ROOT))
        # 全帧（中心帧）落盘便于看整体
        fp = os.path.join(OUT_DIR, "%s_f%d_full.jpg" % (sid, cf))
        imwrite(fp, outs[ci])
        # 数值：无字幕帧必须与源逐像素相同；有字幕帧统计 mask 区内外变化
        same_nosub = all(np.array_equal(frames[i], outs[i]) for i in range(len(frames)) if not masks[i].any())
        # 残影粗检：结果帧在 原白芯种子(高亮低饱和,字幕行内) 的残白比例（白底会高，仅作提示，最终看目视）
        info = {"id": sid, "ep": ep, "center_src_frame": cf, "window": [a, b], "frames": len(frames),
                "active_frames": len(active), "no_sub_frames_identical": bool(same_nosub),
                "mask_px_center": int((masks[ci] > 0).sum()),
                "images": img_paths, "full_image": os.path.relpath(fp, ROOT),
                "elapsed_s": round(time.time() - t1, 1)}
        results.append(info)
        print("[sample] %s ep%d f%d active=%d/%d mask_px=%d nosub_identical=%s %.1fs" % (
            sid, ep, cf, len(active), len(frames), info["mask_px_center"], same_nosub, info["elapsed_s"]), flush=True)
    for c in caps.values():
        c.release()
    rep = {"stage": "sample_test_done_pending_visual_confirmation", "weights": WEIGHTS,
           "mask": "去字幕_掩码V5.py v5.2", "elapsed_s": round(time.time() - t0, 1), "samples": results}
    json.dump(rep, open(os.path.join(OUT_DIR, "小样_原始结果.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("DONE samples=%d elapsed=%.1fs" % (len(results), time.time() - t0), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
