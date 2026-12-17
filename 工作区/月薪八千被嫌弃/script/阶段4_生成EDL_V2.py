# -*- coding: utf-8 -*-
# 阶段4 生成 EDL V2（53 N + 13 O = 66 段）：先词后画；N 按剧情集自动选连续镜（避开 bright/短镜/O 区间）；
# 原 8 个 O 沿用 V1 精确入出帧与三证；新增 5 个 O 用实测三证（sub/rms/tile + 白芯/亮度复核）。
import json
import math
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = os.path.join(ROOT, "中间产物")
DING = os.path.join(TMP, "定帧")
FPS = 25

# ---------- V2 段落顺序（N 编号 + O 描述） ----------
ORDER = [
    ("N", 1), ("O", ("ep01", "52-58", 1)),
    ("N", 2), ("N", 3), ("N", 4), ("N", 5), ("N", 6), ("N", 7), ("N", 8), ("N", 9), ("N", 10),
    ("O", ("ep01", "122-124", 2)),
    ("N", 11),
    ("O", ("ep02", "51-57", 3)),
    ("N", 12), ("N", 13),
    ("O", ("ep07", "0-14", 4)),
    ("N", 14),
    ("O", ("ep07", "55-69", 5)),
    ("N", 15), ("N", 16), ("N", 17), ("N", 18), ("N", 19),
    ("O", ("ep09", "99-101", 6)),
    ("N", 20), ("N", 21), ("N", 22), ("N", 23),
    ("O", ("ep10", "79-85", 7)),
    ("N", 24), ("N", 25), ("N", 26), ("N", 27), ("N", 28), ("N", 29), ("N", 30),
    ("O", ("ep12", "52-59", 8)),
    ("N", 31), ("N", 32), ("N", 33), ("N", 34), ("N", 35),
    ("O", ("ep14", "55-57", 9)),
    ("N", 36), ("N", 37), ("N", 38), ("N", 39), ("N", 40),
    ("O", ("ep20", "56-62", 10)),
    ("N", 41), ("N", 42),
    ("O", ("ep17", "25-26", 11)),
    ("N", 43), ("N", 44), ("N", 45), ("N", 46), ("N", 47), ("N", 48), ("N", 49),
    ("O", ("ep22", "48-57", 12)),
    ("N", 50), ("N", 51), ("N", 52), ("N", 53),
    ("O", ("ep23", "53-56", 13)),
]

# ---------- 原 8 个 O：复用 V1 精确入出帧与三证 ----------
V1_O_MAP = {
    "ep01|52-58": "O001", "ep01|122-124": "O002", "ep02|51-57": "O003",
    "ep07|0-14": "O004", "ep10|79-85": "O005", "ep12|52-59": "O006",
    "ep22|48-57": "O007", "ep23|53-56": "O008",
}

