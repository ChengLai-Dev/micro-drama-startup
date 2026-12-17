# -*- coding: utf-8 -*-
# 阶段8 去原片烧录字幕：STTN-det 宽掩码 15×15×2 + 固定窗口覆盖字幕带（本剧 25fps / 1080×1920 / 字幕白芯 y1363–1428）
# 用法: python script\去字幕_STTNdet.py [--edl 中间产物\EDL_决策.json] [--out 中间产物\发布版_去字幕_视频.mp4]
# 口径（references/04,06）：只处理入选画面（按 EDL 顺剪源片）；逐镜头/分段窗口批跑；STTN 推理强制 CUDA（失败非零退出，禁止 CPU 回退）
# 中间母带编码走 NVENC（失败非零退出，禁止回退 x264）；掩码 15×15 膨胀 2 次（与模型掩码同宽），固定窗口 y1260..1560 覆盖字幕带。
import argparse
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, r"D:\Code\temp\narr_v1\sttn_test")
import cv2
import numpy as np
import torch
from network_sttn import InpaintGenerator

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT, "原片")
SHOT_JSON = os.path.join(ROOT, "索引", "镜头表.json")
WEIGHTS = r"D:\Code\temp\vsr_src\backend\models\sttn-det\sttn.pth"
W, H, FPS = 1080, 1920, 25
WIN_Y0, SPLIT_H = 1260, 300   # 固定窗口 y1260..1560，覆盖原字幕带 y1363–1428
MW, MH = 432, 240             # 与已验证 STTN-det 配方一致
STRIDE, REF_LEN = 5, 10
BAND_Y0, BAND_Y1 = 1345, 1445  # 字幕字形带（本剧原字幕白芯 y1363–1428；不再整带扫白，避免误伤白评论气泡/白衣服）
CHUNK = 80
K15 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))


def require_cuda():
    if not torch.cuda.is_available():
        raise SystemExit("CUDA 不可用，禁止回退 CPU，退出(exit=2)")
    x = torch.ones(16, 16, device="cuda")
    _ = float((x @ x).sum().item())
    torch.cuda.synchronize()
    print("GPU_OK device=cuda name=%s" % torch.cuda.get_device_name(0), flush=True)


def glyph_mask(fr):
    """只认字幕字形行（连通域筛选：小字形为主，再收同字行内的全部笔画碎片），不认白评论气泡/白衣服等大块白色内容。
    v2.1：主字形（高≥35、宽≤135、非实心块）≥2 个才认定本帧有字幕；
    然后收进行包围盒（x±14,y±10）内全部小连通域（含氵/点/短横等碎片），避免只抹半截字留残影。
    无字形帧 mask=0 → 该帧原样保留，不参与 inpaint。"""
    band = fr[BAND_Y0:BAND_Y1].astype(np.int16)
    white = ((band.min(axis=2) > 225) & ((band.max(axis=2) - band.min(axis=2)) < 55)).astype(np.uint8)
    n, labels, stats, cent = cv2.connectedComponentsWithStats(white, 8)
    prim = []
    for i in range(1, n):
        x, y, ww, hh, area = [int(v) for v in stats[i]]
        if area < 30 or ww < 6 or ww > 135 or hh < 35 or hh > 82:
            continue
        if area / float(ww * hh) > 0.85:
            continue
        cy = float(cent[i][1]) + BAND_Y0
        if cy < 1358 or cy > 1436:
            continue
        prim.append(i)
    if len(prim) < 2:
        return np.zeros((H, W), dtype=np.uint8)
    xs0 = min(int(stats[i][0]) for i in prim)
    xs1 = max(int(stats[i][0] + stats[i][2]) for i in prim)
    ys0 = min(int(stats[i][1]) for i in prim)
    ys1 = max(int(stats[i][1] + stats[i][3]) for i in prim)
    keep = np.zeros_like(white)
    for i in range(1, n):
        x, y, ww, hh, area = [int(v) for v in stats[i]]
        if area < 3 or ww > 135 or hh > 90:
            continue
        if x + ww < xs0 - 14 or x > xs1 + 14 or y + hh < ys0 - 10 or y > ys1 + 10:
            continue
        if area / float(ww * hh) > 0.92:
            continue
        keep[labels == i] = 1
    m = np.zeros((H, W), dtype=np.uint8)
    m[BAND_Y0:BAND_Y1] = cv2.dilate(keep * 255, K15, iterations=2)
    return m


def check_nvenc():
    r = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:s=1080x1920:r=25:d=0.2",
                        "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "19", "-pix_fmt", "yuv420p",
                        "-y", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "中间产物", "_nvenc_probe.mp4")],
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise SystemExit("NVENC 不可用，禁止回退 x264，退出(exit=3): " + r.stderr[:300])


