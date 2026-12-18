# -*- coding: utf-8 -*-
# 工具_事件抽帧.py — 事件驱动抽帧（阶段 1 / 阶段 2 观片材料；2026-12-17 新增）
# 用法:
#   python tools\工具_事件抽帧.py --drama-dir 工作区\月薪八千被嫌弃 --ep 1,2
#   python tools\工具_事件抽帧.py --drama-dir 工作区\月薪八千被嫌弃 --ep all --force
# 输入（已有确定性索引，不跑 OCR/推理）:
#   原片\第N集.mp4
#   索引\镜头表\epNN.json
#   索引\音画特征\epNN.json
#   索引\镜头字幕状态.json（可选；没有则跳过字幕/亮度事件）
# 输出:
#   中间产物\事件帧\epNN\events.json
#   中间产物\事件帧\epNN\ev_XXXX.jpg     540x960 事件帧
#   中间产物\接触表\epNN_事件[_KK].jpg   6x5/页，每格 270x480，标帧号/秒/原因
# 口径: 1fps 接触表是全片底图（保底），本脚本只把「有变化的地方」加密出来给人看：
#   镜头切点/短镜/字幕亮落与亮度突变/50ms RMS 起音突变/响度峰/空隙段最响时刻。
#   解码走 CPU 软解（Reference 01 本机验收结论：抽帧解码 CPU 更快，不走 hwaccel）。
import argparse
import json
import os
import re
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)
from 剧配置 import discover_sources, probe_video  # noqa: E402

COLS = 6
ROWS = 5
FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
]
ABBR = {
    "shot_start": "sh",
    "short_shot_mid": "short",
    "sub_change": "sub",
    "bright": "bright",
    "gap_loud": "act",
    "audio_onset": "on",
    "loud": "loud",
    "gap": "gap",
    "gap_end": "gapend",
}
PRIORITY = {
    "shot_start": 5,
    "short_shot_mid": 4,
    "sub_change": 4,
    "bright": 4,
    "gap_loud": 3,
    "audio_onset": 2,
    "gap": 2,
    "gap_end": 1,
    "loud": 1,
}


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_font(size):
    for p in FONT_CANDIDATES:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def add_event(events, frame, reason, total_frames):
    if frame is None:
        return
    f = int(round(frame))
    if f < 0 or f >= total_frames:
        return
    events.setdefault(f, [])
    if reason not in events[f]:
        events[f].append(reason)


