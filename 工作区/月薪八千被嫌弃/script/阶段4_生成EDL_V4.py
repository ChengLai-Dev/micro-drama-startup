# -*- coding: utf-8 -*-
# 阶段4 生成 EDL V4（52 N + 14 O = 68 段）——按 V4 定稿/tts 最小增量：
#   O001–O014 全部沿用 V3 源帧/三证/entry/exit（仅重排 id/out_start，text 原样）；
#   N 按 V4 文本与 V3 N 同文本匹配复用源镜（frames 按 V4 trim_s 重算；实测全部 need==V3 帧数）；
#   仅文本改/新增的 10 个 N 重选源镜（SPECIAL_N），全部零重叠、无 bright。
import copy
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = os.path.join(ROOT, "中间产物")
_TOOLS = os.path.join(ROOT, "..", "..", "tools")
if os.path.isdir(_TOOLS) and os.path.abspath(_TOOLS) not in sys.path:
    sys.path.insert(0, os.path.abspath(_TOOLS))
from 剧配置 import load_profile  # noqa: E402
_PROFILE = load_profile(ROOT)
FPS = float(_PROFILE["fps"])

# V4 段序：N 编号 + 同 id O（V4 定稿表格顺序）
ORDER = [
    "N001", "O001", "N002", "N003", "N004", "N005", "N006", "N007", "N008", "N009",
    "N010", "O002", "N011", "O003", "N012", "O004", "N013", "N014", "N015", "O005",
    "N016", "O006", "N017", "N018", "N019", "N020", "N021", "O007", "N022", "N023",
    "N024", "N025", "O008", "N026", "N027", "N028", "N029", "N030", "N031", "N032",
    "O009", "N033", "N034", "N035", "N036", "N037", "O010", "N038", "N039", "N040",
    "N041", "N042", "O011", "N043", "N044", "O012", "N045", "N046", "N047", "N048",
    "O013", "N049", "N050", "N051", "N052", "O014",
]

# 重选源镜的 10 个 N（文本改动/新增）
SPECIAL_N = {
    "N013": (6, 680, 780, "V4 拆分新句 N013（他拿付款截图找她对质 她非但不删那条朋友圈）：ep06 对质场景 shot15（f680–844，164 帧，s0.61，L106）前 100 帧 f680–780；与 N014 同镜顺接"),
    "N014": (6, 780, 844, "V4 拆分新句 N014（还反咬截图是他事后伪造的）：ep06 同 shot15 后 64 帧 f780–844（紧接 N013，两者正好覆盖整镜 164 帧），零重叠"),
    "N018": (8, 1065, 1253, "V4 新句 N018（按流程由他这位产品线负责人主面 他提前向人事报备…）：ep08 shot18–20 连续三镜 f1065–1253（188 帧，沿用 V3 N017 起点顺延；避开 N017 f0–65，无 bright）"),
    "N019": (8, 1981, 2085, "V4 改句 N019（她转头还放话…）：ep08 shot34–35 f1981–2085（104 帧，沿用 V3 旧同句源镜起点顺延；避开 N018 f1065–1253，无 bright）"),
    "N041": (17, 1604, 1751, "V4 改句 N041（项目老板方总当场许诺…）：ep17 f1604–1751（147 帧，跨 shot29 尾 2 帧 + shot30–31 全段，收在 shot31 镜尾 f1751；V3 旧同句 N040 为 f1606–1717 长 111 不够，前移 2 帧补足；避开 O012 f632–687，无 bright）"),
    "N042": (20, 77, 177, "V4 改句 N042（这人平时很少露面 连北辰的赵总都得听他的意见）：ep20 shot1–2 f77–177（100 帧，沿用 V3 旧同句 N041 起点顺延；避开 O011 f1414–1584，无 bright）"),
    "N043": (16, 45, 112, "V4 新句 N043（她进了新公司还不忘发朋友圈嘲讽）：ep16 shot1 单镜 f45–112（67 帧，s0.00 无字幕，L107，无 bright；避开 N040 f306–421）"),
    "N044": (17, 0, 128, "V4 改句 N044（男人的兄弟刷到后拿来打趣他…）：ep17 shot0–4 f0–128（128 帧，沿用 V3 旧同段 N043 起点顺延；无 bright，避开 O012 f632–687 与 N041 f1604–1751）"),
    "N045": (19, 635, 746, "V4 改句 N045（当天下午 电话来了 两千万的项目等他晚上去把关）：ep19 shot11 尾 9 帧 + shot12 全 102 帧 f635–746（111 帧，收在 shot12 镜尾 f746；同 V3 旧 N046 电话段顺延，无 bright）"),
    "N046": (21, 62, 152, "V4 改句 N046（到了晚上 云上餐厅 她盛装迎向赵总）：ep21 shot1 单镜 f62–152（90 帧，同 V3 旧同句 N048 起点 f62 截取；s0.37，L142，无 bright；避开 O013 ep22 f1200–1467 与 N047 ep21 f441–524）"),
    "N031": (11, 1347, 1432, "V4 同文本 N031（她还嘴硬 谁发朋友圈还逐字较真），V3 沿用源镜 f1329–1414 与 V4 N030 f1281–1344 重叠 15 帧：改用同集相邻干净镜 ep11 shot28 全段 + shot29 前 18 帧 f1347–1432（85 帧，紧接 N030 终点 f1344 后 3 帧，避开 N030/N029，无 bright）"),
}


