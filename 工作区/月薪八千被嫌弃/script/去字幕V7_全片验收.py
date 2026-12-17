# -*- coding: utf-8 -*-
# V7 母带全片验收：ffprobe 规格、全帧残影量化（V6 vs V7）、N007 白气泡保留、V6/V7 差异、硬样本/要求时间点 三行对比图
# 输出：中间产物\去字幕V7验收\验收数据.json + 样本_*.jpg；进度写 中间产物\进度_去字幕V7验收.json
import json
import os
import subprocess
import sys
import time
import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from 去字幕_掩码V5 import glyph_mask_v5, _band_info, BAND_Y0, BAND_Y1, W, H, K19

ROOT = os.path.dirname(HERE)
OUT_DIR = os.path.join(ROOT, "中间产物", "去字幕V7验收")
V6 = os.path.join(ROOT, "中间产物", "发布版_去字幕_视频_V6.mp4")
V7 = os.path.join(ROOT, "中间产物", "发布版_去字幕_视频_V7.mp4")
EDL = os.path.join(ROOT, "中间产物", "EDL_决策.json")
SRC_DIR = os.path.join(ROOT, "原片")
SCAN = os.path.join(ROOT, "中间产物", "去字幕V7小样", "mask_scan.json")
PROG = os.path.join(ROOT, "中间产物", "进度_去字幕V7验收.json")


def imwrite(p, img):
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 93])
    if not ok:
        raise SystemExit("imencode fail " + p)
    with open(p, "wb") as f:
        f.write(buf.tobytes())


def ffprobe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
                        "-show_entries", "stream=codec_name,width,height,r_frame_rate,avg_frame_rate,pix_fmt,nb_frames,nb_read_frames,duration,bit_rate:format=duration,size,bit_rate",
                        "-of", "json", path], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("ffprobe fail " + path + " " + r.stderr[:200])
    return json.loads(r.stdout)