# ---------- 新增 5 个 O（实测定帧） ----------
NEW_O = {
    "ep07|55-69": {
        "ep": 7, "start": 1387, "end": 1729,
        "text": "我刚刚应聘了北辰的公关部，211本科，四年大厂经验，进面试不过就是走个流程。等我入了职，像你这种底层技术岗，最好离我远一点",
        "reason": "苏婉炫耀进北辰公关部完整回合（单句，含56–57s句内换镜气口，不拼词）；入点 f1387（55.48s，预卷 8 帧 0.32s，同镜 shot31，f1387–1394 无口型无字幕）；首字幕亮帧 f1395（55.80s『我刚刚应聘了』）；末字幕最后可见 f1713，落幕 f1714（68.56s）；出点=落幕+15=f1729（69.16s），落于 shot37 反应镜，未撞下一声（『行』73.14s）。",
        "entry": {"subtitle_frame": 1395, "subtitle_time_s": 55.80, "entry_frame": 1387, "entry_time_s": 55.48,
                  "entry_le_subtitle": True, "prep_frames": 8, "prep_s": 0.32,
                  "prev_subtitle_off_frame": 1329, "prev_subtitle_off_s": 53.16,
                  "tile": "中间产物/定帧/V2_O_ep07_in_tile.jpg", "sub_json": "中间产物/定帧/V2_O_ep07_sub.json"},
        "exit": {"subtitle_off_frame": 1714, "subtitle_off_s": 68.56, "exit_frame_excl": 1729, "exit_time_s": 69.16,
                 "margin_frames": 15, "margin_s": 0.6, "tile": "中间产物/定帧/V2_O_ep07_out_tile.jpg", "restriction": ""},
    },
    "ep09|99-101": {
        "ep": 9, "start": 2483, "end": 2534,
        "text": "怎么是你？",
        "reason": "苏婉撞见主面是林北的惊愕短句；入点 f2483（99.32s，预卷 8 帧 0.32s，shot44 内，f2483–2490 无字幕）；首字幕亮帧 f2491（99.64s『怎么是你』）；末字幕肉眼复核可见至 f2518（100.72s，白芯工具因白闪洗白在 f2514 后漏检，逐帧 strip 复核），落幕 f2519（100.76s）；f2515–2527 原片转场白闪（峰 2522–2526，2528–2532 恢复）；出点=落幕+15=f2534（101.36s，白闪恢复后，未切峰值）。",
        "entry": {"subtitle_frame": 2491, "subtitle_time_s": 99.64, "entry_frame": 2483, "entry_time_s": 99.32,
                  "entry_le_subtitle": True, "prep_frames": 8, "prep_s": 0.32,
                  "prev_subtitle_off_frame": 2324, "prev_subtitle_off_s": 92.96,
                  "tile": "中间产物/定帧/V2_O_ep09_in_tile.jpg", "sub_json": "中间产物/定帧/V2_O_ep09_edge.json"},
        "exit": {"subtitle_off_frame": 2519, "subtitle_off_s": 100.76, "exit_frame_excl": 2534, "exit_time_s": 101.36,
                 "margin_frames": 15, "margin_s": 0.6, "tile": "中间产物/定帧/V2_O_ep09_out_tile.jpg",
                 "restriction": "尾段含原片转场白闪 f2515–2527（峰值 f2522–2526，f2528 起恢复）；末字幕至 f2518，出点取落幕后 15 帧=f2534，落于白闪完全恢复后的正常画面，未切峰值；余量 15 帧"},
    },
    "ep14|55-57": {
        "ep": 14, "start": 1382, "end": 1454,
        "text": "这位小姐，还请自重",
        "reason": "赵总/高管压回苏婉的完整句；入点 f1382（55.28s，预卷 8 帧 0.32s，前句字幕『不会改变评分』恰于 f1381 落幕后首帧，shot27 内）；首字幕亮帧 f1390（55.60s『这位小姐』）；字幕两段 f1390–1409 / f1420–1438；末字幕最后可见 f1438（57.52s），落幕 f1439（57.56s）；尾部原片转场白闪 f1434 起渐亮、f1440–1445 峰值、f1448 起恢复（f1454 luma 70 近常态）；出点=落幕+15=f1454（58.16s），位于白闪恢复后，未切峰值。",
        "entry": {"subtitle_frame": 1390, "subtitle_time_s": 55.60, "entry_frame": 1382, "entry_time_s": 55.28,
                  "entry_le_subtitle": True, "prep_frames": 8, "prep_s": 0.32,
                  "prev_subtitle_off_frame": 1382, "prev_subtitle_off_s": 55.28,
                  "tile": "中间产物/定帧/V2_O_ep14_in_tile.jpg", "sub_json": "中间产物/定帧/V2_O_ep14_sub.json"},
        "exit": {"subtitle_off_frame": 1439, "subtitle_off_s": 57.56, "exit_frame_excl": 1454, "exit_time_s": 58.16,
                 "margin_frames": 15, "margin_s": 0.6, "tile": "中间产物/定帧/V2_O_ep14_out_tile.jpg",
                 "restriction": "尾段含原片转场白闪 f1434 起渐亮、f1440–1445 峰值、f1448 起恢复；末字幕至 f1438，出点取落幕后 15 帧=f1454（已过恢复段、未切峰值）；余量 15 帧"},
    },
    "ep20|56-62": {
        "ep": 20, "start": 1414, "end": 1584,
        "text": "方总放心，技术您来判断，场面我来拿下",
        "reason": "苏婉向方总立军令状完整句；入点 f1414（56.56s，预卷 8 帧 0.32s，shot23 内，f1414–1421 无字幕）；首字幕亮帧 f1422（56.88s『方总放心』，亮背景白芯工具失效，逐帧边缘+目视复核）；中段字幕 f1422–1497『方总放心』+ f1509–1558 续行，经 f1530–1541 句内换行闪断；末字幕『我来拿下』肉眼可见至 f1568（62.72s，白闪洗白段内字幕仍可见），落幕 f1569（62.76s）；原片白闪 f1558 起渐亮、f1564–1568 峰值、f1572 后恢复；出点=落幕+15=f1584（63.36s，白闪恢复后，shot25 内），未撞下一句（ASR 62.64 后无台词）。",
        "entry": {"subtitle_frame": 1422, "subtitle_time_s": 56.88, "entry_frame": 1414, "entry_time_s": 56.56,
                  "entry_le_subtitle": True, "prep_frames": 8, "prep_s": 0.32,
                  "prev_subtitle_off_frame": 1358, "prev_subtitle_off_s": 54.32,
                  "tile": "中间产物/定帧/V2_O_ep20_in_tile.jpg", "sub_json": "中间产物/定帧/V2_O_ep20_edge.json"},
        "exit": {"subtitle_off_frame": 1569, "subtitle_off_s": 62.76, "exit_frame_excl": 1584, "exit_time_s": 63.36,
                 "margin_frames": 15, "margin_s": 0.6, "tile": "中间产物/定帧/V2_O_ep20_out_tile.jpg",
                 "restriction": "尾段撞原片白闪 f1558 起渐亮、f1564–1568 峰值、f1572 后恢复；末字幕/末字延伸至 f1568，为保末词完整不切半句，出点取落幕后 15 帧=f1584（已过白闪恢复段，未切峰值）；余量 15 帧"},
    },
    "ep17|25-26": {
        "ep": 17, "start": 632, "end": 687,
        "text": "你们根本不知道真相",
        "reason": "林北（北哥）画外音压场句，画面为手机聊天屏；入点 f632（25.28s，预卷 8 帧 0.32s，shot16 起 f631，入点避开切镜首帧 f631；f632–639 无字幕）；首字幕亮帧 f640（25.60s）；末字幕最后可见 f671（26.84s，白芯工具 f656–664 因暗背景/手机屏断检，边缘检测+逐帧 strip 复核连续），落幕 f672（26.88s）；出点=落幕+15=f687（27.48s，shot17 手机屏内），未撞下一句。",
        "entry": {"subtitle_frame": 640, "subtitle_time_s": 25.60, "entry_frame": 632, "entry_time_s": 25.28,
                  "entry_le_subtitle": True, "prep_frames": 8, "prep_s": 0.32,
                  "prev_subtitle_off_frame": None, "prev_subtitle_off_s": None,
                  "tile": "中间产物/定帧/V2_O_ep17_in_tile.jpg", "sub_json": "中间产物/定帧/V2_O_ep17_edge.json"},
        "exit": {"subtitle_off_frame": 672, "subtitle_off_s": 26.88, "exit_frame_excl": 687, "exit_time_s": 27.48,
                 "margin_frames": 15, "margin_s": 0.6, "tile": "中间产物/定帧/V2_O_ep17_out_tile.jpg", "restriction": ""},
    },
}

