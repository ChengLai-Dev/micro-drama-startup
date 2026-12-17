# -*- coding: utf-8 -*-
# EDL V2 自检：66 段 / 53N+13O / out_start 连续 / 总和=total_frames / N need 满足 /
# 源帧在集范围 / 末段 O ep23 / 13 O 齐全 / trim_wav 存在 / O 入点<=字幕亮帧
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
checks = {}

ep_tot = {}
for ep in range(1, 24):
    st = json.load(open(os.path.join(ROOT, "索引", "镜头表", "ep%02d.json" % ep), encoding="utf-8"))
    ep_tot[ep] = st["total_frames"]

if len(segs) != 66:
    errors.append("segment_count=%d != 66" % len(segs))
n_segs = [s for s in segs if s["type"] == "N"]
o_segs = [s for s in segs if s["type"] == "O"]
if len(n_segs) != 53:
    errors.append("N count=%d != 53" % len(n_segs))
if len(o_segs) != 13:
    errors.append("O count=%d != 13" % len(o_segs))

cur = 0
contig = True
for i, s in enumerate(segs):
    if s["out_start_frame"] != cur:
        contig = False
        errors.append("%s out_start=%d expected=%d" % (s["id"], s["out_start_frame"], cur))
    if s["source"]["end_frame_excl"] - s["source"]["start_frame"] != s["frames"]:
        errors.append("%s frames != source span" % s["id"])
    cur += s["frames"]
if cur != edl["total_frames"]:
    errors.append("sum frames=%d != total_frames=%d" % (cur, edl["total_frames"]))
if abs(edl["total_s"] - round(edl["total_frames"] / FPS, 2)) > 1e-6:
    errors.append("total_s mismatch")

need_ok = True
wav_missing = []
src_oob = []
n_need = {}
for s in n_segs:
    need = int(math.ceil((s["trim_s"] + 0.4) * FPS))
    n_need[s["id"]] = need
    if s["frames"] < need or s["frames"] != need:
        need_ok = False
        errors.append("%s frames=%d need=%d" % (s["id"], s["frames"], need))
    wav = os.path.join(ROOT, "解说配音", s["trim_wav"])
    if not os.path.exists(wav):
        wav_missing.append(s["trim_wav"])
    ep = s["source"]["ep"]
    if not (0 <= s["source"]["start_frame"] < s["source"]["end_frame_excl"] <= ep_tot[ep]):
        src_oob.append(s["id"])
        errors.append("%s source OOB ep%02d" % (s["id"], ep))
    if "V2" in edl["version"] and s["trim_wav"] != "%s_trim.wav" % s["id"]:
        errors.append("%s trim_wav name mismatch %s" % (s["id"], s["trim_wav"]))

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
        errors.append("%s missing entry/exit audit" % s["id"])
    o_info.append({
        "id": s["id"], "ep": ep, "start_frame": s["source"]["start_frame"],
        "end_frame_excl": s["source"]["end_frame_excl"], "frames": s["frames"],
        "start_s": round(s["source"]["start_frame"] / FPS, 2),
        "end_s": round(s["source"]["end_frame_excl"] / FPS, 2),
        "entry_le_subtitle": ok, "margin_frames": xa.get("margin_frames"),
        "v1_reuse": s.get("note", "").startswith("沿用V1"),
        "subtitle_frame": ea.get("subtitle_frame"), "subtitle_off_frame": xa.get("subtitle_off_frame"),
        "rms_gap_db_entry": ea.get("rms_gap_db"), "rms_gap_db_exit": xa.get("rms_gap_db"),
    })

last = segs[-1]
if not (last["type"] == "O" and last["source"]["ep"] == 23):
    errors.append("last segment not O ep23")
if any(m for m in wav_missing):
    errors.append("missing trim_wav: %s" % wav_missing)
if not edl["version"].startswith("V2"):
    errors.append("version not V2")
if edl["total_frames"] != sum(s["frames"] for s in segs):
    errors.append("total_frames field mismatch")

# 说明：N 与 O 同集区间重叠检查（仅登记，不判错：V1 同口径）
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
    warnings.append("N/O 源帧重叠登记: %s" % ", ".join(overlaps))

n_frames = sum(s["frames"] for s in n_segs)
o_frames = sum(s["frames"] for s in o_segs)
res = {
    "passed": len(errors) == 0,
    "version": "V2",
    "errors": errors,
    "warnings": warnings,
    "checks": {
        "segment_count": len(segs), "expected": 66,
        "N_count": len(n_segs), "O_count": len(o_segs),
        "out_start_contiguous": contig,
        "sum_frames": cur, "total_frames": edl["total_frames"], "total_s": edl["total_s"],
        "N_frames": n_frames, "O_frames": o_frames,
        "O_total_s": round(o_frames / FPS, 2), "O_share": round(o_frames / cur, 4),
        "last_segment": "%s ep%02d" % (last["id"], last["source"]["ep"]),
        "N_frames_all_ge_need": need_ok,
        "trim_wav_all_exist": len(wav_missing) == 0,
        "O_entry_le_subtitle": entry_le_sub,
        "sources_in_ep_range": len(src_oob) == 0,
        "O_ids": [s["id"] for s in o_segs],
        "O_v1_reused": [s["id"] for s in o_segs if s.get("note", "").startswith("沿用V1")],
        "O_v2_new": [s["id"] for s in o_segs if s.get("note", "").startswith("V2新增")],
    },
    "O_frames": o_info,
}
for fn in ("EDL自检_V2.json", "EDL自检.json"):
    with open(os.path.join(TMP, fn), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
print(json.dumps(res, ensure_ascii=False, indent=2))
raise SystemExit(0 if len(errors) == 0 else 1)
