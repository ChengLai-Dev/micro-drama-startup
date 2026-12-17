# -*- coding: utf-8 -*-
# 阶段4 先词后画 EDL 生成（审核片 V1）：N 段按 TTS 实测配帧选镜，O 段按定帧三证实测帧号
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FPS = 25
INF = 10 ** 9

TTS = json.load(open(os.path.join(ROOT, "解说配音", "tts_裁剪_V1.json"), encoding="utf-8"))
SUBST = json.load(open(os.path.join(ROOT, "索引", "镜头字幕状态.json"), encoding="utf-8"))
SHOTS = {}
for ep in range(1, 31):
    SHOTS[ep] = json.load(open(os.path.join(ROOT, "索引", "镜头表", "ep%02d.json" % ep), encoding="utf-8"))
RMS = {}
for ep in range(1, 31):
    RMS[ep] = json.load(open(os.path.join(ROOT, "索引", "音画特征", "ep%02d.json" % ep), encoding="utf-8"))["rms50_db"]

# 禁区（片头蒙太奇/剧名卡/片尾白闪/字幕组水印），单位秒
FORBID = {
    1: [(0, 18.2), (20.6, 21.8), (127.4, 999)],
    3: [(109.5, 999)],
    5: [(78.0, 999)],
    8: [(101.5, 999)],
    11: [(72.0, 75.0)],
    15: [(54.5, 61.5)],
    18: [(55.5, 60.5)],
    19: [(59.0, 999)],
    20: [(61.0, 999)],
    21: [(60.0, 999)],
    23: [(56.3, 60.3), (60.3, 999)],
}