def main():
    v3 = json.load(open(os.path.join(TMP, "EDL_决策_V3.json"), encoding="utf-8"))
    v3n = [s for s in v3["segments"] if s["type"] == "N"]
    v3o = [s for s in v3["segments"] if s["type"] == "O"]
    v3n_by_text = {s["text"]: s for s in v3n}
    v3o_by_id = {s["id"]: s for s in v3o}
    tts = {s["id"]: s for s in json.load(open(os.path.join(ROOT, "解说配音", "tts_裁剪_V4.json"), encoding="utf-8"))["sentences"]}
    states = json.load(open(os.path.join(ROOT, "索引", "镜头字幕状态.json"), encoding="utf-8"))
    ep_tot = {}
    for ep in _PROFILE["episodes"]:
        ep_tot[ep] = json.load(open(os.path.join(ROOT, "索引", "镜头表", "ep%02d.json" % ep), encoding="utf-8"))["total_frames"]

    segs = []
    out_frame = 0
    for item in ORDER:
        if item.startswith("N"):
            nid = item
            t = tts[nid]
            trim_s = t["trim_s"]
            need = int(math.ceil((trim_s + 0.4) * FPS))
            if nid in SPECIAL_N:
                ep, st, en, why = SPECIAL_N[nid]
                if en - st != need:
                    raise RuntimeError("%s special span %d != need %d" % (nid, en - st, need))
                mode = "V4 重选"
            else:
                src = v3n_by_text.get(t["text"])
                if src is None:
                    raise RuntimeError("V4 N text unmatched V3: %s" % nid)
                src_s = src["source"]
                ep, st = src_s["ep"], src_s["start_frame"]
                en = st + need
                if en > src_s["end_frame_excl"]:
                    raise RuntimeError("%s need %d > V3 %s len %d" % (nid, need, src["id"], src["frames"]))
                why = "V4 同文本复用 V3 %s 源镜（ep%02d f%d 起连续 %d 帧；V3 长 %d 帧）" % (src["id"], ep, st, need, src["frames"])
                mode = "V3 复用"
            if not (0 <= st < en <= ep_tot[ep]):
                raise RuntimeError("%s source OOB" % nid)
            shots = states["ep%02d" % ep]["shots"]
            ov = [s for s in shots if s["end_frame_excl"] > st and s["start_frame"] < en]
            if any(s["bright_any"] for s in ov):
                raise RuntimeError("%s hits bright shot" % nid)
            shot_frames = [[s["index"], max(st, s["start_frame"]), min(en, s["end_frame_excl"])] for s in ov]
            wsum = sum(s["sub_frac"] * (min(en, s["end_frame_excl"]) - max(st, s["start_frame"])) for s in ov)
            avg = round(wsum / need, 2)
            lm = round(max(s["luma_max"] for s in ov), 1)
            seg = {
                "id": nid, "type": "N", "text": t["text"], "trim_wav": t["trim_wav"], "trim_s": trim_s,
                "frames": need, "out_start_frame": out_frame,
                "source": {"ep": ep, "start_frame": st, "end_frame_excl": en},
                "shot_count": len(shot_frames), "shot_frames": shot_frames,
                "sub_frac": avg, "luma_max": lm,
                "selected_reason": "%s（%s）；段长=ceil((trim_s+0.4)*25)=%d 帧；跨 %d 镜 %s；平均字幕占比 %.2f，luma_max %.1f，无 bright_any" % (
                    why, mode, need, len(shot_frames), str(shot_frames), avg, lm),
                "reason": "先词后画：%s" % t["text"],
                "entry_frame": st, "entry_time_s": round(st / FPS, 2),
                "exit_frame_excl": en, "exit_time_s": round(en / FPS, 2),
            }
            segs.append(seg)
            out_frame += need
        else:
            oid = item
            seg = copy.deepcopy(v3o_by_id[oid])
            seg["out_start_frame"] = out_frame
            seg["v3_id"] = oid
            oldnote = seg.get("note", "")
            seg["note"] = "沿用V3三证（V3 %s%s）" % (oid, "；" + oldnote if oldnote else "")
            segs.append(seg)
            out_frame += seg["frames"]

    # 全片 N/O 源帧零重叠检查（同集）
    ranges = {}
    for s in segs:
        ranges.setdefault(s["source"]["ep"], []).append((s["source"]["start_frame"], s["source"]["end_frame_excl"], s["id"]))
    overlaps = []
    for ep, arr in ranges.items():
        arr.sort()
        for i in range(len(arr)):
            for j in range(i + 1, len(arr)):
                a0, a1, aid = arr[i]
                b0, b1, bid = arr[j]
                if a1 > b0:
                    overlaps.append("%s vs %s ep%02d [%d,%d)/[%d,%d)" % (aid, bid, ep, a0, a1, b0, b1))
    if overlaps:
        raise RuntimeError("source overlaps: %s" % overlaps)

    n_segs = [s for s in segs if s["type"] == "N"]
    o_segs = [s for s in segs if s["type"] == "O"]
    total_frames = out_frame
    n_frames = sum(s["frames"] for s in n_segs)
    o_frames = sum(s["frames"] for s in o_segs)
    edl = {
        "version": "V4",
        "fps": FPS,
        "total_frames": total_frames,
        "total_s": round(total_frames / FPS, 2),
        "segment_count": len(segs),
        "generated_by": "script/阶段4_生成EDL_V4.py（V3→V4 最小增量）",
        "spec": "审核片/看片版 V4：52 N + 14 O = 66 段（用户口径 52N+14O=66；原写 68 段系按 V3 68 段误记）；先词后画；O001–O014 全部沿用 V3 源帧与三证；N 同文本复用 V3 源镜（V4 trim 重算 frames，实测全部一致），文本改动/新增 10 个 N（N013/N014/N018/N019/N041/N042/N043/N044/N045/N046）重选源镜，另 N031 因 V3 旧源与 N030 重叠 15 帧改用同集相邻干净镜 ep11 f1347–1432；全片同集 N/O 源帧零重叠；单轨 ASS 上置双字幕；发布版收尾（去字幕/铺BGM）不在本版",
        "segments": segs,
        "deletion_registry": v3.get("deletion_registry", []) + [
            {"candidate": "V3 N013「姑娘非但没删 还嘴硬说截图是后补的」/ V3 N017「按流程由产品线负责人主面 他提前报备…」/ V3 N018「她还在朋友圈放话…」/ V3 N040「老板许诺…」/ V3 N041「这人平时很少露面 连赵总…」/ V3 N042「可她不知道 那点得意…」/ V3 N043「朋友气得抱不平…」/ V3 N044「那天下午 他在咖啡店听一个女孩竞聘店长」/ V3 N045「女孩把排班和损耗讲得明明白白」/ V3 N046「电话来了…」/ V3 N047「女孩催他先去忙…」/ V3 N048「到了晚上 云上餐厅 姑娘盛装迎向赵总」", "type": "V3 解说句", "reason": "V4 阶段7硬缺陷回改：U1 拆成 N013–N014；F1 补「他这位产品线负责人/提前向人事报备」；B1 去「在朋友圈」；F2 补「项目老板方总/北辰的赵总」；F3 删 V3 旧 N042；F4 改 N043–N044 写清朋友圈嘲讽与兄弟打趣；F5 咖啡店女孩段压成 N045；F6 N046 改「她盛装迎向赵总」；其余按 V4 文本顺延"},
        ],
        "frame_ledger": {
            "N_count": len(n_segs), "O_count": len(o_segs),
            "N_frames": n_frames, "O_frames": o_frames,
            "total_frames": total_frames, "total_s": round(total_frames / FPS, 2),
            "tts_trim_total_s": round(sum(s["trim_s"] for s in n_segs), 2),
            "O_total_s": round(o_frames / FPS, 2),
            "O_share": round(o_frames / total_frames, 4),
            "delta_vs_v3_frames": total_frames - v3["total_frames"],
        },
    }
    if len(segs) != 66 or len(n_segs) != 52 or len(o_segs) != 14:
        raise RuntimeError("count mismatch %d/%d/%d" % (len(segs), len(n_segs), len(o_segs)))
    if [s["id"] for s in n_segs] != ["N%03d" % i for i in range(1, 53)]:
        raise RuntimeError("N ids sequential fail")
    if [s["id"] for s in o_segs] != ["O%03d" % i for i in range(1, 15)]:
        raise RuntimeError("O ids sequential fail")
    with open(os.path.join(TMP, "EDL_决策.json"), "w", encoding="utf-8") as f:
        json.dump(edl, f, ensure_ascii=False, indent=2)
    print("EDL V4 ->", os.path.join(TMP, "EDL_决策.json"))
    print("segs=%d N=%d O=%d total_frames=%d total_s=%.2f N_fr=%d O_fr=%d O_s=%.2f O_share=%.1f%% delta_vs_v3=%+d overlaps=0" % (
        len(segs), len(n_segs), len(o_segs), total_frames, total_frames / FPS, n_frames, o_frames, o_frames / FPS,
        100.0 * o_frames / total_frames, total_frames - v3["total_frames"]))
    for s in segs:
        src = s["source"]
        print("%s %s ep%02d f%4d-%4d fr=%3d out=%4d %s" % (s["id"], s["type"], src["ep"], src["start_frame"], src["end_frame_excl"], s["frames"], s["out_start_frame"], s["text"][:22]))


if __name__ == "__main__":
    main()
