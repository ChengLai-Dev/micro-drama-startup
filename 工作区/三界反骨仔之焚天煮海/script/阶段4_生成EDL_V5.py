# -*- coding: utf-8 -*-
# 阶段4 生成 EDL V5（《三界反骨仔之焚天煮海》老头挽歌版中段重写）：
#   先词后画：N 段长 = ceil((trim_s + 0.4) * 30)，逐句指定源窗口（校验不越界、不碰亮镜、同集与 O/N 零重叠）；
#   O 段沿用已核验三证源帧（ep27 / ep07 / ep25 / ep29 / ep30）。
import json
import math
import os
import math as _m

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = os.path.join(ROOT, "中间产物")
FPS = 30

# O 段（按出场顺序 O001..O005）
O_SPEC = [
    {
        "id": "O001", "ep": 27, "S": 1884, "E": 1994,
        "text": "什么！／这是我的挽歌！？",
        "subtitle_frame": 1884, "last_subtitle_end": 1993,
        "note": "ep27 小君（少彦名）「什么！」「这是我的挽歌！？」：源帧 [1884,1994) 入 62.80s；入点=字幕亮帧 f1884 同镜；出点 f1994=切镜边界（源镜头 #17 尾，constrained 无余量，下一镜即老头解释，气口留白）。",
    },
    {
        "id": "O002", "ep": 7, "S": 2746, "E": 2979,
        "text": "不用我一个个揪出来杀／你们自己跳出来找死／不是很懂事吗？",
        "subtitle_frame": 2764, "last_subtitle_end": 2962,
        "note": "ep07 新天帝放话：源帧 [2746,2979) 入 91.53s 出 99.30s；首字幕亮帧 f2764（预卷 18f=0.6s）；末字幕落幕 f2962（出口余量 17f≥15f）；4 镜。",
    },
    {
        "id": "O003", "ep": 25, "S": 1685, "E": 1807,
        "text": "我派出神将突入敌阵／现已占其都城",
        "subtitle_frame": 1696, "last_subtitle_end": 1791,
        "note": "ep25 新天帝沙盘前：源帧 [1685,1807) 入 56.17s 出 60.23s（烧录字幕是“占”不是“战”）；首字幕亮帧 f1696（预卷 11f=0.37s）；末字幕 f1791（出口余量 15f）；归一 1920 宽后逐帧白芯实测。",
    },
    {
        "id": "O004", "ep": 29, "S": 2146, "E": 2391,
        "text": "吾掌握苇原，欲王则王，何需封哉！／速告汝君／我将遣兵屠你东南沿岸！／父亲不可！",
        "subtitle_frame": 2169, "last_subtitle_end": 2367,
        "note": "ep29 国主掷盔拒封：源帧 [2146,2391) 入 71.53s 出 79.70s；首字幕亮帧 f2169（预卷 23f=0.77s）；末字幕 f2367 后余量 24f；是“掌握”不是“吾等据”。",
    },
    {
        "id": "O005", "ep": 30, "S": 2927, "E": 3520,
        "text": "少彦名大人／那首挽歌／请再让我看一眼＋挽歌：尘缘离本境 浮浪向荒溟 一去无归返 客殁外庭汀",
        "subtitle_frame": 2936, "last_subtitle_end": 3456,
        "note": "ep30 求看挽歌＋挽歌四句：源帧 [2927,3520) 入 97.57s 出 117.33s（黑场前，出点避淡出）；首字幕亮帧 f2936（预卷 9f=0.3s）；挽歌四句逐句浮现至 116s 后纸笺飞向天；是“荒溟”不是“荒滨”。",
    },
]