def select_events(ep, drama_dir, fps_hint=None):
    """从已有索引选事件帧，返回 (events, fps, total_frames)。"""
    shot_path = os.path.join(drama_dir, "索引", "镜头表", "ep%02d.json" % ep)
    feat_path = os.path.join(drama_dir, "索引", "音画特征", "ep%02d.json" % ep)
    if not os.path.exists(shot_path):
        raise FileNotFoundError("缺镜头表: %s" % shot_path)
    if not os.path.exists(feat_path):
        raise FileNotFoundError("缺音画特征: %s" % feat_path)
    shot_data = load_json(shot_path)
    feat = load_json(feat_path)
    fps = float(fps_hint or shot_data.get("fps") or 0.0)
    if fps <= 0:
        # 不从索引拿时按真实源探测，不静默默认 25
        fps = float(probe_video(find_source(drama_dir, ep))["fps"])
    total_frames = int(shot_data.get("total_frames") or 0)
    if total_frames <= 0:
        total_frames = int(round(float(feat.get("duration", 0.0)) * fps))
    shots = shot_data.get("shots", [])
    events = {}

    # 1) 镜头切点（短镜加密）+ 字幕/亮度变化镜头中点
    substate = None
    sub_path = os.path.join(drama_dir, "索引", "镜头字幕状态.json")
    if os.path.exists(sub_path):
        all_sub = load_json(sub_path)
        substate = all_sub.get("ep%02d" % ep)
    sub_by_start = {}
    if substate:
        for s in substate.get("shots", []):
            sub_by_start[s.get("start_frame")] = s
    prev_sub = None
    for sh in shots:
        s = int(sh["start_frame"])
        e = int(sh["end_frame_excl"])
        L = int(sh["len_frames"])
        mid = s + max(0, (L - 1) // 2)
        add_event(events, s, "shot_start", total_frames)
        if L < 8:
            add_event(events, mid, "short_shot_mid", total_frames)
        st = sub_by_start.get(s)
        if st:
            cur_sub = bool(st.get("sub_any"))
            if prev_sub is not None and cur_sub != prev_sub:
                add_event(events, mid, "sub_change", total_frames)
            if st.get("bright_any"):
                add_event(events, mid, "bright", total_frames)
            prev_sub = cur_sub

    # 2) 音频事件：50ms RMS 起音突变 / 响度峰 / 空隙段最响
    rms = feat.get("rms50_db") or []
    n = len(rms)
    if n >= 5:
        cand = []
        for i in range(4, n):
            delta = rms[i] - rms[i - 4]
            if delta >= 8.0 and rms[i] >= -30.0:
                cand.append(i)
        clusters = []
        for i in cand:
            if clusters and i - clusters[-1][-1] <= 6:
                clusters[-1].append(i)
            else:
                clusters.append([i])
        onset_idx = [max(cl, key=lambda k: rms[k]) for cl in clusters]
        onset_idx = sorted(onset_idx, key=lambda k: rms[k] - rms[max(0, k - 4)], reverse=True)[:20]
        for k in onset_idx:
            add_event(events, k * 0.05 * fps, "audio_onset", total_frames)

        peaks = []
        for k in sorted(range(n), key=lambda k: rms[k], reverse=True):
            if rms[k] < -30.0:
                break
            if all(abs(k - j) > 20 for j in peaks):  # 至少间隔 1s
                peaks.append(k)
            if len(peaks) >= 5:
                break
        for k in peaks:
            add_event(events, k * 0.05 * fps, "loud", total_frames)

    gaps = feat.get("gaps_gt_1.2s") or []
    gaps = sorted(gaps, key=lambda g: (g.get("loudest_rms_db") if g.get("loudest_rms_db") is not None else -99), reverse=True)[:5]
    for g in gaps:
        la = g.get("loudest_at")
        if la is not None:
            for dt in (-0.4, 0.0, 0.4):
                add_event(events, (la + dt) * fps, "gap_loud", total_frames)
        add_event(events, g.get("gap_start", 0) * fps, "gap", total_frames)
        add_event(events, max(0, g.get("gap_end", 0) * fps - 1), "gap_end", total_frames)

    return events, fps, total_frames


def trim_events(events, max_events):
    if len(events) <= max_events:
        return events
    def score(f):
        return max(PRIORITY.get(r, 0) for r in events[f])
    keep = sorted(events.keys(), key=lambda f: (-score(f), f))[:max_events]
    return {f: events[f] for f in sorted(keep)}


def make_sheet(items, out_png, cell_w, cell_h, label_h=34, font_size=20):
    """items: list of (label, image_path)"""
    font = load_font(font_size)
    cw, ch = cell_w, cell_h + label_h
    n = len(items)
    for page_start in range(0, n, COLS * ROWS):
        page = items[page_start:page_start + COLS * ROWS]
        if not page:
            continue
        rows = (len(page) + COLS - 1) // COLS
        sheet = Image.new("RGB", (COLS * cw, rows * ch), (235, 232, 228))
        d = ImageDraw.Draw(sheet)
        for i, (label, p) in enumerate(page):
            if not os.path.exists(p):
                continue
            im = Image.open(p).convert("RGB").resize((cell_w, cell_h), Image.LANCZOS)
            x, y = (i % COLS) * cw, (i // COLS) * ch
            sheet.paste(im, (x, y))
            d.text((x + 6, y + cell_h + 4), label, font=font, fill=(15, 15, 15))
        k = page_start // (COLS * ROWS)
        suffix = "_%02d" % k if n > COLS * ROWS else ""
        path = out_png.replace(".jpg", "%s.jpg" % suffix)
        sheet.save(path, quality=85)


def find_source(drama_dir, ep):
    try:
        disc = discover_sources(drama_dir)
        if ep in disc["sources"]:
            return disc["sources"][ep]
    except SystemExit:
        pass
    src_dir = os.path.join(drama_dir, "原片")
    if os.path.isdir(src_dir):
        for name in sorted(os.listdir(src_dir)):
            if re.match(r"^(第%d集|ep0*%d)\.(mp4|mov|mkv)$" % (ep, ep), name, re.I):
                return os.path.join(src_dir, name)
    raise FileNotFoundError("缺原片: ep%02d in %s" % (ep, src_dir))


def process_ep(drama_dir, ep, force=False, max_events=90, scale="540:-2"):
    src = find_source(drama_dir, ep)
    events, fps, total_frames = select_events(ep, drama_dir)
    events = trim_events(events, max_events)
    frames = sorted(events.keys())

    out_dir = os.path.join(drama_dir, "中间产物", "事件帧", "ep%02d" % ep)
    sheet_dir = os.path.join(drama_dir, "中间产物", "接触表")
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(sheet_dir, exist_ok=True)
    ev_json = os.path.join(out_dir, "events.json")
    done = os.path.exists(ev_json) and not force and len([f for f in os.listdir(out_dir) if f.startswith("ev_")]) == len(frames)
    if not done:
        for f in os.listdir(out_dir):
            if f.startswith("ev_") and f.endswith(".jpg"):
                os.remove(os.path.join(out_dir, f))
        if frames:
            expr = "+".join("eq(n\\,%d)" % f for f in frames)
            cmd = ["ffmpeg", "-v", "error", "-i", src,
                   "-vf", "select='%s',scale=%s" % (expr, scale), "-vsync", "0",
                   "-q:v", "4", "-y", os.path.join(out_dir, "ev_%04d.jpg")]
            subprocess.run(cmd, check=True)
        with open(ev_json, "w", encoding="utf-8") as f:
            json.dump({
                "ep": ep, "fps": fps, "total_frames": total_frames,
                "count": len(frames),
                "events": [{
                    "frame": fr, "time_s": round(fr / fps, 2),
                    "file": "ev_%04d.jpg" % (i + 1),
                    "reasons": events[fr],
                } for i, fr in enumerate(frames)],
            }, f, ensure_ascii=False, indent=2)

    # 接触表（无论缓存与否都重建，便于改标签）
    items = []
    for i, fr in enumerate(frames):
        ab = "+".join(ABBR.get(r, r) for r in events[fr])
        label = "f%d %.1fs %s" % (fr, fr / fps, ab)
        items.append((label, os.path.join(out_dir, "ev_%04d.jpg" % (i + 1))))
    # 格子方向按源片真实宽高比决定（scale 可能是 540:-2 这类等比写法，不能拿来判横竖屏）
    try:
        pr = probe_video(src)
        src_w, src_h = int(pr["width"]), int(pr["height"])
    except Exception:
        src_w = src_h = 0
    if src_w and src_h and src_w > src_h:
        cell_w, cell_h, font_size = 480, 270, 18
    else:
        cell_w, cell_h, font_size = 270, 480, 19
    make_sheet(items, os.path.join(sheet_dir, "ep%02d_事件.jpg" % ep), cell_w, cell_h, font_size=font_size)
    return len(frames), len(items)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--drama-dir", required=True, help="剧工作区目录（含 原片/索引/中间产物）")
    ap.add_argument("--ep", default="all", help="集号逗号列表或 all")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--max-events", type=int, default=90, help="每集事件帧上限（默认 90，约 3 页接触表）")
    ap.add_argument("--scale", default="540:-2", help="抽帧后缩放，默认 540:-2（等比，横屏源不会被压成竖屏）")
    args = ap.parse_args()

    drama_dir = os.path.abspath(args.drama_dir)
    if not os.path.isdir(drama_dir):
        print("drama-dir not found: %s" % drama_dir)
        return 2
    if args.ep == "all":
        try:
            eps = discover_sources(drama_dir)["episodes"]
        except SystemExit:
            src_dir = os.path.join(drama_dir, "原片")
            eps = []
            for name in os.listdir(src_dir):
                m = re.match(r"(?:第(\d+)集|ep0*(\d+))\.(?:mp4|mov|mkv)$", name, re.I)
                if m:
                    eps.append(int(m.group(1) or m.group(2)))
            eps = sorted(set(eps))
    else:
        eps = [int(x) for x in args.ep.split(",") if x.strip()]

    for ep in eps:
        try:
            n, _ = process_ep(drama_dir, ep, force=args.force, max_events=args.max_events, scale=args.scale)
            print("ep%02d events=%d done" % (ep, n), flush=True)
        except Exception as e:
            print("ep%02d FAIL: %s: %s" % (ep, type(e).__name__, e), flush=True)
            return 1
    print("DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
