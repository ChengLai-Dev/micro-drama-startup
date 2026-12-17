# -*- coding: utf-8 -*-
# 阶段4 生成 EDL 草稿（先词后画）：N 段按句→剧情集映射，在同集无字幕长镜里顺序取段；
# O 段先按定稿 [O] 行粗定位（ASR 时间），三证精修见后续步骤。
# 用法: python script\阶段4_生成EDL.py
# 输入: 解说词\解说词定稿_V2.md、解说配音\tts_裁剪_V2.json、索引\镜头表\epNN.json、索引\镜头字幕状态.json
# 输出: 中间目录\EDL_草稿.json
import json
import math
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FPS = 30
LEAD_FRAMES = 2  # 0.05s 入场约 1.5 帧，取 2 帧对齐
TAIL_FRAMES = 3  # 尾气口 >=0.07s 约 2.1 帧，取 3 帧
MIN_SHOT_FRAMES = 12

# 句号 -> 剧情集（按定稿逐句内容人工映射，保证画面跟得上解说）
EP_OF_SENTENCE = [
    (1, 5, 1), (6, 8, 2), (9, 10, 3), (11, 13, 4), (14, 14, 4), (15, 18, 5),
    (19, 20, 7), (21, 21, 6), (22, 22, 8), (23, 23, 8), (24, 27, 10),
    (28, 29, 11), (30, 33, 12), (34, 38, 13),
    (39, 39, 14), (40, 42, 15), (43, 47, 16),
    (48, 48, 16), (49, 51, 17), (52, 53, 18),
    (54, 57, 19), (58, 63, 20), (64, 72, 21), (73, 77, 22),
    (78, 79, 23), (80, 84, 24), (85, 88, 25),
    (89, 91, 26), (92, 94, 27), (95, 110, 28),
]


def ep_for_sentence(num):
    for a, b, ep in EP_OF_SENTENCE:
        if a <= num <= b:
            return ep
    raise RuntimeError("sentence %d has no ep mapping" % num)