O_SEGS = [
    dict(id="O001", ep=1, s=1330, e=1513,
         text="那我们不合适，成年人的时间很贵。你没条件，就别互相耽误",
         ref_text="月薪八千，没条件，就别互相耽误",
         sub_frame=1338, sub_off=1498, prev_sub_off=1255,
         note="入点 f1330（0.32s 预卷，同镜 shot34）；出点=字幕落幕 f1498+15；定稿引文前半句『月薪八千』实为前一句字幕 f1230–1255（49.20–50.20s），与拒绝句间隔 3.3s，O 取完整拒绝回合。"),
    dict(id="O002", ep=1, s=3010, e=3154,
         text="北哥，中金领投的四点二亿元合同盖章了，就等你回来签字了",
         ref_text="四点二亿元合同盖章了，就等你回来签字了",
         sub_frame=3039, sub_off=3139, prev_sub_off=2804,
         note="入点 f3010（120.40s，『北哥』为画外音无字幕，起音约 f3018，预卷≥0.3s）；首字幕亮帧 f3039（『中金领投的』）；出点=末字幕落幕 f3139+15；下一句『嗯』在 127.12s。"),
    dict(id="O003", ep=2, s=1278, e=1476,
         text="付款记录留着，余额不用。嫌弃我收入低，是她的选择，但捏造事实，是另外一回事",
         ref_text="嫌弃我收入低，是她的选择，但捏造事实，是另外一回事",
         sub_frame=1286, sub_off=1461, prev_sub_off=1260,
         note="入点 f1278（51.12s，预卷 0.32s；前句字幕 f1260 落幕）；首字幕亮帧 f1286；『余额不用』为原片字幕原文；出点=末字幕落幕 f1461+15；尾部原片 BGM/音效床约 −10dB 无 <−24 谷，按字幕落幕+15 收口，未撞下一句。"),
    dict(id="O004", ep=7, s=151, e=359,
         text="因为那天是我收的款，一百五十八元。林先生当场扫码，你离开之后没有回来，更没有付过钱",
         ref_text="因为那天是我收的款，一百五十八元。林先生当场扫码，你离开之后没有回来，更没有付过钱",
         sub_frame=159, sub_off=344, prev_sub_off=71,
         note="0–2.84s『你一个服务员，掺和我们的事干什么』为闺蜜质问，N014 已引入店员，O 取店员完整回答；入点 f151（6.04s，预卷 0.32s，同镜 shot3）；首字幕亮帧 f159；出点=末字幕落幕 f344+15；下一句 14.84s。"),
    dict(id="O005", ep=10, s=1967, e=2134,
         text="立即删帖，公开道歉，澄清事实；情节严重的，取消录用资格",
         ref_text="立即删帖，公开道歉，澄清事实；情节严重的，取消录用资格",
         sub_frame=1975, sub_off=2119, prev_sub_off=1909,
         note="入点 f1967（78.68s，预卷 0.32s，落在上一镜 shot47 末段，因镜头边界 f1975 与本句字幕亮帧重合）；首字幕亮帧 f1975；出点=末字幕落幕 f2119+15=85.36s，距下一句『好』起音 f2144（85.76s）约 10 帧，未撞声。"),
    dict(id="O006", ep=12, s=1313, e=1508,
         text="经过三位考官的独立评审，诚信与风险控制项三票不合格。综合评定，本轮不予录用",
         ref_text="经过三位考官的独立评审，诚信与风险控制项三票不合格。综合评定，本轮不予录用",
         sub_frame=1321, sub_off=1493, prev_sub_off=1256,
         note="入点 f1313（52.52s，预卷 0.32s，同镜 shot30）；首字幕亮帧 f1321；出点=末字幕落幕 f1493+15；下一句 61.08s。"),
    dict(id="O007", ep=22, s=1200, e=1467,
         text="北总。北总，所有的数据都在这了，请您过目。我姓林，叫我林北吧",
         ref_text="北总」「所有的数据都在这了，请您公布」「我姓林，叫我林北吧",
         sub_frame=1207, sub_off=1452, prev_sub_off=1200,
         note="首字幕『北总』亮帧 f1207（48.28s），上一句字幕『一个随行人员而已』于 f1200 落幕，入点=f1200（预卷 7 帧 0.28s，受前句字幕落幕限制）；含 49.4–53.8s 走位停顿（原片连贯，不拼词）；原片字幕为『请您过目』非定稿转述『请您公布』；末字幕『叫我林北吧』落幕 f1452，出点=+15；两处『北总』均保留。"),
    dict(id="O008", ep=23, s=1324, e=1413,
         text="林北…怎么会是你？",
         ref_text="林北…怎么会是你？",
         sub_frame=1332, sub_off=1408, prev_sub_off=1312,
         note="入点 f1324（52.96s，预卷 0.32s，同镜 shot33 起于 f1318）；首字幕『林北』亮帧 f1332（53.28s）；末字幕『怎么会是你』落幕 f1408（56.32s）；片尾白闪渐亮自 f1406、峰值平台 f1413–1416（luma 峰 234.3@f1415），为避峰值出点=f1413（字幕落幕后 5 帧，受限压尾），仍含完整末字口型与字幕。"),
]
O_SPEC = {o["id"]: o for o in O_SEGS}

