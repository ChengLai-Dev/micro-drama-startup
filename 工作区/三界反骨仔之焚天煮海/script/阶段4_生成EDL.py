# -*- coding: utf-8 -*-
# 阶段4 生成 EDL（《三界反骨仔之焚天煮海》横屏 1920x1080 / 30fps；定稿 V3）
# 口径：N 段长 ceil((trim_s+0.12)*30)；O 段按 OCR 5fps 字幕时间线 + 50ms RMS 气口 + 镜头边界定帧（受限处记入 restriction）。
# 画幅：源片有 1882/1920/1922 宽，合成统一 scale 1920x1080。
# 用法: python script\阶段4_生成EDL.py [--draft]
import copy
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = os.path.join(ROOT, "中间产物")
FPS = 30

# N 段源镜 (ep, start_frame, 选镜理由)
N_MAP = {
    1: (31, 141, "ep31 idx03 f141-267 无字幕：暗处幽绿鬼手执笔写挽歌（冷开）"),
    2: (31, 267, "ep31 idx04 f267-360 无字幕：纸卷现挽歌四句（承接冷开）"),
    3: (27, 0, "ep27 idx00 f0-126 无字幕：夜战军阵（东瀛入侵/天庭反攻）"),
    4: (27, 126, "ep27 idx01 f126-211 无字幕：军营帅帐外（大军出征前）"),
    5: (29, 30, "ep29 idx00 f0-116 无字幕：荒原军阵列阵（大军还没出发）"),
    6: (27, 1050, "ep27 idx11 f993-1214 国主在帐中看地图（带原字幕）"),
    7: (27, 554, "ep27 idx07 f554-726 少彦名站出（带原字幕）"),
    8: (11, 1680, "ep11 idx24 f1667-1789 晴明竖排名卡一瞬（带原字幕）"),
    9: (27, 1883, "ep27 idx17 f1883-1994 少彦名特写（带原字幕）"),
    10: (27, 1994, "ep27 idx18 f1994-2082 少彦名说明散布挽歌（带原字幕）"),
    11: (27, 2082, "ep27 idx19 f2082-2213 帐内大国主（带原字幕）"),
    12: (28, 290, "ep28 idx04 f290-386 国主说一直在打胜仗（带原字幕）"),
    13: (29, 263, "ep29 idx03 f263-364 无字幕：荒原军阵"),
    14: (28, 470, "ep28 idx06 f439-560 国主得意（带原字幕）"),
    15: (28, 600, "ep28 idx07 f560-697 少彦名侧目（带原字幕）"),
    16: (28, 1210, "ep28 idx13 f1195-1309 少彦名（带原字幕）"),
    17: (28, 1870, "ep28 idx23 f1856-1977 无字幕：拔营回军"),
    18: (28, 2260, "ep28 idx26 f2251-2349 无字幕：扎营军阵"),
    19: (29, 1341, "ep29 idx14 f1341-1416 无字幕：小天尊云端"),
    20: (29, 370, "ep29 idx04 f364-544 小天尊降下（带原字幕）"),
    21: (29, 1753, "ep29 idx20 f1753-1834 小天尊宣旨（带原字幕）"),
    22: (30, 820, "ep30 idx09 f811-933 无字幕：搬山金光"),
    23: (30, 86, "ep30 idx01 f86-171 小天尊讲搬山之法（带原字幕）"),
    24: (30, 171, "ep30 idx02 f171-272 小天尊（带原字幕）"),
    25: (30, 933, "ep30 idx10 f933-1121 无字幕：巨石裂金光"),
    26: (30, 2740, "ep30 idx27 f2725-2844 少主跪地劝父（带原字幕）"),
    27: (30, 2790, "ep30 idx27 f2725-2844 少主跪地劝父后段（带原字幕）"),
    28: (30, 2900, "ep30 idx28 f2844-3049 少主求看挽歌（带原字幕）"),
    29: (30, 3049, "ep30 idx29 f3049-3178 少主/少彦名（带原字幕）"),
    30: (30, 2549, "ep30 idx24 f2549-2622 少主与少彦名（带原字幕）"),
    31: (30, 1430, "ep30 idx12 f1430-1494 无字幕：殿宇"),
    32: (31, 360, "ep31 idx05 f360-480 无字幕：星盘"),
    33: (31, 500, "ep31 idx06 f480-644 星盘推演（带原字幕）"),
    34: (31, 660, "ep31 idx07 f644-796 神女推演（带原字幕）"),
    35: (31, 875, "ep31 idx09 f875-971 橙衣神女禀报（带原字幕）"),
    36: (31, 1158, "ep31 idx13 f1158-1344 神将推演（带原字幕）"),
    37: (31, 1620, "ep31 idx16 f1617-1791 神女/狼首神将（带原字幕）"),
    38: (31, 1710, "ep31 idx16 f1617-1791 神女/狼首神将后段（带原字幕）"),
    39: (31, 2120, "ep31 idx21 f2118-2223 天庭神将（带原字幕）"),
}

