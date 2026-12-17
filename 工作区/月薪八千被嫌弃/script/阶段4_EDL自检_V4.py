# -*- coding: utf-8 -*-
# EDL V4 自检：66 段=52N+14O（V4 词稿 N52/O14）；out_start 连续；帧和=total_frames；N 全=need；
# trim_wav 全存在；源帧在集内；末段 ep23 O014；全片同集 N/O（含 N/N）源帧零重叠；
# O 全部沿用 V3 源帧/三证/text；N 文本与 V4 tts 一致/无遗漏。
import json
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = os.path.join(ROOT, "中间产物")
FPS = 25
edl = json.load(open(os.path.join(TMP, "EDL_决策.json"), encoding="utf-8"))
v3 = json.load(open(os.path.join(TMP, "EDL_决策_V3.json"), encoding="utf-8"))
tts_list = json.load(open(os.path.join(ROOT, "解说配音", "tts_裁剪_V4.json"), encoding="utf-8"))["sentences"]
tts = {s["id"]: s for s in tts_list}
v3_o = {s["id"]: s for s in v3["segments"] if s["type"] == "O"}
segs = edl["segments"]
errors = []
warnings = []

ep_tot = {}
for ep in range(1, 24):
    ep_tot[ep] = json.load(open(os.path.join(ROOT, "索引", "镜头表", "ep%02d.json" % ep), encoding="utf-8"))["total_frames"]

if edl.get("version") != "V4":
    errors.append("version != V4")
if len(segs) != 66:
    errors.append("segment_count=%d != 66 (52N+14O)" % len(segs))
n_segs = [s for s in segs if s["type"] == "N"]
o_segs = [s for s in segs if s["type"] == "O"]
if len(n_segs) != 52:
    errors.append("N count=%d != 52" % len(n_segs))
if len(o_segs) != 14:
    errors.append("O count=%d != 14" % len(o_segs))
if [s["id"] for s in n_segs] != ["N%03d" % i for i in range(1, 53)]:
    errors.append("N ids not sequential N001-N052")
if [s["id"] for s in o_segs] != ["O%03d" % i for i in range(1, 15)]:
    errors.append("O ids not sequential O001-O014")
if [s["id"] for s in n_segs] != [t["id"] for t in tts_list]:
    errors.append("N ids/text order mismatch V4 tts")

cur = 0
contig = True
for s in segs:
    if s["out_start_frame"] != cur:
        contig = False
        errors.append("%s out_start=%d expected=%d" % (s["id"], s["out_start_frame"], cur))
    if s["source"]["end_frame_excl"] - s["source"]["start_frame"] != s["frames"]:
        errors.append("%s frames != source span" % s["id"])
    cur += s["frames"]
if cur != edl["total_frames"]:
    errors.append("sum frames %d != total_frames %d" % (cur, edl["total_frames"]))
if abs(edl["total_s"] - round(edl["total_frames"] / FPS, 2)) > 1e-6:
    errors.append("total_s mismatch")

need_ok = True
wav_missing = []
src_oob = []
for s in n_segs:
    need = int(math.ceil((s["trim_s"] + 0.4) * FPS))
    if s["frames"] < need or s["frames"] != need:
        need_ok = False
        errors.append("%s frames=%d need=%d" % (s["id"], s["frames"], need))
    if s["text"] != tts[s["id"]]["text"] or s["trim_wav"] != "%s_trim.wav" % s["id"]:
        errors.append("%s text/wav mismatch V4 tts" % s["id"])
    if not os.path.exists(os.path.join(ROOT, "解说配音", s["trim_wav"])):
        wav_missing.append(s["trim_wav"])
    ep = s["source"]["ep"]
    if not (0 <= s["source"]["start_frame"] < s["source"]["end_frame_excl"] <= ep_tot[ep]):
        src_oob.append(s["id"])
        errors.append("%s source OOB ep%02d" % (s["id"], ep))

o_info = []
entry_le_sub = True
o_v3_same = True
for s in o_segs:
    ep = s["source"]["ep"]
    if not (0 <= s["source"]["start_frame"] < s["source"]["end_frame_excl"] <= ep_tot[ep]):
        src_oob.append(s["id"])
        errors.append("%s source OOB ep%02d" % (s["id"], ep))
    ea = s.get("entry_audit", {})
    xa = s.get("exit_audit", {})
    ok = ea.get("entry_frame", 10**9) <= ea.get("subtitle_frame", -1)
    if not ok:
        entry_le_sub = False
        errors.append("%s entry > subtitle" % s["id"])
    if not ea or not xa:
        errors.append("%s missing audit" % s["id"])
    ref = v3_o.get(s["id"])
    same = bool(ref and s["source"] == ref["source"] and s["text"] == ref["text"]
                and s.get("entry_audit") == ref.get("entry_audit")
                and s.get("exit_audit") == ref.get("exit_audit"))
    if not same:
        o_v3_same = False
        errors.append("%s differs from V3 O (source/text/audit)" % s["id"])
    o_info.append({
        "id": s["id"], "ep": ep, "start_frame": s["source"]["start_frame"],
        "end_frame_excl": s["source"]["end_frame_excl"], "frames": s["frames"],
        "start_s": round(s["source"]["start_frame"] / FPS, 2),
        "end_s": round(s["source"]["end_frame_excl"] / FPS, 2),
        "entry_le_subtitle": ok, "margin_frames": xa.get("margin_frames"),
        "v3_same": same,
    })

