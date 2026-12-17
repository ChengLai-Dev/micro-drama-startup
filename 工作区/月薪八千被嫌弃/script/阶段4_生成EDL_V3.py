# -*- coding: utf-8 -*-
# 阶段4 生成 EDL V3（54 N + 14 O = 68 段）——相对 V2 最小增量：
#   前半：V2 N001–N009 沿用源镜（frames 按 V3 tts 重算）；V2 O001/O002 沿用；
#         V3 N010 新文本沿用 V2 N010 起始顺延截到 f3010；V3 N011 新句 ep02 f84–184；
#         V3 O003 新增 ep02 47–50 实测三证（f1173–1275）；V3 N012「男人只淡淡说了句」ep02 f539–575；
#         V2 O003 (ep02 51–57) 沿用三证顺延为 O004。
#   其余：V2 N012–N053 → V3 N013–N054；V2 O004–O013 → V3 O005–O014，源镜/三证/元数据全沿用，仅重排 id/out_start。
import copy
import json
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = os.path.join(ROOT, "中间产物")
FPS = 25


def main():
    v2 = json.load(open(os.path.join(TMP, "EDL_决策_V2.json"), encoding="utf-8"))
    if v2["version"] != "V2" or v2["segment_count"] != 66:
        raise RuntimeError("bad V2 backup")
    v2_by_id = {s["id"]: s for s in v2["segments"]}
    tts = {s["id"]: s for s in json.load(open(os.path.join(ROOT, "解说配音", "tts_裁剪_V3.json"), encoding="utf-8"))["sentences"]}
    states = json.load(open(os.path.join(ROOT, "索引", "镜头字幕状态.json"), encoding="utf-8"))
    shot_tables = {}
    for ep in range(1, 24):
        shot_tables[ep] = json.load(open(os.path.join(ROOT, "索引", "镜头表", "ep%02d.json" % ep), encoding="utf-8"))

    # V3 顺序：N/O 类型序列
    ORDER = [
        "O001", "N001", "N002", "N003", "N004", "N005", "N006", "N007", "N008", "N009",
        "N010", "O002", "N011", "O003", "N012", "O004",
    ]
    # 其后按 V3 N013–N054 / O005–O014 交替顺序与原 V2 一致：直接由 V2 段序顺延（V2 N012 起→V3 N013；V2 O004→V3 O005）
    tail = []
    for s in v2["segments"]:
        if s["type"] == "N" and int(s["id"][1:]) >= 12:
            nid = int(s["id"][1:]) + 1
            tail.append(("N", "N%03d" % nid, s["id"]))
        elif s["type"] == "O" and int(s["id"][1:]) >= 4:
            oid = int(s["id"][1:]) + 1
            tail.append(("O", "O%03d" % oid, s["id"]))
    # 校验 V3 id 序列
    v3_n = [x[1] for x in [("N", o) for o in ORDER] if False]  # placeholder
    all_n = [o for o in ORDER if o.startswith("N")] + [x[1] for x in tail if x[0] == "N"]
    all_o = [o for o in ORDER if o.startswith("O")] + [x[1] for x in tail if x[0] == "O"]
    if all_n != ["N%03d" % i for i in range(1, 55)]:
        raise RuntimeError("N id order mismatch: %s" % all_n[:20])
    if all_o != ["O%03d" % i for i in range(1, 15)]:
        raise RuntimeError("O id order mismatch: %s" % all_o)

    # V3 新增/变化 N 源镜
    SPECIAL_N = {
        "N010": {"ep": 1, "start": 2915, "end": 3010,
                 "reason": "V3 新文本（而他们骂的这个人 刚走出咖啡店 电话就响了）：沿用 V2 N010 起点 ep01 f2915，按 V3 帧数 95 顺延至 f3010（跨 shot69 2915–2972 无字幕 + shot70 2972–2997 无字幕 + shot71 2997–3010 无字幕前段），不超 ep01 f3128 镜尾，出帧恰接 V2 O002 入点 f3010 不重叠；无 bright_any"},
        "N011": {"ep": 2, "start": 84, "end": 184,
                 "reason": "V3 新增换场句（转眼到了公司 兄弟把那条朋友圈递到他面前）：选 ep02 公司场景 shot2（f84–208，单镜 124 帧，luma_max 157.7，无 bright_any）前 100 帧 f84–184；避开 ep02 后半 O003/O004 区间"},
        "N012": {"ep": 2, "start": 539, "end": 575,
                 "reason": "V3 台本『男人只淡淡说了句』：沿用 V1 N012/V2 同句源镜 ep02 shot9 f539–575（单镜 36 帧，luma_max 166.3，无 bright_any），位于赵刚原声 O003 f1173–1275 之前、与后接 O004 f1278 不重叠"},
    }

    NEW_O = {
        "id": "O003", "ep": 2, "start": 1173, "end": 1275,
        "text": "我这就把付款记录和你的截图一起甩出去，让她当场社死",
        "reason": "赵刚（兄弟）笑着起哄原声整句（V3 新增）：入点 f1173（46.92s，预卷 8 帧 0.32s，shot24 内近景无字幕）；首字幕亮帧 f1181（47.24s，切 shot25 宽景同帧亮『我这就把付款记录』，工具白芯从 f1182 检到、逐帧 strip 复核 f1181 已亮）；ASR 47.18–50.36，字幕换行续至末字『让她当场社死』f1259（50.36s），落幕 f1260（50.40s，切林北反应镜）；出点=落幕+15=f1275（51.00s，林北反应镜内），距下一句 O004 入点 f1278 仅 3 帧、下一声 ASR 51.28s（f1282）不撞；无白闪。",
        "entry": {"subtitle_frame": 1181, "subtitle_time_s": 47.24, "entry_frame": 1173, "entry_time_s": 46.92,
                  "entry_le_subtitle": True, "prep_frames": 8, "prep_s": 0.32,
                  "prev_subtitle_off_frame": 1137, "prev_subtitle_off_s": 45.48,
                  "tile": "中间产物/定帧/V3_O_ep02_in_tile.jpg", "sub_json": "中间产物/定帧/V3_O_ep02_sub.json"},
        "exit": {"subtitle_off_frame": 1260, "subtitle_off_s": 50.40, "exit_frame_excl": 1275, "exit_time_s": 51.00,
                 "margin_frames": 15, "margin_s": 0.6, "tile": "中间产物/定帧/V3_O_ep02_out_tile.jpg", "restriction": ""},
    }

    segs = []
    out_frame = 0
    feat_cache = {}
    for item in ORDER + tail:
        if isinstance(item, str) and item.startswith("N"):
            nid = item
            t = tts[nid]
            trim_s = t["trim_s"]
            need = int(math.ceil((trim_s + 0.4) * FPS))
            if nid in SPECIAL_N:
                sp = SPECIAL_N[nid]
                ep, st, en = sp["ep"], sp["start"], sp["end"]
                if en - st != need:
                    raise RuntimeError("%s special len %d != need %d" % (nid, en - st, need))
                reason = sp["reason"]
            elif nid <= "N009":
                src = v2_by_id[nid]["source"]
                ep, st, en = src["ep"], src["start_frame"], src["start_frame"] + need
                if en > src["end_frame_excl"]:
                    raise RuntimeError("%s need %d > V2 len" % (nid, need))
                reason = "沿用 V2 %s 源镜起点（ep%02d f%d 起连续 %d 帧；V2 原长 %d 帧）" % (nid, ep, st, need, v2_by_id[nid]["frames"])
            else:
                v2id = "N%03d" % (int(nid[1:]) - 1)
                src = v2_by_id[v2id]["source"]
                ep, st, en = src["ep"], src["start_frame"], src["start_frame"] + need
                if en > src["end_frame_excl"]:
                    raise RuntimeError("%s need %d > V2 %s len %d" % (nid, need, v2id, v2_by_id[v2id]["frames"]))
                reason = "沿用 V2 %s 源镜起点（V2 %s ep%02d f%d 起连续 %d 帧；V2 原长 %d 帧）" % (v2id, v2id, ep, st, need, v2_by_id[v2id]["frames"])
            shots = states["ep%02d" % ep]["shots"]
            ov = [s for s in shots if s["end_frame_excl"] > st and s["start_frame"] < en]
            shot_frames = [[s["index"], max(st, s["start_frame"]), min(en, s["end_frame_excl"])] for s in ov]
            wsum = sum(s["sub_frac"] * (min(en, s["end_frame_excl"]) - max(st, s["start_frame"])) for s in ov)
            avg = round(wsum / need, 2)
            lm = round(max(s["luma_max"] for s in ov), 1)
            if any(s["bright_any"] for s in ov):
                raise RuntimeError("%s hits bright shot" % nid)
            seg = {
                "id": nid, "type": "N", "text": t["text"], "trim_wav": t["trim_wav"], "trim_s": trim_s,
                "frames": need, "out_start_frame": out_frame,
                "source": {"ep": ep, "start_frame": st, "end_frame_excl": en},
                "shot_count": len(shot_frames), "shot_frames": shot_frames,
                "sub_frac": avg, "luma_max": lm,
                "selected_reason": "%s；段长=ceil((trim_s+0.4)*25)=%d 帧；跨 %d 镜 %s；平均字幕占比 %.2f，luma_max %.1f，无 bright_any" % (
                    reason, need, len(shot_frames), str(shot_frames), avg, lm),
                "reason": "先词后画：%s" % t["text"],
                "entry_frame": st, "entry_time_s": round(st / FPS, 2),
                "exit_frame_excl": en, "exit_time_s": round(en / FPS, 2),
            }
            segs.append(seg)
            out_frame += need
        elif isinstance(item, str) and item.startswith("O"):
            oid = item
            if oid == "O003":
                d = NEW_O
                ep, st, en = d["ep"], d["start"], d["end"]
                frames = en - st
                if ep not in feat_cache:
                    feat_cache[ep] = json.load(open(os.path.join(ROOT, "索引", "音画特征", "ep%02d.json" % ep), encoding="utf-8"))["rms50_db"]
                feat = feat_cache[ep]
                ea = copy.deepcopy(d["entry"]); xa = copy.deepcopy(d["exit"])
                def rmin(a_s, b_s):
                    i0 = int(round(a_s / 0.05)); i1 = max(i0 + 1, int(round(b_s / 0.05)))
                    return round(float(min(feat[i0:i1])), 1)
                ea["rms_gap_db"] = rmin(ea["entry_time_s"], ea["subtitle_time_s"])
                xa["rms_gap_db"] = rmin(xa["subtitle_off_s"], xa["exit_time_s"])
                shots = shot_tables[ep]["shots"]
                ov = [s for s in shots if s["end_frame_excl"] > st and s["start_frame"] < en]
                seg = {
                    "id": oid, "type": "O", "text": d["text"], "frames": frames, "out_start_frame": out_frame,
                    "source": {"ep": ep, "start_frame": st, "end_frame_excl": en},
                    "shot_count": len(ov),
                    "selected_reason": "V3新增原声点 ep02 47–50｜实测三证：sub/rms/逐帧tile + 逐帧 strip 目视复核（见 中间产物/定帧/O段三证表_V3_新增.md）",
                    "reason": d["reason"], "reference_text": d["text"],
                    "entry_audit": ea, "exit_audit": xa, "note": "V3新增（非沿用）",
                }
                segs.append(seg)
                out_frame += frames
            else:
                if oid == "O004":
                    v2id = "O003"
                elif int(oid[1:]) >= 5:
                    v2id = "O%03d" % (int(oid[1:]) - 1)
                else:
                    v2id = oid
                seg = copy.deepcopy(v2_by_id[v2id])
                oldnote = seg.get("note", "")
                seg["v2_id"] = v2id
                seg["id"] = oid
                seg["out_start_frame"] = out_frame
                if oldnote.startswith("沿用V1"):
                    seg["note"] = "沿用V2三证（V2 %s；%s）" % (v2id, oldnote)
                elif oldnote.startswith("V2新增"):
                    seg["note"] = "沿用V2三证（V2 %s）" % v2id
                else:
                    seg["note"] = "沿用V2三证（V2 %s）" % v2id
                segs.append(seg)
                out_frame += seg["frames"]
        else:
            typ, new_id, v2id = item
            if typ == "N":
                nid = new_id
                t = tts[nid]
                trim_s = t["trim_s"]
                need = int(math.ceil((trim_s + 0.4) * FPS))
                src = v2_by_id[v2id]["source"]
                ep, st, en = src["ep"], src["start_frame"], src["start_frame"] + need
                if en > src["end_frame_excl"]:
                    raise RuntimeError("%s need %d > V2 %s len %d" % (nid, need, v2id, v2_by_id[v2id]["frames"]))
                shots = states["ep%02d" % ep]["shots"]
                ov = [s for s in shots if s["end_frame_excl"] > st and s["start_frame"] < en]
                shot_frames = [[s["index"], max(st, s["start_frame"]), min(en, s["end_frame_excl"])] for s in ov]
                wsum = sum(s["sub_frac"] * (min(en, s["end_frame_excl"]) - max(st, s["start_frame"])) for s in ov)
                avg = round(wsum / need, 2)
                lm = round(max(s["luma_max"] for s in ov), 1)
                reason = "沿用 V2 %s 源镜起点（V2 %s ep%02d f%d 起连续 %d 帧；V2 原长 %d 帧）" % (v2id, v2id, ep, st, need, v2_by_id[v2id]["frames"])
                seg = {
                    "id": nid, "type": "N", "text": t["text"], "trim_wav": t["trim_wav"], "trim_s": trim_s,
                    "frames": need, "out_start_frame": out_frame,
                    "source": {"ep": ep, "start_frame": st, "end_frame_excl": en},
                    "shot_count": len(shot_frames), "shot_frames": shot_frames,
                    "sub_frac": avg, "luma_max": lm,
                    "selected_reason": "%s；段长=ceil((trim_s+0.4)*25)=%d 帧；跨 %d 镜 %s；平均字幕占比 %.2f，luma_max %.1f，无 bright_any" % (
                        reason, need, len(shot_frames), str(shot_frames), avg, lm),
                    "reason": "先词后画：%s" % t["text"],
                    "entry_frame": st, "entry_time_s": round(st / FPS, 2),
                    "exit_frame_excl": en, "exit_time_s": round(en / FPS, 2),
                }
                segs.append(seg)
                out_frame += need
            else:
                oid = new_id
                v2id = v2id if v2id else ("O%03d" % (int(oid[1:]) - 1))
                seg = copy.deepcopy(v2_by_id[v2id])
                oldnote = seg.get("note", "")
                seg["v2_id"] = v2id
                seg["id"] = oid
                seg["out_start_frame"] = out_frame
                if oldnote.startswith("沿用V1"):
                    seg["note"] = "沿用V2三证（V2 %s；%s）" % (v2id, oldnote)
                else:
                    seg["note"] = "沿用V2三证（V2 %s）" % v2id
                segs.append(seg)
                out_frame += seg["frames"]

    total_frames = out_frame
    n_frames = sum(s["frames"] for s in segs if s["type"] == "N")
    o_frames = sum(s["frames"] for s in segs if s["type"] == "O")
    n_cnt = sum(1 for s in segs if s["type"] == "N")
    o_cnt = sum(1 for s in segs if s["type"] == "O")
    edl = {
        "version": "V3",
        "fps": FPS,
        "total_frames": total_frames,
        "total_s": round(total_frames / FPS, 2),
        "segment_count": len(segs),
        "generated_by": "script/阶段4_生成EDL_V3.py（最小增量：V2→V3）",
        "spec": "审核片 V3：54 N + 14 O = 68 段；先词后画；相对 V2 仅改开头电话/兄弟段（N010 新文本、N011 新增、O003 ep02 47–50 新增、N012 男人只淡淡说了句、O004=原 V2 O003 ep02 51–57），其余 N/O 源镜与三证全部沿用 V2；单轨 ASS 上置双字幕；本版为审核片，未跑阶段7全帧机检",
        "segments": segs,
        "deletion_registry": v2.get("deletion_registry", []) + [
            {"candidate": "V2 N010「而男人刚走出咖啡店 电话就响了」", "type": "V2 解说句", "reason": "V3 改写为「而他们骂的这个人 刚走出咖啡店 电话就响了」，源镜沿用 V2 N010 起点按新句长 95 帧顺延至 ep01 f3010"},
            {"candidate": "V2 N011「兄弟气得要把付款记录甩出去 男人只淡淡说了句」", "type": "V2 解说句", "reason": "V3 拆为 N011 换场句（转眼到了公司 兄弟把那条朋友圈递到他面前）＋新增赵刚原声 O003 ep02 47–50「我这就把付款记录和你的截图一起甩出去，让她当场社死」＋N012「男人只淡淡说了句」＋沿用 ep02 51–57 林北原声 O004；台本按原声实况去「气得」"},
        ],
        "frame_ledger": {
            "N_count": n_cnt, "O_count": o_cnt,
            "N_frames": n_frames, "O_frames": o_frames,
            "total_frames": total_frames, "total_s": round(total_frames / FPS, 2),
            "tts_trim_total_s": round(sum(s["trim_s"] for s in segs if s["type"] == "N"), 2),
            "O_total_s": round(o_frames / FPS, 2),
            "O_share": round(o_frames / total_frames, 4),
            "delta_vs_v2_frames": total_frames - v2["total_frames"],
        },
    }
    if len(segs) != 68 or n_cnt != 54 or o_cnt != 14:
        raise RuntimeError("count mismatch %d %d %d" % (len(segs), n_cnt, o_cnt))
    with open(os.path.join(TMP, "EDL_决策.json"), "w", encoding="utf-8") as f:
        json.dump(edl, f, ensure_ascii=False, indent=2)
    print("EDL V3 ->", os.path.join(TMP, "EDL_决策.json"))
    print("segs=%d N=%d O=%d total_frames=%d total_s=%.2f N_fr=%d O_fr=%d O_s=%.2f O_share=%.1f%% delta_vs_v2=%+d" % (
        len(segs), n_cnt, o_cnt, total_frames, total_frames / FPS, n_frames, o_frames, o_frames / FPS,
        100.0 * o_frames / total_frames, total_frames - v2["total_frames"]))
    for s in segs:
        src = s["source"]
        print("%s %s ep%02d f%4d-%4d fr=%3d out=%4d %s" % (s["id"], s["type"], src["ep"], src["start_frame"], src["end_frame_excl"], s["frames"], s["out_start_frame"], s["text"][:24]))


if __name__ == "__main__":
    main()