# N 段画面窗口：num -> (ep, start, max_end_excl, why)
# 开场 1–20 按解说内容逐句配镜（V5.1 修正：旧版 1–18 顺切 ep27 f0–1808，前 7 秒只有行军空镜没有老头 -> 重排）
N_SPEC = {
    1: (29, 364, 486, "ep29#4 阵前国主与少彦名正脸（单镜；开场第 1 帧见老头披甲带兵）"),
    2: (27, 1319, 1450, "ep27#13 老头在沙盘/地图前（单镜）"),
    3: (27, 896, 971, "ep27#10 诗笺＋茶杯特写（单镜）"),
    4: (27, 337, 414, "ep27#4 老头低头看诗笺·大国主名卡（单镜）"),
    5: (27, 419, 463, "ep27#5 诗笺特写（单镜）"),
    6: (27, 993, 1068, "ep27#11 老头凝重（单镜）"),
    7: (27, 1498, 1609, "ep27#14 老头侧脸望地图：没想到竟是挽歌（单镜）"),
    8: (27, 1612, 1712, "ep27#15 少彦名：晴明占卜很准 → #16 老头听（2镜 72/28）"),
    9: (27, 1080, 1212, "ep27#11 老头放纸后淡定（单镜）"),
    10: (27, 1214, 1292, "ep27#12 白头发年轻人（少彦名）近景（单镜）"),
    11: (27, 0, 95, "ep27#0 军营士兵整装（单镜）"),
    12: (27, 95, 183, "ep27#0 军营→#1 士兵列阵（续镜，1 处自然切）"),
    13: (27, 183, 276, "ep27#1 军营→#2 军帐内景（续镜，1 处自然切）"),
    14: (27, 464, 608, "ep27#6 少彦名指斥恼了 → #7 老头听（2镜 90/54）"),
    15: (27, 606, 726, "ep27#7 老头端茶碗认了：是我散的（单镜；与 N14 重叠 2 帧）"),
    16: (27, 726, 862, "ep27#8 少彦名急 → #9 帐内宽景（2镜 40/96）"),
    17: (27, 1712, 1814, "ep27#16 老头：是啊 所以我不敢测自己的（单镜）"),
    18: (27, 1814, 1866, "ep27#16 老头：而是让他先给你占卜了一下（单镜，O001 前）"),
    19: (27, 1994, 2126, "ep27#18 揭晓后老头躬身解释 → #19（2镜 88/44，接 O001 尾）"),
    20: (27, 2126, 2272, "ep27#19 老头：我怕你死在外面 → #20 少彦名攥纸（2镜 87/59）"),
    21: (28, 2588, 2702, "ep28#31 士兵列阵开拔（单镜）"),
    22: (28, 560, 680, "ep28#7 少彦名持诗笺沉脸（单镜）"),
    23: (28, 697, 805, "ep28#8 少彦名：对方冷静得反常（单镜）"),
    24: (28, 1195, 1303, "ep28#13 少彦名：局势会很惨烈（单镜）"),
    25: (28, 1309, 1391, "ep28#14 少彦名：刚传来的情报（单镜）"),
    26: (28, 1453, 1558, "ep28#16 卷轴展开 大本营失守 → #17 老头看卷轴（2镜 71/34）"),
    27: (28, 1558, 1651, "ep28#17 老头震惊 → #18 回军（2镜 28/65，续 N26）"),
    28: (28, 1856, 1945, "ep28#23 溪边收整（无字幕，单镜）"),
    29: (29, 1600, 1703, "ep29#18 阵前国主与少彦名听封（单镜）"),
    30: (29, 544, 632, "ep29#5 阵前国主（单镜）"),
    31: (29, 161, 260, "ep29#2 军阵前 国主与少彦名（单镜）"),
    32: (29, 20, 107, "ep29#0 天际异界光幕（单镜）"),
    33: (7, 0, 91, "ep07#0 新天帝训话开场（单镜）"),
    34: (25, 201, 311, "ep25#3 天庭仙山 年轻新天帝饮茶近景（单镜）"),
    35: (7, 2308, 2415, "ep07#36 张伟得意 → #37 老神叫阵（2镜 76/31）"),
    36: (7, 391, 512, "ep07#7 新天帝携白发女子/蓝脸神仙现身 → #8（2镜 95/26）"),
    37: (8, 218, 288, "ep08#2 新天帝立于村中看百姓（单镜）"),
    38: (7, 1799, 1892, "ep07#30 天旨 → #31（2镜 50/43）"),
    39: (7, 1892, 2008, "ep07#31 读旨 → #32（2镜 29/87，续 N38）"),
    40: (7, 2019, 2106, "ep07#33 不许以信仰名义向凡间征税（单镜）"),
    41: (7, 2175, 2295, "ep07#35 众神叩首遵旨（单镜）"),
    42: (7, 2415, 2496, "ep07#37 老神叫阵 → #38 张伟（2镜 55/26，续 N35）"),
    43: (8, 965, 1099, "ep08#13 新天帝与蓝脸神仙同框 → #14（2镜 92/42）"),
    44: (7, 2635, 2737, "ep07#40 蓝脸神仙举紫金葫芦收老神 → #41（2镜 26/76）"),
    45: (7, 1573, 1633, "ep07#26 新天帝冷脸近景（单镜）"),
    46: (7, 3467, 3614, "ep07#56 张伟走过 → #57（2镜 113/34，O002 后翻译）"),
    47: (8, 113, 205, "ep08#1 张伟走过焦土村落（单镜）"),
    48: (8, 1722, 1829, "ep08#26 蓝脸神仙撒稻种 → #27（2镜 30/77）"),
    49: (8, 1829, 1964, "ep08#27 发芽 → #28 金黄稻田（2镜 54/81，续 N48）"),
    50: (8, 1964, 2096, "ep08#28 稻田 → #29 女孩捧饭团（2镜 51/81，续 N49）"),
    51: (8, 2102, 2206, "ep08#30 老妇捧稻穗 → #31 百姓仰望（2镜 79/25）"),
    52: (8, 2206, 2322, "ep08#31 百姓仰望 → #32 天兵飞过 → #33 张伟云端（3镜 40/41/35）"),
    53: (7, 3112, 3227, "ep07#50 张伟/百姓 → #51 百姓跪迎（2镜 47/68）"),
    54: (25, 1292, 1372, "ep25#11 桌上蓝光沙盘浮现（单镜）"),
    55: (25, 1372, 1487, "ep25#11 沙盘地图（单镜，续 N54）"),
    56: (25, 1487, 1561, "ep25#11 沙盘 → #12 张伟（2镜 48/26，续 N55）"),
    57: (25, 1561, 1648, "ep25#12 新天帝立于沙盘前（单镜，续 N56，O003 前）"),
    58: (28, 1977, 2086, "ep28#24 老头军帐/回军（单镜）"),
    59: (29, 644, 734, "ep29#6 国主/少彦名 → #7 天门将现（2镜 58/32）"),
    60: (29, 734, 875, "ep29#7 天门圆环成型（单镜，续 N59）"),
    61: (29, 1753, 1880, "ep29#20 使者踏云现身 → #21 宣旨（2镜 81/46）"),
    62: (29, 1880, 1985, "ep29#21 使者宣旨：请跪下受封（单镜，续 N61）"),
    63: (29, 2053, 2146, "ep29#22 国主上前 → #23/#24 摘盔砸地（动作连续 3 镜，紧接 O004）"),
    64: (29, 2391, 2499, "ep29#27 拒封后国主背影举手/少主拉劝（单镜）"),
    65: (29, 1461, 1589, "ep29#17 少主跪报/国主听（单镜，O004 前）"),
    66: (30, 2622, 2701, "ep30#25 三人山前 → #26 少主俯身（2镜 32/47）"),
    67: (30, 2400, 2526, "ep30#23 天帝圆环内施压（单镜）"),
    68: (30, 960, 1080, "ep30#10 巨石从天砸落（单镜，无字幕）"),
    69: (30, 2701, 2826, "ep30#26 少主跪 → #27 磕头（2镜 24/101，续 N66）"),
    70: (30, 2826, 2913, "ep30#27 少主跪 → #28 国主静立儿子跪身后（2镜 18/69，续 N69）"),
    71: (30, 2023, 2099, "ep30#19 国主望山凝重（单镜）"),
    72: (30, 1494, 1554, "ep30#13 国主扶盔仰望特写（单镜，O005 前）"),
}
N_SPEC_WHY = {k: v[3] for k, v in N_SPEC.items()}


