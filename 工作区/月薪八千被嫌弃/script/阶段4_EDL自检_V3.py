# -*- coding: utf-8 -*-
# EDL V3 自检：68 段 / 54N+14O / out_start 连续 / 帧和=total_frames / N 全=need /
# 源帧在集范围 / trim_wav 全存在（V3 名）/ 末段 ep23 O / O 入点<=字幕亮帧 / 关键衔接
import json
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = os.path.join(ROOT, "中间产物")
FPS = 25
edl = json.load(open(os.path.join(TMP, "EDL_决策.json"), encoding="utf-8"))
segs = edl["segments"]
errors = []
warnings = []
ep_tot = {}
for ep in range(1, 24):
    st = json.load(open(os.path.join(ROOT, "索引", "镜头表", "ep%02d.json" % ep), encoding="utf-8"))
    ep_tot[ep] = st["total_frames"]

if edl.get("version") != "V3":
    errors.append("version != V3")
if len(segs) != 68:
    errors.append("segment_count=%d != 68" % len(segs))
n_segs = [s for s in segs if s["type"] == "N"]
o_segs = [s for s in segs if s["type"] == "O"]
if len(n_segs) != 54:
    errors.append("N count=%d != 54" % len(n_segs))
if len(o_segs) != 14:
    errors.append("O count=%d != 14" % len(o_segs))
if [s["id"] for s in segs] != ["N%03d" % i for i in range(1, 55)] and False:
    pass
if [s["id"] for s in o_segs] != ["O%03d" % i for i in range(1, 15)]:
    errors.append("O ids not sequential")
if [s["id"] for s in n_segs] != ["N%03d" % i for i in range(1, 55)]:
    errors.append("N ids not sequential")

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
    if s["frames"] != need:
        need_ok = False
        errors.append("%s frames=%d need=%d" % (s["id"], s["frames"], need))
    if s["trim_wav"] != "%s_trim.wav" % s["id"]:
        errors.append("%s trim_wav name %s" % (s["id"], s["trim_wav"]))
    if not os.path.exists(os.path.join(ROOT, "解说配音", s["trim_wav"])):
        wav_missing.append(s["trim_wav"])
    ep = s["source"]["ep"]
    if not (0 <= s["source"]["start_frame"] < s["source"]["end_frame_excl"] <= ep_tot[ep]):
        src_oob.append(s["id"])
        errors.append("%s source OOB ep%02d" % (s["id"], ep))

o_info = []
entry_le_sub = True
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
    o_info.append({
        "id": s["id"], "v2_id": s.get("v2_id"), "ep": ep,
        "start_frame": s["source"]["start_frame"], "end_frame_excl": s["source"]["end_frame_excl"],
        "frames": s["frames"], "start_s": round(s["source"]["start_frame"] / FPS, 2),
        "end_s": round(s["source"]["end_frame_excl"] / FPS, 2),
        "entry_le_subtitle": ok, "margin_frames": xa.get("margin_frames"),
        "subtitle_frame": ea.get("subtitle_frame"), "subtitle_off_frame": xa.get("subtitle_off_frame"),
        "rms_gap_db_entry": ea.get("rms_gap_db"), "rms_gap_db_exit": xa.get("rms_gap_db"),
        "note": s.get("note"),
    })

last = segs[-1]
if not (last["type"] == "O" and last["source"]["ep"] == 23):
    errors.append("last segment not O ep23")
if wav_missing:
    errors.append("missing trim_wav: %s" % wav_missing)
if edl["total_frames"] != sum(s["frames"] for s in segs):
    errors.append("total_frames field mismatch")

# V3 关键衔接检查
by_id = {s["id"]: s for s in segs}
links = []
def chk(desc, cond):
    links.append({"check": desc, "ok": bool(cond)})
    if not cond:
        errors.append("linkage: " + desc)
