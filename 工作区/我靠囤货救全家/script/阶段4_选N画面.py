# -*- coding: utf-8 -*-
# 阶段4 依词选画面（允许跨镜连续段版）：按每句解说词语义窗口，选 [start, start+frames) 连续画面
# 评分：段内镜头数越少越好（<=3 优先）、无亮白/白闪镜头(bright_any)、原片烧录字幕占比(sub_frac)越低越好、窗口优先级
# 排除 O 段源帧与已用源帧；源片镜头多为 30–80 帧，短句尽量单镜、长句可跨 2–3 镜
# 用法: python script\阶段4_选N画面.py [--ver V3] [--out 中间产物\N段选段.json]
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FPS = 24
O_RANGES = {
    5: [(422, 548)],
    12: [(595, 798), (890, 941)],
    13: [(842, 997)],
    14: [(1010, 1210)],
    19: [(467, 564), (763, 845)],
}
# 语义窗口 (ep, t0, t1)，按优先级
WIN = {
    1: [(1, 21, 31), (2, 3, 15), (1, 0, 8)],
    2: [(1, 32, 53), (2, 35, 46), (2, 3, 15)],
    3: [(1, 32, 53), (16, 0, 5.6)],
    4: [(1, 32, 53), (16, 0, 5.6), (16, 2.7, 5.6)],
    5: [(2, 3, 15), (8, 30, 36), (8, 37, 40)],
    6: [(2, 35, 46), (4, 38, 42), (2, 42, 46)],
    7: [(2, 59, 65), (4, 16.6, 22)],
    8: [(5, 0, 7.2), (5, 7.8, 16.5)],
    9: [(2, 59, 65), (4, 16.6, 22), (2, 47, 58)],
    10: [(5, 7.8, 16.5), (5, 0, 7.2)],
    11: [(5, 17.6, 28.2), (5, 23, 28.2)],
    12: [(5, 29, 35), (5, 35, 36.2)],
    13: [(5, 32.9, 35), (5, 29, 32.9)],
    14: [(4, 38, 42), (4, 43, 48)],
    15: [(4, 43, 48), (7, 19.9, 21.5), (4, 48, 53)],
    16: [(8, 25.2, 29), (8, 30.4, 36)],
    17: [(9, 2.2, 13.7), (9, 14, 17.7)],
    18: [(8, 25.2, 29), (9, 0, 2), (8, 30.4, 36)],
    19: [(10, 14.1, 15.5), (1, 60, 61.5), (8, 30.4, 36)],
    20: [(9, 26, 32.6), (11, 45.3, 53.1), (9, 28.5, 32.6)],
    21: [(12, 24.7, 33.2), (10, 24.4, 35), (12, 24.7, 29.2)],
    22: [(12, 15, 24.7), (12, 20, 24.7)],
    23: [(12, 35.4, 38.3), (12, 33.2, 35.4)],
    24: [(13, 42.5, 48.9), (13, 44, 47.4)],
    25: [(13, 47.4, 57.2), (13, 53.7, 57.2), (13, 48.9, 53.1)],
    26: [(14, 6.7, 11.1), (14, 11.5, 17.8)],
    27: [(14, 18.5, 21.5), (14, 27.3, 33.4)],
    28: [(14, 22, 27.3), (14, 33.7, 38)],
    29: [(14, 41.8, 49.8), (14, 42.1, 49.8)],
    30: [(14, 49.8, 52.6), (15, 5, 9.5), (15, 0.5, 4.8)],
    31: [(15, 10.3, 12.3), (15, 12.6, 15.1)],
    32: [(15, 15.1, 21.0), (15, 21.6, 29)],
    33: [(15, 21.6, 29), (16, 0, 5.6)],
    34: [(15, 39, 41.8), (7, 0, 2.5), (15, 35.5, 38.9)],
    35: [(16, 13.4, 17.5), (16, 9.5, 13.5), (16, 0, 5.6), (16, 28.4, 34.8)],
    36: [(16, 43.3, 46), (17, 1, 3.4), (16, 34.8, 42.8), (16, 46, 49.9)],
    37: [(17, 10, 14.25), (17, 14.25, 17.3), (17, 1, 3.4)],
    38: [(17, 25.2, 27.5), (17, 28.9, 31.9), (17, 18.7, 20.5), (17, 10, 14.25)],
    39: [(18, 7.6, 11.4), (18, 12.9, 14.6), (18, 16.2, 18.7), (18, 0, 3.7)],
    40: [(18, 14.6, 16.2), (18, 23.4, 28.4), (18, 18.7, 23.4), (18, 1.2, 7.6)],
    41: [(18, 28.4, 33.4), (18, 30.9, 33.4), (18, 23.4, 28.4)],
    42: [(17, 28.9, 31.9), (19, 0, 1.5), (17, 25.2, 27.5), (18, 0, 3.7)],
    43: [(19, 0, 1.5), (19, 5.8, 10.3), (19, 17.7, 19.5), (19, 1.5, 3.0)],
    44: [(19, 23.5, 27.0), (19, 27.1, 29.2), (19, 0, 3.0)],
    45: [(19, 29, 31.7), (19, 27.1, 29), (19, 21.5, 23.5)],
    46: [(19, 1.5, 3), (19, 27.1, 29), (19, 0, 1.5)],
}