# 各 N 的剧情对应优先区域（秒），从 preferred 到 fallback
N_REGIONS = {
    1: [(1, 30, 59)],
    2: [(1, 53, 65), (1, 59, 65)],
    3: [(1, 65, 98)],
    4: [(1, 65, 90), (1, 73, 98)],
    5: [(1, 98, 112), (1, 88, 98)],
    6: [(2, 30, 44), (2, 25, 44)],
    7: [(2, 34, 46), (2, 25, 44)],
    8: [(2, 44, 51), (1, 106, 115), (6, 71, 85)],
    9: [(6, 71, 85), (2, 44, 51), (2, 17, 25)],
    10: [(1, 109, 120), (1, 112, 120), (2, 0, 12)],
    11: [(2, 0, 10), (2, 44, 51)],
    12: [(2, 16, 25), (2, 10, 25)],
    13: [(6, 24, 36), (6, 60, 72), (4, 61, 75)],
    14: [(6, 82, 95), (6, 84, 94)],
    15: [(7, 26, 42), (7, 33, 42)],
    16: [(7, 55, 72), (7, 60, 70)],
    17: [(8, 0, 13), (8, 3, 20)],
    18: [(8, 21, 36), (8, 26, 36)],
    19: [(8, 34, 50), (8, 38, 50)],
    20: [(8, 72, 90), (16, 33, 40), (8, 78, 90)],
    21: [(9, 55, 68), (9, 6, 20)],
    22: [(9, 69, 102), (9, 84, 102)],
    23: [(10, 13, 38), (10, 3, 12)],
    24: [(10, 62, 77), (10, 60, 78)],
    25: [(10, 62, 77), (9, 25, 38)],
    26: [(10, 54, 62), (10, 74, 79), (10, 60, 79)],
    27: [(10, 86, 92), (11, 0, 18), (10, 79, 90)],
    28: [(11, 19, 25), (11, 15, 26)],
    29: [(11, 26, 41), (11, 36, 42)],
    30: [(11, 41, 51), (11, 43, 50)],
    31: [(11, 47, 57), (11, 43, 51)],
    32: [(11, 51, 57), (11, 43, 51)],
    33: [(11, 65, 72), (12, 26, 33), (12, 0, 12)],
    34: [(13, 0, 10), (12, 60, 70), (13, 10, 19)],
    35: [(13, 56, 69), (13, 50, 62)],
    36: [(14, 20, 31), (14, 13, 25)],
    37: [(14, 26, 35), (14, 20, 31), (14, 31, 36)],
    38: [(14, 51, 58), (13, 46, 53)],
    39: [(15, 23, 36), (15, 20, 39)],
    40: [(15, 39, 48), (15, 36, 47)],
    41: [(16, 0, 20), (16, 10, 20)],
    42: [(17, 60, 74), (16, 16, 25)],
    43: [(20, 3, 17), (17, 66, 74)],
    44: [(20, 20, 31), (20, 56, 62), (20, 0, 31)],
    45: [(20, 20, 31), (20, 3, 17)],
    46: [(17, 0, 10), (21, 0, 16)],
    47: [(17, 0, 10), (17, 0, 17)],
    48: [(17, 17, 35), (17, 10, 35)],
    49: [(18, 0, 12), (18, 18, 23), (18, 0, 20)],
    50: [(18, 22, 37), (18, 11, 22), (18, 26, 37)],
    51: [(19, 24, 35), (19, 20, 35)],
    52: [(19, 35, 43), (19, 24, 35)],
    53: [(19, 43, 55), (19, 48, 55)],
    54: [(20, 0, 3), (21, 0, 16), (22, 0, 14)],
    55: [(21, 16, 30), (22, 35, 47), (22, 40, 48)],
    56: [(22, 13, 35), (22, 0, 14), (22, 24, 36)],
    57: [(23, 40, 51), (21, 31, 40)],
    58: [(23, 10, 20), (23, 50, 53), (23, 14, 32)],
    59: [(23, 16, 32), (23, 14, 33)],
    60: [(23, 0, 10), (21, 30, 45), (22, 40, 52)],
}


def overlap(a0, a1, b0, b1):
    return max(0, min(a1, b1) - max(a0, b0))


def shot_list(ep):
    return SUBST["ep%02d" % ep]["shots"]


def shot_span(ep, s, e):
    out = []
    for sh in shot_list(ep):
        if overlap(s, e, sh["start_frame"], sh["end_frame_excl"]) > 0:
            out.append(sh)
    return out


def forbidden(ep, s, e, f0, f1):
    for (a, b) in FORBID.get(ep, []):
        if overlap(s, e, int(a * FPS), int(b * FPS)) > 0:
            return True
    return False