chk("V3 N010 ep01 f3010 <= V3 O002 start f3010 (无重叠)", by_id["N010"]["source"]["end_frame_excl"] <= by_id["O002"]["source"]["start_frame"])
chk("V3 N010 源在 ep01 内且不超镜尾", by_id["N010"]["source"]["end_frame_excl"] <= 3259)
chk("V3 N010 文本=而他们骂的这个人 刚走出咖啡店 电话就响了", by_id["N010"]["text"] == "而他们骂的这个人 刚走出咖啡店 电话就响了")
chk("V3 N011 源 ep02 f84–184 不撞 O003/O004", by_id["N011"]["source"]["end_frame_excl"] <= by_id["O003"]["source"]["start_frame"])
chk("V3 O003 ep02 f1173–1275 位于 N011 后、O004 f1278 前（间隔 3 帧）", by_id["N011"]["source"]["end_frame_excl"] <= by_id["O003"]["source"]["start_frame"] and by_id["O003"]["source"]["end_frame_excl"] <= by_id["O004"]["source"]["start_frame"])
chk("V3 N012 源 ep02 f539–575 与 O003/O004 无重叠", by_id["N012"]["source"]["end_frame_excl"] <= by_id["O003"]["source"]["start_frame"])
chk("V3 O004 = V2 O003 (ep02 f1278–1476)", by_id["O004"].get("v2_id") == "O003" and by_id["O004"]["source"] == {"ep": 2, "start_frame": 1278, "end_frame_excl": 1476})
chk("V3 O014 = V2 O013 末段 ep23 f1324–1413", last["v2_id"] == "O013" and last["source"] == {"ep": 23, "start_frame": 1324, "end_frame_excl": 1413})
chk("V3 O 全 14 个 id 与 V2 沿用关系齐备", all(s.get("v2_id") or s["id"] == "O003" for s in o_segs))

# N/O 同集源帧重叠登记
o_ranges = {}
for s in o_segs:
    o_ranges.setdefault(s["source"]["ep"], []).append((s["source"]["start_frame"], s["source"]["end_frame_excl"], s["id"]))
overlaps = []
for s in n_segs:
    ep = s["source"]["ep"]
    for a, b, oid in o_ranges.get(ep, []):
        if s["source"]["start_frame"] < b and a < s["source"]["end_frame_excl"]:
            overlaps.append("%s overlaps %s" % (s["id"], oid))
if overlaps:
    warnings.append("N/O 源帧重叠: %s" % ", ".join(overlaps))

n_frames = sum(s["frames"] for s in n_segs)
o_frames = sum(s["frames"] for s in o_segs)
res = {
    "passed": len(errors) == 0,
    "version": "V3",
    "errors": errors,
    "warnings": warnings,
    "checks": {
        "segment_count": len(segs), "expected": 68,
        "N_count": len(n_segs), "O_count": len(o_segs),
        "out_start_contiguous": contig,
        "sum_frames": cur, "total_frames": edl["total_frames"], "total_s": edl["total_s"],
        "N_frames": n_frames, "O_frames": o_frames,
        "O_total_s": round(o_frames / FPS, 2), "O_share": round(o_frames / cur, 4),
        "last_segment": "%s ep%02d" % (last["id"], last["source"]["ep"]),
        "N_frames_all_eq_need": need_ok,
        "trim_wav_all_exist": len(wav_missing) == 0,
        "O_entry_le_subtitle": entry_le_sub,
        "sources_in_ep_range": len(src_oob) == 0,
        "O_ids": [s["id"] for s in o_segs],
        "O_v2_reused_ids": [s["id"] for s in o_segs if s.get("v2_id")],
        "O_v3_new": ["O003"],
        "linkage": links,
    },
    "O_frames": o_info,
}
for fn in ("EDL自检_V3.json",):
    with open(os.path.join(TMP, fn), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
print(json.dumps({"passed": res["passed"], "errors": errors, "warnings": warnings,
                  "checks": {k: v for k, v in res["checks"].items() if k not in ("linkage", "O_ids", "O_v2_reused_ids")},
                  "linkage": links}, ensure_ascii=False, indent=1))
raise SystemExit(0 if res["passed"] else 1)