def parse_md(path):
    rows = []
    in_sec3 = False
    for line in open(path, encoding="utf-8"):
        s = line.strip()
        if s.startswith("## 3"):
            in_sec3 = True
            continue
        if in_sec3 and s.startswith("## "):
            break
        if not in_sec3 or not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) < 2:
            continue
        if re.fullmatch(r"\d{1,3}", cells[0]):
            rows.append({"kind": "N", "num": int(cells[0]), "text": cells[1]})
        elif cells[0] in ("—", "-") and "[O]" in cells[1]:
            m = re.match(r"\[O\]\s*ep(\d+)\s+([\d.]+)\s*「(.+)」", cells[1])
            if not m:
                raise RuntimeError("bad O row: %s" % cells[1])
            rows.append({"kind": "O", "ep": int(m.group(1)), "at_s": float(m.group(2)),
                         "quote": m.group(3)})
    return rows


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main():
    rows = parse_md(os.path.join(ROOT, "解说词", "解说词定稿_V2.md"))
    tts = {s["num"]: s for s in load_json(os.path.join(ROOT, "解说配音", "tts_裁剪_V2.json"))["sentences"]}
    states = load_json(os.path.join(ROOT, "索引", "镜头字幕状态.json"))
    shots_by_ep = {int(k[2:]): v["shots"] for k, v in states.items()}
    ep_tot = {}
    for ep in range(1, 29):
        ep_tot[ep] = load_json(os.path.join(ROOT, "索引", "镜头表", "ep%02d.json" % ep))["total_frames"]

    # 每集的候选镜（按帧序）：优先无字幕且非 bright；不足时回落低字幕占比镜
    cand_free = {}
    cand_sub = {}
    for ep in range(1, 29):
        arr = [s for s in shots_by_ep[ep] if not s["bright_any"] and s["len_frames"] >= MIN_SHOT_FRAMES]
        cand_free[ep] = [s for s in arr if not s["sub_any"]]
        cand_sub[ep] = [s for s in arr if s["sub_any"]]
    cursor_free = {ep: 0 for ep in range(1, 29)}
    cursor_sub = {ep: 0 for ep in range(1, 29)}
    used_end_free = {ep: 0 for ep in range(1, 29)}
    used_end_sub = {ep: 0 for ep in range(1, 29)}
    used = {ep: [] for ep in range(1, 29)}

    def take_from(arr, cur, used_end, ep, need):
        while cur[ep] < len(arr):
            s0 = max(arr[cur[ep]]["start_frame"], used_end[ep])
            if arr[cur[ep]]["end_frame_excl"] <= s0:
                cur[ep] += 1
                continue
            j = cur[ep]
            span_end = arr[j]["end_frame_excl"]
            while j + 1 < len(arr) and span_end - s0 < need and arr[j + 1]["start_frame"] <= span_end:
                j += 1
                span_end = arr[j]["end_frame_excl"]
            if span_end - s0 >= need:
                span = (s0, s0 + need)
                used_end[ep] = span[1]
                while cur[ep] < len(arr) and arr[cur[ep]]["end_frame_excl"] <= span[1]:
                    cur[ep] += 1
                return span
            cur[ep] += 1
        return None

    def take_span(ep, need):
        """在 ep 内取 need 帧连续画面：先无字幕镜，不足再回落有字幕镜。"""
        r = take_from(cand_free[ep], cursor_free, used_end_free, ep, need)
        if r is None:
            r = take_from(cand_sub[ep], cursor_sub, used_end_sub, ep, need)
        if r is None:
            raise RuntimeError("ep%02d 无足够画面（need=%d）" % (ep, need))
        used[ep].append(r)
        return r

    segs = []
    out_frame = 0
    n_fallback = []
    for r in rows:
        if r["kind"] == "N":
            t = tts[r["num"]]
            trim_s = t["trim_s"]
            need = int(math.ceil((trim_s + 0.12) * FPS))
            ep = ep_for_sentence(r["num"])
            st, en = take_span(ep, need)
            ov = [s for s in shots_by_ep[ep] if s["end_frame_excl"] > st and s["start_frame"] < en]
            segs.append({
                "id": "N%03d" % r["num"], "type": "N", "text": r["text"], "trim_wav": t["trim_wav"],
                "trim_s": trim_s, "frames": need, "out_start_frame": out_frame,
                "source": {"ep": ep, "start_frame": st, "end_frame_excl": en},
                "shot_count": len(ov),
                "shot_frames": [[s["index"], max(st, s["start_frame"]), min(en, s["end_frame_excl"])] for s in ov],
                "selected_reason": "句→剧情集 ep%02d，同集无字幕长镜顺序取 %d 帧（跨 %d 镜）" % (ep, need, len(ov)),
            })
            out_frame += need
        else:
            ep = r["ep"]
            asr = load_json(os.path.join(ROOT, "字幕", "ep%02d.json" % ep))
            near = min(asr["segments"], key=lambda s: abs(s["start"] - r["at_s"]))
            st_s, en_s = near["start"], near["end"]
            st = int(round(st_s * FPS))
            en = int(round(en_s * FPS))
            segs.append({
                "id": "O%03d" % (sum(1 for x in segs if x["type"] == "O") + 1), "type": "O",
                "quote": r["quote"], "asr_text": near["text"],
                "frames": en - st, "out_start_frame": out_frame,
                "source": {"ep": ep, "start_frame": st, "end_frame_excl": en},
                "note": "粗定位（ASR 段界 %.2f-%.2f），待三证精修" % (st_s, en_s),
            })
            out_frame += en - st

    # 同集 N 段源帧零重叠检查
    ranges = {}
    for s in segs:
        ranges.setdefault(s["source"]["ep"], []).append((s["source"]["start_frame"], s["source"]["end_frame_excl"], s["id"]))
    for ep, arr in ranges.items():
        arr.sort()
        for i in range(len(arr) - 1):
            if arr[i][1] > arr[i + 1][0]:
                raise RuntimeError("overlap ep%02d %s vs %s" % (ep, arr[i][2], arr[i + 1][2]))

    n_segs = [s for s in segs if s["type"] == "N"]
    o_segs = [s for s in segs if s["type"] == "O"]
    edl = {
        "version": "草稿", "fps": FPS,
        "total_frames": out_frame, "total_s": round(out_frame / FPS, 2),
        "segment_count": len(segs),
        "frame_ledger": {
            "N_count": len(n_segs), "O_count": len(o_segs),
            "N_frames": sum(s["frames"] for s in n_segs),
            "O_frames": sum(s["frames"] for s in o_segs),
            "N_tts_total_s": round(sum(s["trim_s"] for s in n_segs), 2),
        },
        "segments": segs,
    }
    out = os.path.join(ROOT, "中间产物", "EDL_草稿.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(edl, f, ensure_ascii=False, indent=2)
    print("EDL draft -> %s" % out)
    print("segs=%d N=%d O=%d total_frames=%d total=%.2fs (%.2f min)" % (
        len(segs), len(n_segs), len(o_segs), out_frame, out_frame / FPS, out_frame / FPS / 60))
    print("N_s=%.1f O_s=%.1f tts_s=%.1f" % (
        sum(s["frames"] for s in n_segs) / FPS, sum(s["frames"] for s in o_segs) / FPS,
        sum(s["trim_s"] for s in n_segs)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