def pick_n(nid, num, need, used_windows, o_windows):
    regions = N_REGIONS[num]
    cands = []
    for rank, (ep, t0, t1) in enumerate(regions):
        total = SHOTS[ep]["total_frames"]
        lo = max(0, int(round(t0 * FPS)))
        hi = min(total, int(round(t1 * FPS)))
        shs = shot_list(ep)
        # 候选 1：单镜居中
        for sh in shs:
            if sh["len_frames"] >= need and sh["start_frame"] >= lo and sh["end_frame_excl"] <= hi:
                off = (sh["len_frames"] - need) // 2
                cands.append((rank, ep, sh["start_frame"] + off, sh["start_frame"] + off + need))
        # 候选 2：从任一镜头起点连续跨镜
        for sh in shs:
            s = sh["start_frame"]
            e = s + need
            if s >= lo and e <= hi and SHOTS[ep]["total_frames"] >= e:
                cands.append((rank, ep, s, e))
        # 候选 3：窗口末端对齐区域末端
        for sh in shs:
            e = sh["end_frame_excl"]
            s = e - need
            if s >= lo and e <= hi and s >= 0:
                cands.append((rank, ep, s, e))
    best = None
    for (rank, ep, s, e) in cands:
        if SHOTS[ep]["total_frames"] < e:
            continue
        if forbidden(ep, s, e, 0, 0):
            continue
        ov = shot_span(ep, s, e)
        if any(x["bright_any"] for x in ov):
            continue
        if any(x["len_frames"] < 8 for x in ov):
            continue
        short_ct = sum(1 for x in ov if x["len_frames"] < 25)
        # 开头禁止快切蒙太奇
        if sum(1 for x in ov if x["len_frames"] < 25) >= 3:
            continue
        sc = rank * 10000 + len(ov) * 150 + short_ct * 200
        sc += sum(x["sub_frac"] for x in ov) * 60
        sc += max(0.0, max(x["luma_max"] for x in ov) - 190.0) * 8
        # 与已选 N 重叠惩罚
        for (uep, us, ue) in used_windows:
            if uep == ep:
                r = overlap(s, e, us, ue) / float(need)
                sc += r * 3000
        # 与 O 段重叠惩罚
        for (oep, os_, oe) in o_windows:
            if oep == ep:
                r = overlap(s, e, os_, oe) / float(need)
                sc += r * 2500
        # 单镜居中奖励微小（非边界起点扣一点）
        if s not in [x["start_frame"] for x in ov]:
            sc += 10
        if best is None or sc < best[0]:
            best = (sc, ep, s, e, ov)
    if best is None:
        raise RuntimeError("no candidate for %s" % nid)
    return best


def rms_min(ep, t0, t1):
    arr = RMS[ep]
    i0 = max(0, int(round(t0 / 0.05)))
    i1 = min(len(arr), int(math.ceil(t1 / 0.05)))
    vals = arr[i0:i1]
    return round(min(vals), 1) if vals else None