last = segs[-1]
if not (last["type"] == "O" and last["source"]["ep"] == 23 and last["id"] == "O014"):
    errors.append("last segment not O014 ep23")
if wav_missing:
    errors.append("missing trim_wav: %s" % wav_missing)
if edl["total_frames"] != sum(s["frames"] for s in segs):
    errors.append("total_frames field mismatch")

# 全片同集源帧零重叠（N/N、N/O、O/O 全查）
ranges = {}
for s in segs:
    ranges.setdefault(s["source"]["ep"], []).append((s["source"]["start_frame"], s["source"]["end_frame_excl"], s["id"]))
overlaps = []
for ep, arr in ranges.items():
    arr.sort()
    for i in range(len(arr)):
        for j in range(i + 1, len(arr)):
            a0, a1, aid = arr[i]; b0, b1, bid = arr[j]
            if a1 > b0:
                overlaps.append("%s vs %s ep%02d [%d,%d)/[%d,%d)" % (aid, bid, ep, a0, a1, b0, b1))
if overlaps:
    errors.append("source overlaps: %s" % overlaps)

# V4 重点段衔接登记
by_id = {s["id"]: s for s in segs}
links = []
def chk(desc, cond):
    links.append({"check": desc, "ok": bool(cond)})
    if not cond:
        errors.append("linkage: " + desc)
chk("N013+N014 同 shot15 首尾相接覆盖 f680–844 不重叠", by_id["N013"]["source"]["end_frame_excl"] == by_id["N014"]["source"]["start_frame"] == 780)
chk("N030 f1281–1344 与 N031 f1347–1432 不重叠（gap 3 帧）", by_id["N030"]["source"]["end_frame_excl"] <= by_id["N031"]["source"]["start_frame"])
chk("N041 ep17 不撞 O012 f632–687 / N044 f0–128", by_id["N041"]["source"]["start_frame"] >= 128 and by_id["N044"]["source"]["end_frame_excl"] <= by_id["N041"]["source"]["start_frame"])
chk("N042 ep20 不撞 O011 f1414–1584", by_id["N042"]["source"]["end_frame_excl"] <= by_id["O011"]["source"]["start_frame"])
chk("N045 ep19 f635–746 单集内不撞", by_id["N045"]["source"]["end_frame_excl"] <= ep_tot[19])
chk("N046 ep21 f62–152 不撞 N047 ep21 f441–524 / 未用 ep22 O013 区间", by_id["N046"]["source"]["end_frame_excl"] <= by_id["N047"]["source"]["start_frame"] and by_id["N046"]["source"]["ep"] == 21)
chk("末段 O014 ep23 f1324–1413 停点不变", last["source"] == {"ep": 23, "start_frame": 1324, "end_frame_excl": 1413})

n_frames = sum(s["frames"] for s in n_segs)
o_frames = sum(s["frames"] for s in o_segs)
res = {
    "passed": len(errors) == 0,
    "version": "V4",
    "errors": errors,
    "warnings": warnings,
    "checks": {
        "segment_count": len(segs), "expected": 66,
        "note_count": "52N+14O=66（任务原写68段为算术笔误）",
        "N_count": len(n_segs), "O_count": len(o_segs),
        "out_start_contiguous": contig,
        "sum_frames": cur, "total_frames": edl["total_frames"], "total_s": edl["total_s"],
        "N_frames": n_frames, "O_frames": o_frames,
        "O_total_s": round(o_frames / FPS, 2), "O_share": round(o_frames / cur, 4),
        "last_segment": "%s ep%02d" % (last["id"], last["source"]["ep"]),
        "N_frames_all_ge_need": need_ok,
        "trim_wav_all_exist": len(wav_missing) == 0,
        "O_entry_le_subtitle": entry_le_sub,
        "O_all_same_as_V3": o_v3_same,
        "sources_in_ep_range": len(src_oob) == 0,
        "zero_source_overlap_all": len(overlaps) == 0,
        "overlaps": overlaps,
        "N_v3_reused": [s["id"] for s in n_segs if "V3 复用" in s.get("selected_reason", "")],
        "N_v4_reselected": [s["id"] for s in n_segs if "V4 重选" in s.get("selected_reason", "")],
        "O_ids": [s["id"] for s in o_segs],
        "linkage": links,
    },
    "O_frames": o_info,
}
with open(os.path.join(TMP, "EDL自检_V4.json"), "w", encoding="utf-8") as f:
    json.dump(res, f, ensure_ascii=False, indent=2)
print(json.dumps({"passed": res["passed"], "errors": errors, "warnings": warnings,
                  "checks": {k: v for k, v in res["checks"].items() if k not in ("linkage", "O_ids", "N_v3_reused", "N_v4_reselected")},
                  "N_v4_reselected": res["checks"]["N_v4_reselected"], "N_v3_reused_count": len(res["checks"]["N_v3_reused"]),
                  "linkage": links}, ensure_ascii=False, indent=1))
raise SystemExit(0 if res["passed"] else 1)