# O 段定帧 (id, ep, start_frame, end_frame_excl, reference_text, reason, entry_audit, exit_audit)
O_LIST = [
    ("O1", 27, 638, 726, "少彦名：「是我散播的」「不好意思」",
     "ep27 21.27-24.20s：是我散播的(字幕亮约f648 21.6, 声起约21.85) 不好意思(字幕至24.2)；入点f638=亮叙前0.33s预卷；出口落在镜头边界idx07→idx08 f726(24.20，紧接下一句「什么？」)",
     {"subtitle_frame": 648, "subtitle_time_s": 21.60, "entry_frame": 638, "entry_time_s": 21.27,
      "entry_le_subtitle": True, "prep_frames": 10, "prep_s": 0.33,
      "prev_subtitle_off_frame": 582, "prev_subtitle_off_s": 19.40, "rms_gap_db": -33.3,
      "tile": "中间产物/定帧/O1_in_tile.jpg", "sub_json": "中间产物/定帧/O1_sub.json"},
     {"subtitle_off_frame": 725, "subtitle_off_s": 24.17, "exit_frame_excl": 726, "exit_time_s": 24.20,
      "margin_frames": 0, "margin_s": 0.0, "rms_gap_db": -36.4,
      "tile": "中间产物/定帧/O1_out_tile.jpg",
      "restriction": "出口落在镜头边界 f726（idx07→idx08）且 不好意思 字幕幕落 f725；撞镜头边界与下一句字幕亮（什么？约24.7），出口余量回调至 0 帧（音落 23.85→24.20 余 10.5 帧）；按规则11 受限注明"}),
    ("O2", 27, 1347, 1612, "大国主：「我在出征异界前心神不宁，所以请晴明先生写了一首预言诗，没想到竟是挽歌」",
     "ep27 44.90-53.73s：字幕 45.3-53.7（三行）；入点f1347=45.3 前 0.4s；出口落在镜头边界 idx14→idx15 f1612=53.73（下一句「那你死定了」53.9）",
     {"subtitle_frame": 1359, "subtitle_time_s": 45.30, "entry_frame": 1347, "entry_time_s": 44.90,
      "entry_le_subtitle": True, "prep_frames": 12, "prep_s": 0.40,
      "prev_subtitle_off_frame": 1308, "prev_subtitle_off_s": 43.60, "rms_gap_db": -44.6,
      "tile": "中间产物/定帧/O2_in_tile.jpg", "sub_json": "中间产物/定帧/O2_sub.json"},
     {"subtitle_off_frame": 1611, "subtitle_off_s": 53.70, "exit_frame_excl": 1612, "exit_time_s": 53.73,
      "margin_frames": 0, "margin_s": 0.0, "rms_gap_db": -60.4,
      "tile": "中间产物/定帧/O2_out_tile.jpg",
      "restriction": "出口落在镜头边界 f1612 且字幕幕落 f1611（音落约53.05，距出口 20 帧）；撞镜头边界与下一句字幕亮（那你死定了 53.9），回调余量至 0 帧"}),
    ("O3", 27, 2160, 2262, "少彦名：「我怕你死在外面」",
     "ep27 72.00-75.40s：字幕 72.4-74.8（亮约f2169）；前句字幕幕落约72.2、前语尾声止约72.0，72.05-72.25 为气口；入点f2160=72.00，出口f2262=74.9+0.5s",
     {"subtitle_frame": 2169, "subtitle_time_s": 72.30, "entry_frame": 2160, "entry_time_s": 72.00,
      "entry_le_subtitle": True, "prep_frames": 8, "prep_s": 0.27,
      "prev_subtitle_off_frame": 2165, "prev_subtitle_off_s": 72.17, "rms_gap_db": -34.0,
      "tile": "中间产物/定帧/O3_in_tile.jpg", "sub_json": "中间产物/定帧/O3_sub.json"},
     {"subtitle_off_frame": 2245, "subtitle_off_s": 74.83, "exit_frame_excl": 2262, "exit_time_s": 75.40,
      "margin_frames": 15, "margin_s": 0.50, "rms_gap_db": -30.8,
      "tile": "中间产物/定帧/O3_out_tile.jpg", "restriction": ""}),
    ("O4", 28, 1320, 1477, "少彦名：「刚传来的情报，咱们的大本营——苇原国已经丢了」",
     "ep28 44.00-49.23s：字幕 44.6-48.4（三行）；声起44.45；入点f1320=44.00；出口f1477=字幕幕落48.40+0.83s（留足余量并避开14帧短残片；定稿台本标大国主「什么？」经OCR/字幕轨迹未见烧录字幕，不入原声）",
     {"subtitle_frame": 1337, "subtitle_time_s": 44.57, "entry_frame": 1320, "entry_time_s": 44.00,
      "entry_le_subtitle": True, "prep_frames": 14, "prep_s": 0.47,
      "prev_subtitle_off_frame": 1308, "prev_subtitle_off_s": 43.60, "rms_gap_db": -35.2,
      "tile": "中间产物/定帧/O4_in_tile.jpg", "sub_json": "中间产物/定帧/O4_sub.json"},
     {"subtitle_off_frame": 1452, "subtitle_off_s": 48.40, "exit_frame_excl": 1477, "exit_time_s": 49.23,
      "margin_frames": 25, "margin_s": 0.83, "rms_gap_db": -25.0,
      "tile": "中间产物/定帧/O4_out_tile.jpg", "restriction": "台本O4的「大国主：什么？」在 ep28 44-52 未检出烧录字幕，按完整句取到「苇原国已经丢了」幕落+15帧"}),
    ("O5", 29, 2160, 2255, "大国主：「吾掌握苇原，欲王则王，何需封哉！」",
     "ep29 72.00-75.17s：字幕 72.4-75.2（亮约f2169，落幕至镜头边界f2255）；声起约72.3；入点f2160=72.00；出口落在镜头边界idx24→idx25 f2255=75.17（紧接O6「速告汝君」）",
     {"subtitle_frame": 2169, "subtitle_time_s": 72.30, "entry_frame": 2160, "entry_time_s": 72.00,
      "entry_le_subtitle": True, "prep_frames": 10, "prep_s": 0.33,
      "prev_subtitle_off_frame": 2021, "prev_subtitle_off_s": 67.37, "rms_gap_db": -34.0,
      "tile": "中间产物/定帧/O5_in_tile.jpg", "sub_json": "中间产物/定帧/O5_sub.json"},
     {"subtitle_off_frame": 2254, "subtitle_off_s": 75.13, "exit_frame_excl": 2255, "exit_time_s": 75.17,
      "margin_frames": 1, "margin_s": 0.03, "rms_gap_db": -25.1,
      "tile": "中间产物/定帧/O5_out_tile.jpg",
      "restriction": "同场连续台词（紧接O6速告汝君），出口落在镜头边界 f2255 与字幕切换处；音落约75.12，余量回调至 1 帧（受限注明）"}),
    ("O6", 29, 2262, 2348, "大国主：「速告汝君，我将遣兵屠你东南沿岸！」",
     "ep29 75.40-78.27s：字幕 75.4-78.3（f2262亮，前句字幕滞留至f2261故入点取f2262）；声起约75.4；入点f2262=75.40（承接O5完句、避开前句字幕滞留4帧）；出口落在镜头边界idx25→idx26 f2348=78.27（下一句「父亲不可！」78.6）",
     {"subtitle_frame": 2262, "subtitle_time_s": 75.40, "entry_frame": 2262, "entry_time_s": 75.40,
      "entry_le_subtitle": True, "prep_frames": 0, "prep_s": 0.0,
      "prev_subtitle_off_frame": 2261, "prev_subtitle_off_s": 75.37, "rms_gap_db": -25.1,
      "tile": "中间产物/定帧/O6_in_tile.jpg", "sub_json": "中间产物/定帧/O6_sub.json"},
     {"subtitle_off_frame": 2347, "subtitle_off_s": 78.23, "exit_frame_excl": 2348, "exit_time_s": 78.27,
      "margin_frames": 0, "margin_s": 0.0, "rms_gap_db": -24.7,
      "tile": "中间产物/定帧/O6_out_tile.jpg",
      "restriction": "出口落在镜头边界 f2348（idx25→idx26）且字幕幕落 f2347；音落约78.12，余量回调至 0-1 帧（撞镜头边界与下一句「父亲不可！」78.6）"}),
    ("O7", 30, 3178, 3450, "大国主：「尘缘离本境，浮浪向荒漠，一去无归返，客殁外庭汀」",
     "ep30 105.93-115.00s：读诗为画面竖排诗文+低读（无底部烧录字幕，OCR底带为空）；idx30 起递纸→idx31 交纸→idx32 展信读诗；入点f3178=idx30镜首，出口f3450=115.0（读诗毕、纸飞前）",
     {"subtitle_frame": 3178, "subtitle_time_s": 105.93, "entry_frame": 3178, "entry_time_s": 105.93,
      "entry_le_subtitle": True, "prep_frames": 9, "prep_s": 0.30,
      "prev_subtitle_off_frame": 3177, "prev_subtitle_off_s": 105.90, "rms_gap_db": -27.8,
      "tile": "中间产物/定帧/O7_in_tile.jpg", "sub_json": "中间产物/定帧/O7_sub.json"},
     {"subtitle_off_frame": 3449, "subtitle_off_s": 114.97, "exit_frame_excl": 3450, "exit_time_s": 115.00,
      "margin_frames": 15, "margin_s": 0.50, "rms_gap_db": -29.2,
      "tile": "中间产物/定帧/O7_out_tile.jpg",
      "restriction": "读诗段无烧录字幕，入出以镜头边界（idx30 镜首 f3178）+ 读诗声气口 + 竖排诗文字幕显示区间（约107-115）裁定"}),
    ("O8", 31, 1284, 1547, "橙衣神女：「而且这支部队与那把妖刀的因果颇重」「那这支部队的首领，会不会就是妖刀的主人」｜狼首神将：「很可能是」",
     "ep31 42.80-51.57s：字幕 43.2-45.8、46.8-47.8、48.4-49.8、50.4-51.0；声起约43.1；入点f1284=42.80；出口f1547=51.57（下一句「而且最近张伟的因果…」51.6）",
     {"subtitle_frame": 1293, "subtitle_time_s": 43.10, "entry_frame": 1284, "entry_time_s": 42.80,
      "entry_le_subtitle": True, "prep_frames": 9, "prep_s": 0.30,
      "prev_subtitle_off_frame": 1272, "prev_subtitle_off_s": 42.40, "rms_gap_db": -28.4,
      "tile": "中间产物/定帧/O8_in_tile.jpg", "sub_json": "中间产物/定帧/O8_sub.json"},
     {"subtitle_off_frame": 1539, "subtitle_off_s": 51.30, "exit_frame_excl": 1547, "exit_time_s": 51.57,
      "margin_frames": 12, "margin_s": 0.40, "rms_gap_db": -28.5,
      "tile": "中间产物/定帧/O8_out_tile.jpg",
      "restriction": "撞下一句字幕亮（51.6，约f1548），出口余量由 15 回调至 12 帧"}),
    ("O9", 31, 1806, 1995, "狼首神将：「对了，猴头呢？」｜白发神女：「昨日失去了讯息」",
     "ep31 60.20-66.50s：字幕 60.6-61.8、65.0-65.6（中段为无字停顿，同回合完整问答）；声起约60.6；入点f1806=60.20；出口f1995=字幕落幕65.8+0.7s（避开18帧短残片；下一句声起约66.75）",
     {"subtitle_frame": 1817, "subtitle_time_s": 60.57, "entry_frame": 1806, "entry_time_s": 60.20,
      "entry_le_subtitle": True, "prep_frames": 12, "prep_s": 0.40,
      "prev_subtitle_off_frame": 1782, "prev_subtitle_off_s": 59.40, "rms_gap_db": -26.5,
      "tile": "中间产物/定帧/O9_in_tile.jpg", "sub_json": "中间产物/定帧/O9_sub.json"},
     {"subtitle_off_frame": 1974, "subtitle_off_s": 65.80, "exit_frame_excl": 1995, "exit_time_s": 66.50,
      "margin_frames": 21, "margin_s": 0.70, "rms_gap_db": -26.8,
      "tile": "中间产物/定帧/O9_out_tile.jpg", "restriction": ""}),
]

