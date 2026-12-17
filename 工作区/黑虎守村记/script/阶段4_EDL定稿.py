# -*- coding: utf-8 -*-
# 阶段4 EDL 定稿：在草稿基础上按三证裁定重定 O 段源帧、弃选不可切段，重算帧账并校验同集重叠。
# 用法: python script\阶段4_EDL定稿.py
# 输入: 中间产物\EDL_草稿.json
# 输出: 中间产物\EDL_决策.json
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FPS = 30

# O 段三证裁定（集, 入帧, 出帧独占, 理由）
O_FINAL = {
    "O001": (5, 750, 923,
             "入 f750：烧录字幕亮帧 f759 前 9 帧预卷，RMS 气口 −37.7dB；出 f923：第一句后紧接同段独白第二句（f827 起，气口 <15 帧），按规则扩至整段独白结束（30.27s 谷底 −32.4dB）＋15 帧余量，口型已闭合。"),
    "O002": (10, 1232, 1354,
             "入 f1232：上一句语音 f1222 结束后的气口（f1223–1244 均 −28~−37dB），本句起音 f1245，预卷 13 帧；出 f1354：字幕落幕 f1352 后的谷底（f1346–1354 均 ≈−35dB）；45.2s 起为无字幕非台词声（ASR 无对应词），受限余量注明。"),
    "O004": (21, 1596, 1658,
             "入 f1596：字幕亮帧 f1607 前 11 帧（0.37s 预卷），前为上一句喊声尾音，以口型/抬头动作定；出 f1658：−27dB 环境气口，下一声 f1660 前。"),
    "O005": (28, 1866, 1904,
             "入 f1866：谷底 −29.8dB，起音 f1870 前 4 帧预卷（受限：上一句语音贴到 f1865，无更长气口）；出 f1904：片尾末帧（撞片尾，受限注明），声落 f1903 ≈−31dB。"),
}
# 弃选登记
O_DROPPED = {
    "O003": "ep16「我看了半天，这狗训练有素，听命令，不咬人」弃选：连续台词之间无 ≥15 帧气口（f2285/f2310/f2335/f2351 谷均仅 3–4 帧），烧录字幕跨镜连显，无法在不带进下一句的前提下整句切出；定稿第 48 句已由解说转述。",
}


def main():
    edl = json.load(open(os.path.join(ROOT, "中间产物", "EDL_草稿.json"), encoding="utf-8"))
    segs = []
    out_frame = 0
    n_o = 0
    for sg in edl["segments"]:
        if sg["type"] == "O":
            if sg["id"] in O_DROPPED:
                continue
            ep, st, en, why = O_FINAL[sg["id"]]
            n_o += 1
            sg = dict(sg)
            sg["id"] = "O%03d" % n_o
            sg["source"] = {"ep": ep, "start_frame": st, "end_frame_excl": en}
            sg["frames"] = en - st
            sg["note"] = why
            sg["certified"] = True
            sg["entry_frame"] = st
            sg["exit_frame_excl"] = en
            sg["entry_time_s"] = round(st / FPS, 3)
            sg["exit_time_s"] = round(en / FPS, 3)
        sg["out_start_frame"] = out_frame
        out_frame += sg["frames"]
        segs.append(sg)

    # 同集源帧重叠检查（N 与 O 都查）
    ranges = {}
    for s in segs:
        ranges.setdefault(s["source"]["ep"], []).append(
            (s["source"]["start_frame"], s["source"]["end_frame_excl"], s["id"]))
    overlaps = []
    for ep, arr in ranges.items():
        arr.sort()
        for i in range(len(arr)):
            for j in range(i + 1, len(arr)):
                if arr[i][1] > arr[j][0]:
                    overlaps.append("%s vs %s ep%02d [%d,%d)/[%d,%d)" % (
                        arr[i][2], arr[j][2], ep, arr[i][0], arr[i][1], arr[j][0], arr[j][1]))
    if overlaps:
        raise RuntimeError("source overlaps: %s" % overlaps)

    n_segs = [s for s in segs if s["type"] == "N"]
    o_segs = [s for s in segs if s["type"] == "O"]
    edl2 = dict(edl)
    edl2["version"] = "V1"
    edl2["total_frames"] = out_frame
    edl2["total_s"] = round(out_frame / FPS, 2)
    edl2["segment_count"] = len(segs)
    edl2["segments"] = segs
    edl2["spec"] = ("审核片 V1：先词后画；N 段按句→剧情集映射在同集无字幕长镜顺序取段（不足回落低字幕占比镜）；"
                    "O 段三入三出按三证定帧，O003 弃选登记；全片同集 N/O 源帧零重叠；看片版保留原字幕（双字幕）。")
    edl2["frame_ledger"] = {
        "N_count": len(n_segs), "O_count": len(o_segs),
        "N_frames": sum(s["frames"] for s in n_segs),
        "O_frames": sum(s["frames"] for s in o_segs),
        "total_frames": out_frame,
        "total_s": round(out_frame / FPS, 2),
        "N_tts_total_s": round(sum(s["trim_s"] for s in n_segs), 2),
        "O_total_s": round(sum(s["frames"] for s in o_segs) / FPS, 2),
        "O_share": round(sum(s["frames"] for s in o_segs) / out_frame, 4),
    }
    edl2["deletion_registry"] = list(O_DROPPED.values())
    out = os.path.join(ROOT, "中间产物", "EDL_决策.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(edl2, f, ensure_ascii=False, indent=2)
    print("EDL -> %s" % out)
    print("segs=%d N=%d O=%d total=%d (%.2fs, %.2f min)" % (
        len(segs), len(n_segs), len(o_segs), out_frame, out_frame / FPS, out_frame / FPS / 60))
    print("N_s=%.1f O_s=%.1f tts_s=%.1f" % (
        sum(s["frames"] for s in n_segs) / FPS, sum(s["frames"] for s in o_segs) / FPS,
        sum(s["trim_s"] for s in n_segs)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