def write_prog(d):
    tmp = PROG + ".tmp"
    json.dump(d, open(tmp, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(tmp, PROG)


def main():
    t0 = time.time()
    os.makedirs(OUT_DIR, exist_ok=True)
    edl = json.load(open(EDL, encoding="utf-8"))
    scan = json.load(open(SCAN, encoding="utf-8"))
    total = int(edl["total_frames"])
    # out_frame -> (seg id, type, ep, src frame)
    out_map = {}
    for s in edl["segments"]:
        ep = int(s["source"]["ep"])
        S = int(s["source"]["start_frame"])
        for k in range(int(s["frames"])):
            out_map[int(s["out_start_frame"]) + k] = (s["id"], s["type"], ep, S + k)
    # 样本清单（out 帧）：硬样本 + 要求时间点 + V6误伤修复点
    samples = [
        ("t001.0_N001", 25), ("t005.0_O001_ep01f1391_白衬衫残影", 125), ("t007.56_O001_ep01f1455", 189),
        ("t022.32_N006_ep02f920_一百五十八块", 558),
        ("t027.0_N007_白气泡", 675), ("t028.0_N007_ep02f1062_白气泡", 700),
        ("t032.5_N009", 812), ("t045.24_N011", 1131), ("t051.4_N012_ep02f541_亮墙", 1285),
        ("t052.4_N012", 1310), ("t060.0_O004", 1500), ("t095.0_O006", 2375),
        ("t120.84_O007_ep09f2513_白底", 3021), ("t120.88_O007_ep09f2515_切点首帧修复", 3022),
        ("t142.56_N026_ep10f2188_你的答案", 3564), ("t166.2_O009_ep12f1418_三票不合格", 4155),
        ("t185.0_O010_ep14f1390_这位小姐", 4625), ("t214.84_O011_ep20f1518_白裙场面", 5371),
        ("t216.6_O011_ep20f1562_我来拿下_补丁修复", 5415),
        ("t242.64_O013_ep22f1210_北总", 6066), ("t244.0_O013", 6100),
        ("t248.64_O013_ep22f1360_白裙粘连了", 6216),
        ("fix_ep09f2531_旧误伤点", 3038), ("fix_ep23f624_旧误伤点", 6630), ("fix_ep23f367_旧误伤点", 6530),
    ]
    # 校正 fix 点 out 帧（按源帧定位）
    def find_out(ep, srcf):
        for of, v in out_map.items():
            if v[2] == ep and v[3] == srcf:
                return of
        return None
    samples = [(lbl, (find_out(9, 2531) if lbl.startswith("fix_ep09") else find_out(23, 624) if lbl.startswith("fix_ep23f624") else find_out(23, 367) if lbl.startswith("fix_ep23f367") else of)) for lbl, of in samples]
    samples = [(lbl, of) for lbl, of in samples if of is not None]
    sample_set = {of: lbl for lbl, of in samples}
    full_set = {125, 700, 1285, 3564, 4155, 4625, 5371, 5415, 6066, 6216, 3022}
    active = set(int(x) for x in scan["active_out_frames"])
    rows = {int(r["out"]): r for r in scan["rows"]}

    # 1) ffprobe
    probe = {"V7": ffprobe(V7), "V6": ffprobe(V6)}
    st7 = probe["V7"]["streams"][0]
    fps_num, fps_den = [int(x) for x in st7["r_frame_rate"].split("/")]
    probe_checks = {
        "resolution_1080x1920": (int(st7["width"]), int(st7["height"])) == (1080, 1920),
        "fps_25": fps_num == 25 and fps_den == 1,
        "nb_frames_6887": int(st7.get("nb_frames", 0)) == 6887 and int(st7.get("nb_read_frames", 0)) == 6887,
        "duration_275.48": abs(float(probe["V7"]["format"]["duration"]) - 275.48) < 0.02,
    }

    # 2) 全帧遍历
    cap6 = cv2.VideoCapture(V6)
    cap7 = cv2.VideoCapture(V7)
    caps_src = {}
    # EDL 遍历顺序：按 out 帧递增（EDL 本身按 out 顺序）
    seg_iter = []
    for s in edl["segments"]:
        seg_iter.append(s)
    n_frame = 0
    res_rows = []
    changed = []
    n007_bubble = []
    bright_frames = []
    v7_res_frames = []
    v6_res_frames = []
    residual_stats = {"active": 0, "normal_bg": 0, "bright_bg": 0,
                      "v6_normal_res_frames_gt0.3pct": 0, "v7_normal_res_frames_gt0.3pct": 0,
                      "v6_normal_res_px_sum": 0, "v7_normal_res_px_sum": 0}
    progress_every = 400
    for s in seg_iter:
        ep = int(s["source"]["ep"])
        S = int(s["source"]["start_frame"])
        F = int(s["frames"])
        out0 = int(s["out_start_frame"])
        if ep not in caps_src:
            caps_src[ep] = cv2.VideoCapture(os.path.join(SRC_DIR, "第%d集.mp4" % ep))
        cs = caps_src[ep]
        cs.set(cv2.CAP_PROP_POS_FRAMES, S)
        for k in range(F):
            of = out0 + k
            ok6, f6 = cap6.read()
            ok7, f7 = cap7.read()
            oks, fs = cs.read()
            if not (ok6 and ok7 and oks):
                raise SystemExit("decode fail out=%d seg=%s" % (of, s["id"]))
            if of in active:
                m, parts = glyph_mask_v5(fs, True)
                r = parts["rect"]
                mn, mx = _band_info(fs)
                rect = np.zeros((BAND_Y1 - BAND_Y0, W), dtype=bool)
                rect[max(0, r[1] - BAND_Y0):max(0, r[3] - BAND_Y0), r[0]:r[2]] = True
                white_hi = (mn > 225) & ((mx - mn) < 55)
                white_loose = (mn > 205) & ((mx - mn) < 70)
                dark = (mn < 95).astype(np.uint8)
                near_dark = cv2.dilate(dark, K19) > 0
                seed = white_loose & near_dark & rect
                rect_area = max(1, int(rect.sum()))
                # 背景白度：行包围盒内、掩码之外的亮白占比（排除字形本身；白裙/白墙帧会高）
                bg_sel = rect & (m[BAND_Y0:BAND_Y1] == 0)
                wratio = float((white_hi & bg_sel).sum()) / max(1, int(bg_sel.sum()))
                is_bright = wratio > 0.12
                b6 = f6[BAND_Y0:BAND_Y1]
                b7 = f7[BAND_Y0:BAND_Y1]
                # 输出在源字形白芯(seed)位置仍为“白字”的像素数：min>228 且低饱和
                def still_white(img):
                    im = img.astype(np.int16)
                    return (im.min(axis=2) > 228) & ((im.max(axis=2) - im.min(axis=2)) < 40)
                sw6 = int((still_white(b6) & seed).sum())
                sw7 = int((still_white(b7) & seed).sum())
                seed_px = max(1, int(seed.sum()))
                row = {"out": of, "seg": s["id"], "type": s["type"], "ep": ep, "src": S + k,
                       "seed_px": seed_px, "white_ratio": round(wratio, 3), "bright_bg": bool(is_bright),
                       "v6_still_white": sw6, "v7_still_white": sw7,
                       "v6_frac": round(sw6 / seed_px, 4), "v7_frac": round(sw7 / seed_px, 4)}
                # 亮底帧补充指标：源字幕黑描边像素在输出里仍为暗色的比例（描边鬼影/残字信号）
                if is_bright:
                    k15 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
                    d_outline = (mn < 95) & (cv2.dilate(seed.astype(np.uint8), k15) > 0) & rect
                    dp = int(d_outline.sum())
                    if dp > 50:
                        row["outline_px"] = dp
                        row["v6_dark_left"] = round(float(((b6.astype(np.int16).min(axis=2) < 105) & d_outline).sum()) / dp, 4)
                        row["v7_dark_left"] = round(float(((b7.astype(np.int16).min(axis=2) < 105) & d_outline).sum()) / dp, 4)
                residual_stats["active"] += 1
                if is_bright:
                    residual_stats["bright_bg"] += 1
                    bright_frames.append(row)
                else:
                    residual_stats["normal_bg"] += 1
                    residual_stats["v6_normal_res_px_sum"] += sw6
                    residual_stats["v7_normal_res_px_sum"] += sw7
                    if sw6 / seed_px > 0.003:
                        residual_stats["v6_normal_res_frames_gt0.3pct"] += 1
                        v6_res_frames.append(row)
                    if sw7 / seed_px > 0.003:
                        residual_stats["v7_normal_res_frames_gt0.3pct"] += 1
                        v7_res_frames.append(row)
                res_rows.append(row) if (sw6 > 50 or sw7 > 50) else None
            # V6/V7 字幕带差异
            b6 = f6[1340:1450].astype(np.int16)
            b7 = f7[1340:1450].astype(np.int16)
            d = np.abs(b6 - b7).mean(axis=2)
            dm = float(d.mean())
            if dm > 3.0:
                changed.append({"out": of, "seg": s["id"], "type": s["type"], "diff_mean": round(dm, 2),
                                "diff_px_gt30": int((d > 30).sum())})
            # N007 白气泡保留检查（band y1300..1560, x140..1000）
            if s["id"] == "N007":
                def wcnt(img):
                    reg = img[1300:1560, 140:1000].astype(np.int16)
                    return int(((reg.min(axis=2) > 225) & ((reg.max(axis=2) - reg.min(axis=2)) < 55)).sum())
                mad = float(np.abs(fs[1300:1560, 140:1000].astype(np.int16) - f7[1300:1560, 140:1000].astype(np.int16)).mean())
                n007_bubble.append({"out": of, "src_src": S + k, "src_white_px": wcnt(fs), "v6_white_px": wcnt(f6),
                                    "v7_white_px": wcnt(f7), "v7_vs_src_mad": round(mad, 3)})
            # 样本对比图
            if of in sample_set:
                lbl = sample_set[of]
                band_s = fs[1320:1500].copy()
                band6 = f6[1320:1500].copy()
                band7 = f7[1320:1500].copy()
                sep = np.full((5, W, 3), (0, 0, 255), dtype=np.uint8)
                vis = np.vstack([band_s, sep, band6, sep, band7])
                cv2.putText(vis, "SRC", (8, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
                cv2.putText(vis, "V6", (8, 26 + 185), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
                cv2.putText(vis, "V7", (8, 26 + 370), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
                p = os.path.join(OUT_DIR, "样本_t%06.2f_f%04d_%s.jpg" % (of / 25.0, of, lbl.replace("/", "_")))
                imwrite(p, vis)
                if of in full_set:
                    imwrite(os.path.join(OUT_DIR, "V7全帧_f%04d_%s.jpg" % (of, lbl)), f7)
            n_frame += 1
            if n_frame % progress_every == 0:
                write_prog({"stage": "running", "done": n_frame, "total": total, "elapsed_s": round(time.time() - t0, 1),
                            "last_update": time.strftime("%Y-%m-%d %H:%M:%S")})
                print("accept frame %d/%d elapsed=%.0fs" % (n_frame, total, time.time() - t0), flush=True)
    for c in caps_src.values():
        c.release()
    cap6.release()
    cap7.release()
    if n_frame != total:
        raise SystemExit("frame count mismatch %d vs %d" % (n_frame, total))
    v6_res_frames.sort(key=lambda x: -x["v6_still_white"])
    v7_res_frames.sort(key=lambda x: -x["v7_still_white"])
    bright_frames.sort(key=lambda x: -x["white_ratio"])
    changed.sort(key=lambda x: -x["diff_mean"])
    n007_ok = True
    if n007_bubble:
        for b in n007_bubble:
            if b["v7_vs_src_mad"] > 6.0 or abs(b["v7_white_px"] - b["src_white_px"]) > max(400, 0.04 * b["src_white_px"]):
                n007_ok = False
    from collections import Counter
    changed_seg = Counter(x["seg"] for x in changed)
    bright_res = sorted([r for r in bright_frames if r["v7_still_white"] / max(1, r["seed_px"]) > 0.003], key=lambda x: -x["v7_still_white"])
    bright_outline = sorted([r for r in bright_frames if "v7_dark_left" in r], key=lambda x: -x["v7_dark_left"])
    bright_outline_gt = [r for r in bright_outline if r["v7_dark_left"] > 0.05]
    rep = {
        "stage": "done", "elapsed_s": round(time.time() - t0, 1),
        "probe": probe, "probe_checks": probe_checks,
        "active_subtitle_frames": len(active),
        "residual_stats": residual_stats,
        "v6_residual_frames_on_normal_bg": v6_res_frames[:40],
        "v7_residual_frames_on_normal_bg": v7_res_frames[:40],
        "bright_bg_frames_count": len(bright_frames),
        "bright_bg_top": bright_frames[:30],
        "v6_v7_changed_frames_count": len(changed),
        "v6_v7_changed_by_seg": dict(changed_seg.most_common()),
        "v6_v7_changed_top": changed[:40],
        "bright_bg_residual_not_informative_count": len(bright_res),
        "bright_bg_outline_dark_left_gt5pct_count": len(bright_outline_gt),
        "bright_bg_outline_dark_left_top": bright_outline[:30],
        "bright_bg_v6_dark_left_mean": round(float(np.mean([r["v6_dark_left"] for r in bright_outline])), 4) if bright_outline else None,
        "bright_bg_v7_dark_left_mean": round(float(np.mean([r["v7_dark_left"] for r in bright_outline])), 4) if bright_outline else None,
        "n007_bubble": {"frames": len(n007_bubble), "ok": bool(n007_ok),
                        "src_white_px_mean": round(float(np.mean([b["src_white_px"] for b in n007_bubble])), 1) if n007_bubble else None,
                        "v7_white_px_mean": round(float(np.mean([b["v7_white_px"] for b in n007_bubble])), 1) if n007_bubble else None,
                        "v7_vs_src_mad_mean": round(float(np.mean([b["v7_vs_src_mad"] for b in n007_bubble])), 3) if n007_bubble else None,
                        "v7_vs_src_mad_max": round(float(np.max([b["v7_vs_src_mad"] for b in n007_bubble])), 3) if n007_bubble else None,
                        "samples": n007_bubble[::10]},
        "sample_images": sorted([f for f in os.listdir(OUT_DIR) if f.startswith("样本_")]),
    }
    json.dump(rep, open(os.path.join(OUT_DIR, "验收数据.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    write_prog({"stage": "done", "done": n_frame, "total": total, "elapsed_s": round(time.time() - t0, 1)})
    print("ACCEPT_DONE elapsed=%.1fs probe_ok=%s active=%d v6_res_frames=%d v7_res_frames=%d changed=%d n007_ok=%s" % (
        time.time() - t0, all(probe_checks.values()), len(active), residual_stats["v6_normal_res_frames_gt0.3pct"],
        residual_stats["v7_normal_res_frames_gt0.3pct"], len(changed), n007_ok), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