# V4 句号 → V3 句号（V4 删 2 句、并 1 处，语义窗口沿用 V3 编号）
V4_MAP = {1: 1, 2: 2, 3: 3, 4: 5, 5: 6, 6: 7, 7: 8, 8: 9, 9: 10, 10: 11, 11: 12, 12: 13, 13: 14, 14: 15,
          15: 16, 16: 17, 17: 18, 18: 19, 19: 20, 20: 21, 21: 22, 22: 23, 23: 24, 24: 25, 25: 26, 26: 27,
          27: 29, 28: 30, 29: 31, 30: 32, 31: 33, 32: 34, 33: 35, 34: 36, 35: 37, 36: 38, 37: 39, 38: 40,
          39: 41, 40: 43, 41: 44, 42: 45, 43: 46}


def main():
    args = sys.argv[1:]
    ver = args[args.index("--ver") + 1] if "--ver" in args else "V3"
    out_path = os.path.join(ROOT, args[args.index("--out") + 1]) if "--out" in args else os.path.join(ROOT, "中间产物", "N段选段.json")
    tts = json.load(open(os.path.join(ROOT, "解说配音", "tts_裁剪_%s.json" % ver), encoding="utf-8"))
    status = json.load(open(os.path.join(ROOT, "索引", "镜头字幕状态.json"), encoding="utf-8"))
    sh_tables = {}
    for ep in range(1, 20):
        t = json.load(open(os.path.join(ROOT, "索引", "镜头表", "ep%02d.json" % ep), encoding="utf-8"))
        sh_tables[ep] = {"total": t["total_frames"], "shots": t["shots"]}
    status_shots = {}
    for epk, v in status.items():
        ep = int(epk[2:])
        for s in v["shots"]:
            status_shots[(ep, s["index"])] = s
    used = []
    for ep, rs in O_RANGES.items():
        for a, b in rs:
            used.append((ep, a, b))

    def overlap(ep, a, b):
        for (e, x, y) in used:
            if e == ep and a < y and x < b:
                return True
        return False

    def eval_seg(ep, start, frames):
        if start < 0:
            return None
        end = start + frames
        if end > sh_tables[ep]["total"]:
            return None
        if overlap(ep, start, end):
            return None
        inside = [s for s in sh_tables[ep]["shots"] if s["start_frame"] < end and s["end_frame_excl"] > start]
        if not inside:
            return None
        nsh = len(inside)
        if nsh > 4:
            return None
        dur = sum(max(0, min(end, s["end_frame_excl"]) - max(start, s["start_frame"])) for s in inside)
        subw = 0.0
        bright = False
        for s in inside:
            st = status_shots.get((ep, s["index"]))
            w = max(0, min(end, s["end_frame_excl"]) - max(start, s["start_frame"])) / max(1, dur)
            if st:
                subw += st["sub_frac"] * w
                if st["bright_any"] and w > 0.25:
                    bright = True
        return {"nsh": nsh, "subfrac": subw, "bright": bright, "inside": inside, "end": end}

    out = []
    misses = []
    for s in tts["sentences"]:
        num = s["num"]
        frames = int(math.ceil((s["trim_s"] + 0.12) * FPS - 1e-9))
        wins = WIN.get(V4_MAP.get(num, num) if ver == "V4" else num, [])
        chosen = None
        for pri_limit in (1,):
            # 全窗口统一评分：无亮白优先、镜头数少、原字幕占比低、窗口优先级高
            cands = []
            for pri, (ep, t0, t1) in enumerate(wins):
                a0 = int(round(t0 * FPS))
                a1 = int(round(t1 * FPS))
                starts = sorted(set([a0] + [sh["start_frame"] for sh in sh_tables[ep]["shots"] if a0 <= sh["start_frame"] <= a1]))
                for st in starts:
                    if st > a1:
                        continue
                    r = eval_seg(ep, st, frames)
                    if not r:
                        continue
                    score = -130 * (r["nsh"] - 1) - 55 * r["subfrac"] - 650 * (1 if r["bright"] else 0) - 20 * pri
                    cands.append((score, ep, st, r, pri))
            if cands:
                cands.sort(key=lambda x: -x[0])
                chosen = cands[0]
                break
        if not chosen:
            # 放宽：该句所有窗口所在集的任意位置（从每个镜头起点）
            cands = []
            eps = sorted(set(w[0] for w in wins))
            for ep in eps:
                for sh in sh_tables[ep]["shots"]:
                    r = eval_seg(ep, sh["start_frame"], frames)
                    if not r:
                        continue
                    score = -130 * (r["nsh"] - 1) - 55 * r["subfrac"] - 400 * (1 if r["bright"] else 0)
                    cands.append((score, ep, sh["start_frame"], r, 9))
            if cands:
                cands.sort(key=lambda x: -x[0])
                chosen = cands[0]
        if not chosen:
            misses.append(num)
            continue
        score, ep, st, r, pri = chosen
        a, b = st, r["end"]
        used.append((ep, a, b))
        out.append({
            "id": "N%03d" % num, "num": num, "text": s["text"], "trim_s": s["trim_s"], "frames": frames,
            "source": {"ep": ep, "start_frame": a, "end_frame_excl": b},
            "shot_count": r["nsh"], "shot_idx": [x["index"] for x in r["inside"]],
            "sub_frac": round(r["subfrac"], 2), "bright": r["bright"], "win_pri": pri, "score": round(score, 1),
        })
    res = {"ver": ver, "count": len(out), "misses": misses, "sentences": out}
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print("N=%d misses=%s -> %s" % (len(out), misses, out_path))
    for x in out:
        print("%s ep%02d f%05d-%05d (%d帧) shots=%d %s sub=%.2f bright=%s pri=%s | %s" % (
            x["id"], x["source"]["ep"], x["source"]["start_frame"], x["source"]["end_frame_excl"], x["frames"],
            x["shot_count"], x["shot_idx"], x["sub_frac"], x["bright"], x["win_pri"], x["text"][:22]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