def build_tasks(edl, shot_tables):
    tasks = []
    for s in edl["segments"]:
        ep = int(s["source"]["ep"])
        seg_s, seg_e = int(s["source"]["start_frame"]), int(s["source"]["end_frame_excl"])
        shots = shot_tables["ep%02d" % ep]["shots"]
        cuts = [seg_s]
        for sh in shots:
            a, b = max(seg_s, int(sh["start_frame"])), min(seg_e, int(sh["end_frame_excl"]))
            if seg_s < sh["start_frame"] < seg_e:
                cuts.append(int(sh["start_frame"]))
        cuts.append(seg_e)
        cuts = sorted(set(cuts))
        for a, b in zip(cuts[:-1], cuts[1:]):
            if b > a:
                tasks.append({"seg": s["id"], "type": s["type"], "ep": ep, "s": a, "e": b})
    return tasks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--edl", default=os.path.join(ROOT, "中间产物", "EDL_决策.json"))
    ap.add_argument("--out", default=os.path.join(ROOT, "中间产物", "发布版_去字幕_视频.mp4"))
    ap.add_argument("--progress", default=os.path.join(ROOT, "中间产物", "进度_去字幕.json"))
    ap.add_argument("--part-i", type=int, default=0)
    ap.add_argument("--part-n", type=int, default=1)
    args = ap.parse_args()
    t0 = time.time()
    require_cuda()
    check_nvenc()
    if not os.path.exists(WEIGHTS):
        raise SystemExit("STTN 权重不存在: " + WEIGHTS)
    edl = json.load(open(args.edl, encoding="utf-8"))
    shot_tables = json.load(open(SHOT_JSON, encoding="utf-8"))
    tasks_all = build_tasks(edl, shot_tables)
    total_all = sum(t["e"] - t["s"] for t in tasks_all)
    if total_all != edl["total_frames"]:
        raise SystemExit("task frames != EDL total_frames")
    # 可选多进程分段：按连续任务块切 part，输出各自 mp4 后 concat（用于 2 进程并行提速）
    if args.part_n > 1:
        bounds = [0]
        accf = 0
        for k in range(1, args.part_n):
            cut = total_all * k // args.part_n
            acc2 = 0
            for ti, t in enumerate(tasks_all):
                acc2 += t["e"] - t["s"]
                if acc2 >= cut:
                    bounds.append(ti + 1)
                    break
        bounds.append(len(tasks_all))
        tasks = tasks_all[bounds[args.part_i]:bounds[args.part_i + 1]]
    else:
        tasks = tasks_all
    total_frames = sum(t["e"] - t["s"] for t in tasks)
    print("tasks=%d total_frames=%d (EDL %d) part %d/%d" % (len(tasks), total_frames, total_all, args.part_i + 1, args.part_n), flush=True)
    model = InpaintGenerator().to("cuda")
    model.load_state_dict(torch.load(WEIGHTS, map_location="cuda")["netG"])
    model.eval()

    def det_chunk(shot_frames):
        n = len(shot_frames)
        crops, masks = [], []
        for fr in shot_frames:
            crops.append(cv2.cvtColor(cv2.resize(fr[WIN_Y0:WIN_Y0 + SPLIT_H], (MW, MH)), cv2.COLOR_BGR2RGB))
            masks.append(cv2.resize(glyph_mask(fr)[WIN_Y0:WIN_Y0 + SPLIT_H], (MW, MH)))
        arr = np.stack(crops, axis=0).astype(np.float32) / 255.0
        feats = torch.from_numpy(np.transpose(arr, (0, 3, 1, 2))).contiguous() * 2 - 1
        mt = torch.from_numpy(np.stack(masks, axis=0).astype(np.float32) / 255.0).unsqueeze(1).contiguous()
        mt = (mt > 0.5).float().to("cuda")
        feats = feats.to("cuda")
        comps = [None] * n

        def ref_ids(neigh):
            return [i for i in range(0, n, REF_LEN) if i not in neigh]

        with torch.no_grad():
            enc = model.encoder((feats * (1 - mt)).view(n, 3, MH, MW))
            _, c_, fh, fw = enc.size()
            enc = enc.view(1, n, c_, fh, fw)
            for f in range(0, n, STRIDE):
                neigh = [i for i in range(max(0, f - STRIDE), min(n, f + STRIDE + 1))]
                refs = ref_ids(neigh)
                pred_feat = model.infer(enc[0, neigh + refs], mt[neigh + refs])
                pred_img = torch.tanh(model.decoder(pred_feat[:len(neigh)]))
                pred_img = ((pred_img + 1) / 2).cpu().permute(0, 2, 3, 1).numpy() * 255
                for k, idx in enumerate(neigh):
                    img = pred_img[k].astype(np.uint8)
                    bm = masks[idx] > 127
                    img = img * bm[:, :, None] + crops[idx] * (1 - bm[:, :, None])
                    if comps[idx] is None:
                        comps[idx] = img.astype(np.uint8)
                    else:
                        comps[idx] = (comps[idx].astype(np.float32) * 0.5 + img.astype(np.float32) * 0.5).astype(np.uint8)
        return comps

    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "%dx%d" % (W, H), "-r", str(FPS),
           "-i", "-", "-an", "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "19", "-pix_fmt", "yuv420p",
           "-r", str(FPS), args.out]
    enc_p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    done = 0
    prog_path = args.progress

    def write_prog(stage, extra=None):
        d = {"stage": stage, "done_frames": done, "total_frames": total_frames,
             "percent": round(done / total_frames * 100, 2), "elapsed_s": round(time.time() - t0, 1),
             "last_update": time.strftime("%Y-%m-%d %H:%M:%S")}
        if extra:
            d.update(extra)
        tmp = prog_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
        os.replace(tmp, prog_path)

    caps = {}
    write_prog("running")
    for ti, t in enumerate(tasks):
        ep = t["ep"]
        if ep not in caps:
            caps[ep] = cv2.VideoCapture(os.path.join(SRC_DIR, "第%d集.mp4" % ep))
        cap = caps[ep]
        cap.set(cv2.CAP_PROP_POS_FRAMES, t["s"])
        frames = []
        for _ in range(t["e"] - t["s"]):
            ok, fr = cap.read()
            if not ok:
                break
            frames.append(fr)
        if len(frames) != t["e"] - t["s"]:
            raise SystemExit("decode source fail %s ep%d %d-%d got %d" % (t["seg"], ep, t["s"], t["e"], len(frames)))
        # 只对真正有字幕字形的帧跑 STTN（前后各带3帧上下文），无字形帧原样保留 → 既保护白气泡/白衣服，又大幅省算力
        masks = [glyph_mask(fr) for fr in frames]
        active = [i for i, m in enumerate(masks) if m.any()]
        if active:
            groups = []
            for idx in active:
                a, b = max(0, idx - 3), min(len(frames), idx + 4)
                if groups and a <= groups[-1][1]:
                    groups[-1][1] = max(groups[-1][1], b)
                else:
                    groups.append([a, b])
            for a, b in groups:
                for cs in range(a, b, CHUNK):
                    ce = min(b, cs + CHUNK)
                    if not any(masks[j].any() for j in range(cs, ce)):
                        continue
                    part = frames[cs:ce]
                    comps = det_chunk(part)
                    for k in range(len(part)):
                        gi = cs + k
                        mfull = masks[gi][WIN_Y0:WIN_Y0 + SPLIT_H]
                        if not mfull.any():
                            continue
                        fr = frames[gi]
                        alpha = cv2.GaussianBlur((mfull > 0).astype(np.float32), (0, 0), 1.2)
                        cbgr = cv2.cvtColor(cv2.resize(comps[k], (W, SPLIT_H)), cv2.COLOR_RGB2BGR)
                        out = fr.copy()
                        win = out[WIN_Y0:WIN_Y0 + SPLIT_H].astype(np.float32)
                        out[WIN_Y0:WIN_Y0 + SPLIT_H] = (win * (1 - alpha[:, :, None]) + cbgr.astype(np.float32) * alpha[:, :, None]).astype(np.uint8)
                        frames[gi] = out
                    del comps
                    torch.cuda.empty_cache()
        for fr in frames:
            enc_p.stdin.write(fr.tobytes())
        done += len(frames)
        write_prog("running", {"task_index": ti, "task_total": len(tasks), "current": "%s ep%d %d-%d" % (t["seg"], ep, t["s"], t["e"]),
                               "masked_frames_in_task": len(active), "frames_in_task": len(frames),
                               "fps_eff": round(done / max(time.time() - t0, 0.1), 2)})
        if ti % 2 == 0:
            print("task %d/%d %s ep%d %d-%d active=%d/%d done=%d/%d elapsed=%.0fs" % (
                ti + 1, len(tasks), t["seg"], ep, t["s"], t["e"], len(active), len(frames), done, total_frames, time.time() - t0), flush=True)
        del frames
        torch.cuda.empty_cache()
    for c in caps.values():
        c.release()
    enc_p.stdin.close()
    rc = enc_p.wait()
    if rc != 0:
        write_prog("failed", {"error": "ffmpeg nvenc rc=%d" % rc})
        raise SystemExit(rc if rc else 3)
    ok = os.path.exists(args.out) and os.path.getsize(args.out) > 1000
    if not ok:
        raise SystemExit("output missing")
    write_prog("done", {"output": args.out})
    print("DONE frames=%d elapsed=%.1fs -> %s" % (done, time.time() - t0, args.out), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