# 字卡段（定稿 V3 第 2 句与第 3 句之间的「出征前」字卡；T=title card，30 帧 1.0s）
T_CARD = {"id": "T001", "type": "T", "text": "出征前", "frames": 30, "out_start_frame": None,
          "reason": "定稿 V3 第 2 句与第 3 句之间的字卡「出征前」（倒叙钩子回锚；全片唯一字卡；静音 1.0s）"}


def main():
    draft = "--draft" in sys.argv
    tts = {s["id"]: s for s in json.load(open(os.path.join(ROOT, "解说配音", "tts_裁剪_V3.json"), encoding="utf-8"))["sentences"]}
    states = json.load(open(os.path.join(ROOT, "索引", "镜头字幕状态.json"), encoding="utf-8"))
    ep_tot = {}
    for ep in range(1, 32):
        ep_tot[ep] = json.load(open(os.path.join(ROOT, "索引", "镜头表", "ep%02d.json" % ep), encoding="utf-8"))["total_frames"]

    # Build sequence: N1,N2,T001,N3..N6,O1,N7,O2,N8..N10,O3,N11..N16,O4,N17..N20,O5,N21,O6,N22..N28,O7,N29..N35,O8,N36..N39,O9
    # 定稿 V3 顺序（按表格行顺序）：
    # N1 N2 T N3 N4 N5 N6 O1 N7 O2 N8 N9 N10 O3 N11 N12 N13 N14 N15 N16 O4 N17 N18 N19 N20 O5 N21 O6
    # N22 N23 N24 N25 N26 N27 N28 O7 N29 N30 N31 N32 N33 N34 N35 O8 N36 N37 N38 N39 O9
    order = ["N001", "N002", "T001", "N003", "N004", "N005", "N006", "O1", "N007", "O2", "N008", "N009", "N010", "O3",
             "N011", "N012", "N013", "N014", "N015", "N016", "O4", "N017", "N018", "N019", "N020", "O5", "N021", "O6",
             "N022", "N023", "N024", "N025", "N026", "N027", "N028", "O7", "N029", "N030", "N031", "N032", "N033",
             "N034", "N035", "O8", "N036", "N037", "N038", "N039", "O9"]
    omap = {o[0]: o for o in O_LIST}
    segs = []
    out_frame = 0
    for item in order:
        if item.startswith("N"):
            nid = item
            num = int(nid[1:])
            t = tts[nid]
            need = int(math.ceil((t["trim_s"] + 0.12) * FPS))
            ep, st, why = N_MAP[num]
            en = st + need
            if en > ep_tot[ep]:
                raise RuntimeError("%s OOB ep%02d %d>%d" % (nid, ep, en, ep_tot[ep]))
            shots = states["ep%02d" % ep]["shots"]
            ov = [s for s in shots if s["end_frame_excl"] > st and s["start_frame"] < en]
            if any(s["bright_any"] for s in ov):
                raise RuntimeError("%s hits bright shot: %s" % (nid, [s["index"] for s in ov if s["bright_any"]]))
            shot_frames = [[s["index"], max(st, s["start_frame"]), min(en, s["end_frame_excl"])] for s in ov]
            wsum = sum(s["sub_frac"] * (min(en, s["end_frame_excl"]) - max(st, s["start_frame"])) for s in ov)
            avg = round(wsum / need, 2)
            lm = round(max(s["luma_max"] for s in ov), 1)
            seg = {
                "id": nid, "type": "N", "text": t["text"], "trim_wav": t["trim_wav"], "trim_s": t["trim_s"],
                "frames": need, "out_start_frame": out_frame,
                "source": {"ep": ep, "start_frame": st, "end_frame_excl": en},
                "shot_count": len(shot_frames), "shot_frames": shot_frames,
                "sub_frac": avg, "luma_max": lm,
                "selected_reason": "%s；段长=ceil((trim_s+0.12)*30)=%d；跨 %d 镜 %s；平均字幕占比 %.2f，luma_max %.1f，无 bright_any" % (
                    why, need, len(shot_frames), str(shot_frames), avg, lm),
                "reason": "先词后画：%s" % t["text"],
                "entry_frame": st, "entry_time_s": round(st / FPS, 2),
                "exit_frame_excl": en, "exit_time_s": round(en / FPS, 2),
            }
            segs.append(seg)
            out_frame += need
        elif item == "T001":
            seg = copy.deepcopy(T_CARD)
            seg["out_start_frame"] = out_frame
            segs.append(seg)
            out_frame += seg["frames"]
        else:
            oid, ep, st, en, ref_text, reason, ea, xa = omap[item]
            L = en - st
            shots = states["ep%02d" % ep]["shots"]
            ov = [s for s in shots if s["end_frame_excl"] > st and s["start_frame"] < en]
            shot_frames = [[s["index"], max(st, s["start_frame"]), min(en, s["end_frame_excl"])] for s in ov]
            seg = {
                "id": oid, "type": "O", "text": ref_text, "reference_text": ref_text,
                "frames": L, "out_start_frame": out_frame,
                "source": {"ep": ep, "start_frame": st, "end_frame_excl": en},
                "shot_count": len(shot_frames), "shot_frames": shot_frames,
                "selected_reason": reason, "reason": reason,
                "entry_audit": ea, "exit_audit": xa,
            }
            segs.append(seg)
            out_frame += L

    # overlap check same ep
    ranges = {}
    for s in segs:
        if s["type"] == "T":
            continue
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
    t_segs = [s for s in segs if s["type"] == "T"]
    total_frames = out_frame
    n_frames = sum(s["frames"] for s in n_segs)
    o_frames = sum(s["frames"] for s in o_segs)
    t_frames = sum(s["frames"] for s in t_segs)
    edl = {
        "version": "V3", "fps": FPS, "width": 1920, "height": 1080,
        "total_frames": total_frames, "total_s": round(total_frames / FPS, 2),
        "segment_count": len(segs),
        "generated_by": "script/阶段4_生成EDL.py（定稿 V3；39 N + 9 O + 1 T字卡）",
        "spec": "《三界反骨仔之焚天煮海》审核片 EDL：横屏 1920x1080/30fps；N 段长 ceil((trim_s+0.12)*30)、TTS 0.05s 入场；O 段按 OCR 5fps 字幕线＋50ms RMS 气口＋镜头边界定帧；字卡「出征前」1.0s 静音；单轨 ASS 上置双字幕（FS69 MarginV170）；发布版收尾不在本版",
        "tts_ver": "V3",
        "segments": segs,
        "deletion_registry": [
            {"candidate": "V1/V2 的 16 处原声中的 7 处（国主怒令 ep27 14-19、那你死定了/晴明的占卜很准的 ep27 54-58、国主轻敌 ep28 10-18、即刻回军 ep28 58-60、封尔苇原国主请跪下受封 ep29 58-64、少主劝父 ep30 90-97、你们为谁所役 ep31 1-3）",
             "reason": "V3 为落回用户 2-3 分钟上限（V2 粗估 190-200s 超限）与预检收口，砍原声改由解说短句接住；详见 解说词\\解说词定稿_V3.md 第 4 节"},
            {"candidate": "ep01–ep26 全部（除 ep11 晴明名卡一瞬作 N008 画面）",
             "reason": "选线决策：只讲 ep27–ep31 一首挽歌线，ep01–ep26 仅一句引子"},
            {"candidate": "ep28 大国主「什么？」（V3 O4 台本标注）",
             "reason": "ep28 44-52 经 OCR 5fps 与字幕轨迹均未检出烧录字幕；O4 按少彦名完整句「苇原国已经丢了」幕落+15帧收口"},
        ],
        "frame_ledger": {
            "N_count": len(n_segs), "O_count": len(o_segs), "T_count": len(t_segs),
            "N_frames": n_frames, "O_frames": o_frames, "T_frames": t_frames,
            "total_frames": total_frames, "total_s": round(total_frames / FPS, 2),
            "tts_trim_total_s": round(sum(s["trim_s"] for s in n_segs), 2),
            "O_total_s": round(o_frames / FPS, 2), "T_total_s": round(t_frames / FPS, 2),
            "O_share": round(o_frames / total_frames, 4),
        },
    }
    if [s["id"] for s in n_segs] != ["N%03d" % i for i in range(1, 40)]:
        raise RuntimeError("N ids fail")
    if [s["id"] for s in o_segs] != ["O%d" % i for i in range(1, 10)]:
        raise RuntimeError("O ids fail")
    out_path = os.path.join(TMP, "EDL_决策.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(edl, f, ensure_ascii=False, indent=2)
    print("EDL -> %s" % out_path)
    print("segs=%d N=%d O=%d T=%d total_frames=%d total_s=%.2f N_fr=%d O_fr=%d T_fr=%d O_share=%.1f%%" % (
        len(segs), len(n_segs), len(o_segs), len(t_segs), total_frames, total_frames / FPS, n_frames, o_frames, t_frames,
        100.0 * o_frames / total_frames))
    for s in segs:
        if s["type"] == "T":
            print("%s T out=%4d fr=%d %s" % (s["id"], s["out_start_frame"], s["frames"], s["text"]))
        else:
            src = s["source"]
            print("%s %s ep%02d f%4d-%4d fr=%3d out=%4d %s" % (s["id"], s["type"], src["ep"], src["start_frame"], src["end_frame_excl"], s["frames"], s["out_start_frame"], s["text"][:26]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
