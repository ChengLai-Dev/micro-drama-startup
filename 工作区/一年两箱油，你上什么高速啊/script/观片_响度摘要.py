# -*- coding: utf-8 -*-
"""响度摘要：事件帧 reasons + 50ms RMS 峰值/静音段（供观片笔记用）。"""
import json
import sys
from pathlib import Path

DRAMA = Path(__file__).resolve().parents[1]
IDX = DRAMA / "索引" / "音画特征"
EVT = DRAMA / "中间产物" / "事件帧"


def load_ocr(ep):
    p = DRAMA / "观看笔记" / f"_ocr_ep{ep:02d}.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    lines = [(r["start"], r["end"], r["text"]) for r in data["subtitles"] if r["box"][1] >= 1400]
    return lines


def in_dialogue(t, lines):
    return any(s - 0.3 <= t <= e + 0.3 for s, e, _ in lines)


def main(eps):
    for ep in eps:
        feat = json.loads((IDX / f"ep{ep:02d}.json").read_text(encoding="utf-8"))
        rms = feat["rms50_db"]
        win = feat["rms_window_ms"] / 1000.0
        lines = load_ocr(ep)
        print(f"== ep{ep:02d} duration={feat['duration']:.1f}s  rms windows={len(rms)} ==")
        # 每 1s 最大 RMS，列出 > -20dB 的强响度时刻
        peaks = []
        per_s = int(1.0 / win)
        for i in range(0, len(rms), per_s):
            chunk = rms[i:i + per_s]
            if not chunk:
                continue
            m = max(chunk)
            if m > -20:
                peaks.append((i * win, m))
        merged = []
        for t, m in peaks:
            if merged and t - merged[-1][1] <= 1.0:
                merged[-1][1] = t
                merged[-1][2] = max(merged[-1][2], m)
            else:
                merged.append([t, t, m])
        for t0, t1, m in merged:
            tag = "对白内" if in_dialogue((t0 + t1) / 2, lines) else "无台词"
            print(f"  峰值 {t0:6.2f}-{t1 + 1:6.2f}s  max={m:5.1f}dB  {tag}")
        # 静音/空隙段 > 1.2s
        quiet = [t * win for t, v in enumerate(rms) if v < -45]
        runs = []
        for t in quiet:
            if runs and t - runs[-1][1] <= 0.15:
                runs[-1][1] = t + win
            else:
                runs.append([t, t + win])
        gaps = [(a, b) for a, b in runs if b - a >= 1.2]
        for a, b in gaps:
            print(f"  空隙 {a:6.2f}-{b:6.2f}s  ({b - a:.1f}s < -45dB)")
        # 事件帧 loud/gap
        ev = json.loads((EVT / f"ep{ep:02d}" / "events.json").read_text(encoding="utf-8"))
        loud = [e for e in ev["events"] if "loud" in e["reasons"] or "gap_loud" in e["reasons"]]
        print("  事件 loud: " + " ".join(f"{e['time_s']:.1f}" for e in loud))
        print()


if __name__ == "__main__":
    main([int(x) for x in sys.argv[1:]] or [1, 2, 3])