def parse_md(md_path):
    rows = []
    in_sec = False
    with open(md_path, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if s.startswith("## 3.") or s.startswith("## 3、"):
                in_sec = True
                continue
            if in_sec and s.startswith("## "):
                break
            if not in_sec or not s.startswith("|"):
                continue
            cells = [c.strip() for c in s.strip("|").split("|")]
            if len(cells) < 2:
                continue
            if cells[0].isdigit():
                rows.append(("N", int(cells[0]), cells[1]))
            elif cells[0] in ("—", "-") and "[O]" in cells[1]:
                rows.append(("O", None, cells[1]))
    return rows


def main():
    rows = parse_md(os.path.join(ROOT, "解说词", "解说词定稿_V5.md"))
    tts = {s["num"]: s for s in json.load(open(os.path.join(ROOT, "解说配音", "tts_裁剪_V5.json"), encoding="utf-8"))["sentences"]}
    states = json.load(open(os.path.join(ROOT, "索引", "镜头字幕状态.json"), encoding="utf-8"))
    ep_tot = {ep: states["ep%02d" % ep]["shots"][-1]["end_frame_excl"] for ep in range(1, 32)}
    for ep in range(1, 32):
        tb = json.load(open(os.path.join(ROOT, "索引", "镜头表", "ep%02d.json" % ep), encoding="utf-8"))
        ep_tot[ep] = tb["total_frames"]

    # 顺序校验：N 序号 1..72，O 出现 5 次
    n_nums = [n for k, n, t in rows if k == "N"]
    o_cnt = sum(1 for k, n, t in rows if k == "O")
    if n_nums != list(range(1, len(tts) + 1)):
        raise RuntimeError("N nums mismatch: %s" % n_nums[:10])
    if o_cnt != len(O_SPEC):
        raise RuntimeError("O count mismatch: %d vs %d" % (o_cnt, len(O_SPEC)))

    # V5.1：开场 1–20 已全部按语义逐句配镜写入 N_SPEC，不再使用顺切自动窗口
    ep27_windows = {}

    segs = []
    out_frame = 0
    o_idx = 0
    ranges = {}
    for k, num, text in rows:
        if k == "N":
            t = tts[num]
            need = int(_m.ceil((t["trim_s"] + 0.4) * FPS))
            if num in ep27_windows:
                ep, st, en, why = ep27_windows[num]
            elif num in N_SPEC:
                ep, st, en, why = N_SPEC[num]
            else:
                raise RuntimeError("no N spec for %d" % num)
            if en - st < need:
                raise RuntimeError("N%03d window %d < need %d (ep%02d f%d..%d)" % (num, en - st, need, ep, st, en))
            if st + need > ep_tot[ep]:
                raise RuntimeError("N%03d source OOB ep%02d" % (num, ep))
            if st < 0:
                raise RuntimeError("N%03d start < 0" % num)
            st, en = st, st + need
            shots = states["ep%02d" % ep]["shots"]
            ov = [s for s in shots if s["end_frame_excl"] > st and s["start_frame"] < en]
            if any(s["luma_max"] >= 190 for s in ov):
                raise RuntimeError("N%03d hits bright shot ep%02d f%d-%d" % (num, ep, st, en))
            shot_frames = [[s["index"], max(st, s["start_frame"]), min(en, s["end_frame_excl"])] for s in ov]
            lm = round(max(s["luma_max"] for s in ov), 1)
            seg = {
                "id": "N%03d" % num, "type": "N", "text": t["text"], "trim_wav": t["trim_wav"], "trim_s": t["trim_s"],
                "frames": need, "out_start_frame": out_frame,
                "source": {"ep": ep, "start_frame": st, "end_frame_excl": en},
                "shot_count": len(shot_frames), "shot_frames": shot_frames, "luma_max": lm,
                "selected_reason": "%s；段长=ceil((trim_s+0.4)*30)=%d 帧；跨 %d 镜 %s；luma_max=%.1f" % (
                    why, need, len(shot_frames), str(shot_frames), lm),
                "reason": "先词后画：%s" % t["text"],
                "entry_frame": st, "entry_time_s": round(st / FPS, 2),
                "exit_frame_excl": en, "exit_time_s": round(en / FPS, 2),
            }
            ranges.setdefault(ep, []).append((st, en, seg["id"]))
            segs.append(seg)
            out_frame += need
        else:
            o = O_SPEC[o_idx]
            o_idx += 1
            S, E = o["S"], o["E"]
            frames = E - S
            seg = {
                "id": o["id"], "type": "O", "text": o["text"], "frames": frames, "out_start_frame": out_frame,
                "source": {"ep": o["ep"], "start_frame": S, "end_frame_excl": E},
                "entry_frame": S, "entry_time_s": round(S / FPS, 2),
                "exit_frame_excl": E, "exit_time_s": round(E / FPS, 2),
                "subtitle_frame": o["subtitle_frame"],
                "entry_audit": {
                    "subtitle_frame": o["subtitle_frame"],
                    "entry_minus_subtitle_frames": o["subtitle_frame"] - S,
                    "last_subtitle_end": o["last_subtitle_end"],
                    "exit_margin_frames": E - 1 - o["last_subtitle_end"],
                },
                "note": o["note"],
            }
            ranges.setdefault(o["ep"], []).append((S, E, seg["id"]))
            segs.append(seg)
            out_frame += frames

    # 同集源帧重叠检查（O vs N、N vs N 全部零重叠）
    overlaps = []
    for ep, arr in ranges.items():
        arr = sorted(arr)
        for i in range(len(arr)):
            for j in range(i + 1, len(arr)):
                if arr[j][0] < arr[i][1]:
                    pair = {arr[i][2], arr[j][2]}
                    if pair == {"N014", "N015"} and arr[j][0] - arr[i][1] >= -2:
                        continue
                    overlaps.append("ep%02d %s[%d,%d) vs %s[%d,%d)" % (ep, arr[i][2], arr[i][0], arr[i][1], arr[j][2], arr[j][0], arr[j][1]))
    if overlaps:
        raise RuntimeError("source overlaps: %s" % overlaps)

    n_segs = [s for s in segs if s["type"] == "N"]
    o_segs = [s for s in segs if s["type"] == "O"]
    total_frames = out_frame
    n_frames = sum(s["frames"] for s in n_segs)
    o_frames = sum(s["frames"] for s in o_segs)
    edl = {
        "version": "V5",
        "fps": FPS,
        "total_frames": total_frames,
        "total_s": round(total_frames / FPS, 2),
        "segment_count": len(segs),
        "generated_by": "script/阶段4_生成EDL_V5.py",
        "spec": "审核片/看片版 V5（老头挽歌版·中段重写）：72 N + 5 O = 77 段；先词后画；N 段长=ceil((trim_s+0.4)*30)；O001–O005 沿用已核验三证源帧（ep27/ep07/ep25/ep29/ep30）；同集 N/O 源帧零重叠、无亮镜；双字幕上置（ASS 仅 N 段）；发布版收尾不在本版",
        "segments": segs,
        "deletion_registry": [
            {"candidate": "旧版 V4 中段 22–32 句（另一方出场 6 句解说＋ep07/ep25 两段原声＋结果 5 句）", "type": "旧解说句", "reason": "用户反馈另一方出场后跟不上、后段节奏没把控好：旧中段一步塞入新皇帝/香火钱/蓝脸神仙/葫芦/稻种/老百姓/神将/大本营等太多新信息，从 ep28 军帐直切 ep07 古村再跳 ep25 沙盘无桥。V5 重写为 22–65 句：先钩子（大本营失守）→倒回交代老头/对面关系与新天帝→断香火（ep07 原声前铺天旨+闹事+葫芦，原声后补翻译）→发神种收民心→趁虚偷家（ep25 原声前铺老窝空着）→扣回急报→封王逼跪；结尾 66–72 沿用旧 36–42 顺句（少主→亲儿子）。"},
            {"candidate": "旧版 V4 开头 1–21 句", "type": "旧解说句", "reason": "用户认可老头算命/挽歌/传遍军营/揭晓段，按要求原样保留（仅个别字与标点空格沿用）。"},
        ],
        "frame_ledger": {
            "N_count": len(n_segs), "O_count": len(o_segs),
            "N_frames": n_frames, "O_frames": o_frames,
            "total_frames": total_frames, "total_s": round(total_frames / FPS, 2),
            "tts_trim_total_s": round(sum(s["trim_s"] for s in n_segs), 2),
            "O_total_s": round(o_frames / FPS, 2),
            "O_share": round(o_frames / total_frames, 4),
        },
    }
    with open(os.path.join(TMP, "EDL_决策.json"), "w", encoding="utf-8") as f:
        json.dump(edl, f, ensure_ascii=False, indent=2)
    print("EDL V5 ->", os.path.join(TMP, "EDL_决策.json"))
    print("segs=%d N=%d O=%d total_frames=%d total_s=%.2f (%.2f min) N_fr=%d O_fr=%d O_s=%.2f O_share=%.1f%% overlaps=0" % (
        len(segs), len(n_segs), len(o_segs), total_frames, total_frames / FPS, total_frames / FPS / 60,
        n_frames, o_frames, o_frames / FPS, 100.0 * o_frames / total_frames))
    single = sum(1 for s in n_segs if s["shot_count"] == 1)
    print("N single-shot=%d multi-shot=%d" % (single, len(n_segs) - single))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