# ---------- N 段源镜规划：复用 V1 / 新选 ----------
# 复用 V1 N（V1 id），V2 所需帧数若 <= V1 帧数则沿用同起点截取前 need 帧
REUSE_V1_N = {
    "N001": "N001", "N002": "N002", "N003": "N003", "N004": "N004", "N005": "N005",
    "N006": "N006", "N007": "N007", "N008": "N008", "N009": "N009",
    "N012": "N013", "N013": "N014", "N014": "N015", "N015": "N017",
    "N017": "N020", "N018": "N021", "N019": "N022", "N020": "N023",
    "N021": "N024", "N022": "N025", "N023": "N026", "N024": "N027",
    "N025": "N028", "N026": "N029", "N027": "N030", "N028": "N031",
    "N029": "N032", "N030": "N033", "N031": "N034", "N032": "N035",
    "N033": "N036", "N034": "N037", "N036": "N039", "N037": "N040",
    "N038": "N041", "N039": "N042", "N040": "N043", "N041": "N046",
    "N042": "N047", "N043": "N049", "N044": "N050", "N045": "N051",
    "N046": "N053", "N047": "N054", "N048": "N055", "N049": "N056",
    "N050": "N057", "N051": "N058", "N052": "N059", "N053": "N060",
}
# 新选 / 重新选：ep + 限定搜索窗（内容对应剧情场次）
AUTO_N = {
    "N010": (1, (2700, 3010)),
    "N011": (2, (60, 210)),
    "N016": (8, (1000, 1300)),
    "N035": (14, (1241, 1382)),
}