def main():
    tts = TTS["sentences"]
    o_windows = [(o["ep"], o["s"], o["e"]) for o in O_SEGS]
    used = []
    n_items = []
    for it in tts:
        num = it["num"]
        nid = it["id"]
        need = int(math.ceil((it["trim_s"] + 0.4) * 25 - 1e-9))
        sc, ep, s, e, ov = pick_n(nid, num, need, used, o_windows)
        used.append((ep, s, e))
        n_items.append(dict(id=nid, num=num, text=it["text"], trim_wav=it["trim_wav"],
                            trim_s=it["trim_s"], frames=need, ep=ep, s=s, e=e,
                            shot_count=len(ov), score=round(sc, 1),
                            shots=[(x["index"], x["start_frame"], x["end_frame_excl"]) for x in ov],
                            sub_frac=round(sum(x["sub_frac"] for x in ov) / len(ov), 2),
                            luma_max=round(max(x["luma_max"] for x in ov), 1),
                            bright=False))
    # 组装 segments：按解说词顺序交错 N 与 O
    order = []
    oi = 0
    for it in tts:
        order.append(("N", it["id"]))
        # 在 N 之后插入 O（依据定稿位置）
        pos = {1: "O001", 10: "O002", 12: "O003", 14: "O004", 26: "O005", 33: "O006", 56: "O007", 60: "O008"}
        if it["num"] in pos:
            order.append(("O", pos[it["num"]]))
    n_map = {x["id"]: x for x in n_items}
    segs = []
    cur = 0
    for typ, sid in order:
        if typ == "N":
            x = n_map[sid]
            sg = {
                "id": sid, "type": "N", "text": x["text"], "trim_wav": x["trim_wav"],
                "trim_s": x["trim_s"], "frames": x["frames"], "out_start_frame": cur,
                "source": {"ep": x["ep"], "start_frame": x["s"], "end_frame_excl": x["e"]},
                "shot_count": x["shot_count"],
                "selected_reason": "按解说词剧情对应 ep%02d 选连续源画面；段长=ceil((trim_s+0.4)*25)=%d 帧；跨 %d 镜 %s；平均字幕占比 %.2f，luma_max %.1f，无 bright_any" % (
                    x["ep"], x["frames"], x["shot_count"], x["shots"], x["sub_frac"], x["luma_max"]),
                "reason": "先词后画：%s" % x["text"],
                "shot_frames": x["shots"],
                "sub_frac": x["sub_frac"], "luma_max": x["luma_max"],
                "entry_frame": x["s"], "entry_time_s": round(x["s"] / 25.0, 2),
                "exit_frame_excl": x["e"], "exit_time_s": round(x["e"] / 25.0, 2),
            }
            cur += sg["frames"]
            segs.append(sg)
        else:
            o = O_SPEC[sid]
            ep = o["ep"]
            s, e = o["s"], o["e"]
            ov_shots = shot_span(ep, s, e)
            prep_frames = o["sub_frame"] - s
            margin = e - o["sub_off"]
            # 入口/出口气口 dB（取相邻 0.3s 窗口的 rms50 最小值）
            en_db = rms_min(ep, max(0, s / 25.0 - 0.3), o["sub_frame"] / 25.0)
            ex_db = rms_min(ep, o["sub_off"] / 25.0, min(SHOTS[ep]["total_frames"] / 25.0, o["sub_off"] / 25.0 + 0.32))
            sg = {
                "id": sid, "type": "O", "text": o["text"],
                "frames": e - s, "out_start_frame": cur,
                "source": {"ep": ep, "start_frame": s, "end_frame_excl": e},
                "shot_count": len(ov_shots),
                "selected_reason": "定稿原声点 ep%02d｜原片实测因字幕带反白/亮景工具误判，对 ep22/ep23 用逐帧白芯+暗描边边缘计数复核；其余用工具_定帧取证 sub/rms/tile 三证" % ep,
                "reason": o["note"],
                "reference_text": o["ref_text"],
                "entry_audit": {
                    "subtitle_frame": o["sub_frame"],
                    "subtitle_time_s": round(o["sub_frame"] / 25.0, 2),
                    "entry_frame": s,
                    "entry_time_s": round(s / 25.0, 2),
                    "entry_le_subtitle": s <= o["sub_frame"],
                    "prep_frames": prep_frames,
                    "prep_s": round(prep_frames / 25.0, 2),
                    "prev_subtitle_off_frame": o["prev_sub_off"],
                    "prev_subtitle_off_s": round(o["prev_sub_off"] / 25.0, 2),
                    "rms_gap_db": en_db,
                    "tile": "中间产物/定帧/%s_in_tile.jpg" % sid,
                    "sub_json": "中间产物/定帧/%s_sub.json" % sid,
                },
                "exit_audit": {
                    "subtitle_off_frame": o["sub_off"],
                    "subtitle_off_s": round(o["sub_off"] / 25.0, 2),
                    "exit_frame_excl": e,
                    "exit_time_s": round(e / 25.0, 2),
                    "margin_frames": margin,
                    "margin_s": round(margin / 25.0, 2),
                    "rms_gap_db": ex_db,
                    "tile": "中间产物/定帧/%s_out_tile.jpg" % sid,
                    "restriction": ("白闪峰值 f1413–1416（峰 f1415 luma 234.3），出点止于峰值前，字幕落幕后余量 5 帧" if sid == "O008" else
                                    ("尾段原片 BGM/音效床约 −10dB 无 <−24 谷，按字幕落幕+15 收口，未撞下一句" if sid == "O003" else
                                     ("上一句字幕于 f1200 落幕、本句字幕 f1207 亮，入点=f1200（恰为新镜首帧）仅 7 帧预卷；中段 49.4–53.8s 为原片走位停顿，不拼词；出点 f1467 距片尾白闪 f1472 起 5 帧，避让未入闪" if sid == "O007" else
                                      ("入点预卷 0.32s 落在上一镜（镜头边界与本句字幕亮帧重合），出点距下一句起音 f2144 约 10 帧" if sid == "O005" else "")))),
                },
            }
            cur += sg["frames"]
            segs.append(sg)

    total_frames = cur
    edl = {
        "version": "V1", "fps": 25,
        "total_frames": total_frames,
        "total_s": round(total_frames / 25.0, 2),
        "segment_count": len(segs),
        "generated_by": "script/阶段4_生成EDL.py",
        "spec": "审核片 V1：先词后画，N 段原片静音+TTS，O 段原声全电平；单轨 ASS 解说字幕位于双字幕上置位；保留原片烧录字幕；本版未跑阶段7全帧机检",
        "segments": segs,
        "deletion_registry": [
            {"candidate": "ep01 49.20–50.20「月薪八千」", "type": "O 候选片段", "reason": "与后方拒绝句间隔 3.3s 走位/停顿，不并入 O001；沿用 O001=53.52–59.92 完整拒绝回合，N001/N002 已交代月薪八千"},
            {"candidate": "ep02 51.44–53.40「付款记录留着／余额不用」", "type": "O 前置句", "reason": "已并入 O003 入点 f1278 以保完整回合与 ≥0.3s 预卷（定稿引文自『嫌弃我收入低』起）"},
            {"candidate": "ep07 0–2.84「你一个服务员，掺和我们的事干什么」", "type": "O 前置质问", "reason": "N014 已引入店员，O004 只取店员完整回答（6.36–13.76s），避免跨 3.5s 空档"},
            {"candidate": "ep10 85.92–89.84「好，你的答案，我们记下了」", "type": "O 备选", "reason": "紧邻 O005 下一句，O005 出点避让；未列入定稿 8 原声点"},
            {"candidate": "ep22 46.16–48.00「一个随行人员而已」", "type": "O 前置句", "reason": "留给 N055 解说覆盖；O007 入点 f1200 在其落幕后"},
            {"candidate": "ep23 51.84–52.64「林…」", "type": "O 前置断句", "reason": "定稿 O008 为『林北…怎么会是你？』，取 f1332『林北』亮帧起，前句『林』不并入"},
            {"candidate": "ep05 19–25、ep07 55–69、ep10 86–89、ep14 44–45、ep17 25–26、ep20 56–62、ep23 46–49", "type": "备选原声点", "reason": "定稿已定 8 处原声；其余备选未采用，相关剧情由 N 段解说覆盖"},
            {"candidate": "ep01 0–18.2s、20.6–21.8s、127.4s+；各集片尾白闪/水印区", "type": "画面禁区", "reason": "片头蒙太奇/剧名卡/白闪/字幕组水印，N 选镜全部避开"},
        ],
        "frame_ledger": {
            "N_count": sum(1 for x in segs if x["type"] == "N"),
            "O_count": sum(1 for x in segs if x["type"] == "O"),
            "N_frames": sum(x["frames"] for x in segs if x["type"] == "N"),
            "O_frames": sum(x["frames"] for x in segs if x["type"] == "O"),
            "total_frames": total_frames,
            "total_s": round(total_frames / 25.0, 2),
            "tts_trim_total_s": TTS["trim_total_s"],
        },
    }
    out = os.path.join(ROOT, "中间产物", "EDL_决策.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(edl, f, ensure_ascii=False, indent=2)
    print("EDL ->", out, "segs=%d total_frames=%d total_s=%.2f" % (len(segs), total_frames, total_frames / 25.0))
    for x in n_items:
        print("%s ep%02d %4d-%4d (%4d) sh=%d sc=%.0f sub=%.2f luma=%.0f %s" % (
            x["id"], x["ep"], x["s"], x["e"], x["frames"], x["shot_count"], x["score"], x["sub_frac"], x["luma_max"], x["shots"]))
    for sg in segs:
        if sg["type"] == "O":
            print(sg["id"], "ep%02d" % sg["source"]["ep"], sg["source"]["start_frame"], sg["source"]["end_frame_excl"],
                  "%.2f-%.2fs" % (sg["source"]["start_frame"] / 25.0, sg["source"]["end_frame_excl"] / 25.0),
                  "frames=%d" % sg["frames"], "in_db=%s out_db=%s" % (sg["entry_audit"]["rms_gap_db"], sg["exit_audit"]["rms_gap_db"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