def overlap(a0, a1, b0, b1):
    return a0 < b1 and b0 < a1


def main():
    v1_path = os.path.join(TMP, "EDL_决策.json")
    bak_path = os.path.join(TMP, "EDL_决策_V1.json")
    if not os.path.exists(bak_path):
        shutil.copyfile(v1_path, bak_path)
    v1 = json.load(open(bak_path, encoding="utf-8"))
    v1_by_id = {s["id"]: s for s in v1["segments"]}
    tts = {s["id"]: s for s in json.load(open(os.path.join(ROOT, "解说配音", "tts_裁剪_V2.json"), encoding="utf-8"))["sentences"]}
    states = json.load(open(os.path.join(ROOT, "索引", "镜头字幕状态.json"), encoding="utf-8"))
    shot_tables = {}
    for ep in range(1, 24):
        shot_tables[ep] = json.load(open(os.path.join(ROOT, "索引", "镜头表", "ep%02d.json" % ep), encoding="utf-8"))

    # O 区间（含新 O）——N 选段避开
    o_ranges = {}
    for key, o in NEW_O.items():
        o_ranges.setdefault(o["ep"], []).append((o["start"], o["end"]))
    for key, vid in V1_O_MAP.items():
        s = v1_by_id[vid]["source"]
        o_ranges.setdefault(s["ep"], []).append((s["start_frame"], s["end_frame_excl"]))

    def pick_auto(ep, need, restrict):
        shots = states["ep%02d" % ep]["shots"]
        total = shot_tables[ep]["total_frames"]
        r0 = max(0, restrict[0]); r1 = min(total, restrict[1])
        ex = o_ranges.get(ep, [])
        cands = []

        def valid(s):
            return (not s["bright_any"]) and s["len_frames"] >= 8

        # 单镜
        for s in shots:
            if not valid(s):
                continue
            a = max(s["start_frame"], r0); b = min(s["end_frame_excl"], r1)
            if b - a < need:
                continue
            if any(overlap(a, b, x0, x1) for x0, x1 in ex):
                continue
            for st in (a, b - need, a + (b - a - need) // 2):
                score = s["sub_frac"] * 20.0 + s["luma_max"] * 0.05
                cands.append((score, 1, st, st + need, [s]))
        # 连续 2–4 镜
        for i in range(len(shots)):
            for nsh in (2, 3, 4):
                grp = shots[i:i + nsh]
                if len(grp) < nsh or any(not valid(s) for s in grp):
                    continue
                a = max(grp[0]["start_frame"], r0); b = min(grp[-1]["end_frame_excl"], r1)
                if b - a < need:
                    continue
                # 段必须落在连续镜跨度内且不跨出 r1
                if any(overlap(a, b, x0, x1) for x0, x1 in ex):
                    continue
                for st in (a, b - need):
                    seg_end = st + need
                    # 统计实际跨镜
                    ov = []
                    wsum = 0.0; w = 0; lm = 0.0
                    for s in grp:
                        ia = max(st, s["start_frame"]); ib = min(seg_end, s["end_frame_excl"])
                        if ib > ia:
                            ov.append(s); wsum += s["sub_frac"] * (ib - ia); w += ib - ia; lm = max(lm, s["luma_max"])
                    if w != need:
                        continue
                    avg = wsum / w
                    score = avg * 20.0 + lm * 0.05 + 1.5 * (len(ov) - 1)
                    cands.append((score, len(ov), st, seg_end, ov))
        if not cands:
            raise RuntimeError("no candidate ep%02d need %d" % (ep, need))
        cands.sort(key=lambda c: (c[0], c[1], c[2]))
        score, nsh, st, en, ov = cands[0]
        shot_frames = [[s["index"], max(st, s["start_frame"]), min(en, s["end_frame_excl"])] for s in ov]
        wsum = 0.0; lm = 0.0
        for idx, a, b in shot_frames:
            s = next(x for x in ov if x["index"] == idx)
            wsum += s["sub_frac"] * (b - a); lm = max(lm, s["luma_max"])
        avg = round(wsum / (en - st), 2)
        return st, en, shot_frames, avg, round(lm, 1), round(score, 2)

    segs = []
    out_frame = 0
    o_id_map = {}
    for typ, val in ORDER:
        if typ == "N":
            nid = "N%03d" % val
            t = tts[nid]
            trim_s = t["trim_s"]
            need = int(math.ceil((trim_s + 0.4) * FPS))
            if nid in REUSE_V1_N:
                src_v1 = v1_by_id[REUSE_V1_N[nid]]
                ep = src_v1["source"]["ep"]
                st = src_v1["source"]["start_frame"]
                en = st + need
                if en > src_v1["source"]["end_frame_excl"]:
                    raise RuntimeError("reuse overflow %s" % nid)
                # 计算 shot 元数据
                shots = states["ep%02d" % ep]["shots"]
                ov = [s for s in shots if s["end_frame_excl"] > st and s["start_frame"] < en]
                shot_frames = [[s["index"], max(st, s["start_frame"]), min(en, s["end_frame_excl"])] for s in ov]
                wsum = sum(s["sub_frac"] * (min(en, s["end_frame_excl"]) - max(st, s["start_frame"])) for s in ov)
                avg = round(wsum / need, 2)
                lm = round(max(s["luma_max"] for s in ov), 1)
                reason_tag = "复用V1 %s 起点/场景，按 V2 句长截 %d 帧" % (REUSE_V1_N[nid], need)
            else:
                ep, restrict = AUTO_N[nid]
                st, en, shot_frames, avg, lm, score = pick_auto(ep, need, restrict)
                reason_tag = "V2 新选：剧情对应 ep%02d，搜索窗 %s 内避开 bright/短镜/O 区间，取连续源画面 score=%.2f" % (ep, str(restrict), score)
            seg = {
                "id": nid, "type": "N", "text": t["text"], "trim_wav": t["trim_wav"], "trim_s": trim_s,
                "frames": need, "out_start_frame": out_frame,
                "source": {"ep": ep, "start_frame": st, "end_frame_excl": en},
                "shot_count": len(shot_frames), "shot_frames": shot_frames,
                "sub_frac": avg, "luma_max": lm,
                "selected_reason": "%s；段长=ceil((trim_s+0.4)*25)=%d 帧；跨 %d 镜 %s；平均字幕占比 %.2f，luma_max %.1f，无 bright_any" % (
                    reason_tag, need, len(shot_frames), str(shot_frames), avg, lm),
                "reason": "先词后画：%s" % t["text"],
                "entry_frame": st, "entry_time_s": round(st / FPS, 2),
                "exit_frame_excl": en, "exit_time_s": round(en / FPS, 2),
            }
            segs.append(seg)
            out_frame += need
        else:
            ep_tag, rng, _ = val
            key = "%s|%s" % (ep_tag, rng)
            if key in V1_O_MAP:
                vid = V1_O_MAP[key]
                seg = json.loads(json.dumps(v1_by_id[vid], ensure_ascii=False))
                seg["v1_id"] = vid
                seg["note"] = "沿用V1三证（V1 %s）" % vid
                seg["out_start_frame"] = out_frame
                o_id_map[key] = seg["id"]
            else:
                d = NEW_O[key]
                ep = d["ep"]; st = d["start"]; en = d["end"]
                frames = en - st
                # 跨镜统计
                shots = shot_tables[ep]["shots"]
                ov = [s for s in shots if s["end_frame_excl"] > st and s["start_frame"] < en]
                # rms 片段
                feat = json.load(open(os.path.join(ROOT, "索引", "音画特征", "ep%02d.json" % ep), encoding="utf-8"))["rms50_db"]
                ea = dict(d["entry"]); xa = dict(d["exit"])
                def rms_min(a_s, b_s):
                    i0 = int(round(a_s / 0.05)); i1 = max(i0 + 1, int(round(b_s / 0.05)))
                    v = feat[i0:i1]
                    return round(float(min(v)), 1)
                ea["rms_gap_db"] = rms_min(ea["entry_time_s"], ea["subtitle_time_s"])
                xa["rms_gap_db"] = rms_min(xa["subtitle_off_s"], xa["exit_time_s"])
                ea["entry_le_subtitle"] = ea["entry_frame"] <= ea["subtitle_frame"]
                seg = {
                    "id": "", "type": "O", "text": d["text"], "frames": frames, "out_start_frame": out_frame,
                    "source": {"ep": ep, "start_frame": st, "end_frame_excl": en},
                    "shot_count": len(ov),
                    "selected_reason": "V2新增原声点 %s｜实测三证：sub/rms/逐帧tile + 白芯/暗描边/亮度复核（见 中间产物/定帧/O段三证表_V2_新增.md）" % ep_tag,
                    "reason": d["reason"], "reference_text": d["text"],
                    "entry_audit": ea, "exit_audit": xa,
                    "note": "V2新增，非沿用V1",
                }
                o_id_map[key] = True  # placeholder
                segs.append(seg)
                out_frame += frames
                continue
            segs.append(seg)
            out_frame += seg["frames"]

    # 重新按 V2 顺序编号 O001..O013
    oi = 0
    for seg in segs:
        if seg["type"] == "O":
            oi += 1
            seg["id"] = "O%03d" % oi

    total_frames = out_frame
    n_frames = sum(s["frames"] for s in segs if s["type"] == "N")
    o_frames = sum(s["frames"] for s in segs if s["type"] == "O")
    n_cnt = sum(1 for s in segs if s["type"] == "N")
    o_cnt = sum(1 for s in segs if s["type"] == "O")
    edl = {
        "version": "V2",
        "fps": FPS,
        "total_frames": total_frames,
        "total_s": round(total_frames / FPS, 2),
        "segment_count": len(segs),
        "generated_by": "script/阶段4_生成EDL_V2.py",
        "spec": "审核片 V2：53 N + 13 O = 66 段；先词后画，N 段原片静音+TTS，O 段原声全电平；原 8 个 O 沿用 V1 三证，新增 5 个 O 实测三证；单轨 ASS 上置双字幕；本版为审核片，未跑阶段7全帧机检",
        "segments": segs,
        "deletion_registry": v1.get("deletion_registry", []) + [
            {"candidate": "V1 N016「还放话要进大公司做公关 让他这种底层离远点」", "type": "V1 解说句", "reason": "V2 用新增 O005 ep07 55–69 苏婉原声替换（炫耀北辰公关部完整回合）"},
            {"candidate": "V1 N010「可他们谁也不知道 男人刚走出咖啡店 电话就响了」", "type": "V1 解说句", "reason": "V2 改为白描对照句 N010「而男人刚走出咖啡店 电话就响了」，去「谁也不知道」"},
            {"candidate": "V1 N012「男人只淡淡说了句」+ V1 N048「男人只淡淡一句 你们根本不知道真相」", "type": "V1 解说句", "reason": "V2 合并为 N011 后半句并以新增 O011 ep17 25–26 原声「你们根本不知道真相」直接接住"},
            {"candidate": "V1 N044「她补好口红 放话 技术您判断 场面我来拿下」/ V1 N045「技术型高管不擅长社交 这局她稳了」/ V1 N038「她还闹 被一句 这位小姐 还请自重 噎了回去」/ V1 N052「他说只是帮朋友看个数据」", "type": "V1 解说句", "reason": "V2 以新增 O006 ep09 99–101、O009 ep14 55–57、O010 ep20 56–62 原声替换对应解说转述，并精简铺垫句控制总时长"},
        ],
        "frame_ledger": {
            "N_count": n_cnt, "O_count": o_cnt,
            "N_frames": n_frames, "O_frames": o_frames,
            "total_frames": total_frames, "total_s": round(total_frames / FPS, 2),
            "tts_trim_total_s": sum(s["trim_s"] for s in segs if s["type"] == "N"),
            "O_total_s": round(o_frames / FPS, 2),
            "O_share": round(o_frames / total_frames, 4),
        },
    }
    with open(v1_path, "w", encoding="utf-8") as f:
        json.dump(edl, f, ensure_ascii=False, indent=2)
    print("EDL V2 ->", v1_path)
    print("segs=%d N=%d O=%d total_frames=%d total_s=%.2f O_frames=%d O_s=%.2f O_share=%.1f%%" % (
        len(segs), n_cnt, o_cnt, total_frames, total_frames / FPS, o_frames, o_frames / FPS, 100.0 * o_frames / total_frames))
    for s in segs:
        src = s["source"]
        print("%s %s ep%02d f%4d-%4d fr=%3d out=%4d %s" % (s["id"], s["type"], src["ep"], src["start_frame"], src["end_frame_excl"], s["frames"], s["out_start_frame"], s["text"][:26]))


if __name__ == "__main__":
    main()
