# -*- coding: utf-8 -*-
# 阶段4 生成 EDL（审核片 V1；先词后画，本剧 30fps 1080x1922）
# 口径：30fps；N 段长=ceil((trim_s+0.12)*30)；O 段三证定帧（字幕亮/落＋50ms RMS 气口＋逐帧 tile 看图）；
#       O 入点 ≤ 字幕亮帧，含≥0.3s 预卷（或镜头边界）；出口=声落/字幕落较晚者+15 帧，撞镜头边界/下一声回调并注明受限；
#       写 EDL 前跑 tools\工具_连切与短镜检查.py 同逻辑 preflight，FAIL 拒绝写盘。
import json, math, os, subprocess, sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = os.path.join(ROOT, "中间产物")
TOOLS = os.path.dirname(os.path.dirname(ROOT))
FPS = 30
VER = "V4"
EDL_FINAL = os.path.join(TMP, "EDL_决策.json")
EDL_TMP = os.path.join(TMP, "EDL_决策_tmp.json")

# N 段源镜：(ep, start_frame, end_frame_excl, 选择理由)
N_MAP = {
    "N001": (1, 0, 68, "开场：ep01 shot0 集市肉案/屠夫与狗（193帧取前68）：配「集市上 屠夫要当众杀一条大狗」；开场即冲突"),
    "N002": (1, 1090, 1139, "ep01 shot15 单镜（举手数数 59帧取前49）：配「他举起刀 数到二就要下手」"),
    "N003": (1, 655, 714, "ep01 shot9 黑虎趴地特写（含牌）：配「一条狗 居然开口说了人话」"),
    "N004": (1, 890, 927, "ep01 shot13 周大壮特写：配「还点了屠夫的名」"),
    "N005": (1, 1425, 1482, "ep01 shot22 围观老人（笑/说话）：配「围观的人都说 这狗哭了」"),
    "N006": (2, 1, 69, "ep02 shot0尾23（屠夫举刀）+shot1头45（沈山入画「等一下」）：配「刀要落下 有人喊了一声等一下」"),
    "N007": (2, 245, 318, "ep02 shot6 整镜（沈山特写 73帧）：配「他是养狗的 兜里就三十二块钱」（V4 加 / 停顿后 trim 变长，取整镜 245–318）"),
    "N008": (2, 351, 392, "ep02 shot8 周大壮特写「五十」：配「屠夫张口要五十」"),
    "N009": (2, 927, 1005, "ep02 shot18 沈山特写算账：配「他不慌不忙 给屠夫算了一笔账」"),
    "N010": (2, 1015, 1096, "ep02 shot18 同镜续（另取一段）：配「你二十块收的 卖不掉就砸手里了」"),
    "N011": (2, 1210, 1269, "ep02 shot21 周大壮听完降价：配「屠夫听完 居然真把价降了」"),
    "N012": (2, 1733, 1793, "ep02 shot31 周大壮蹲下解狗绳：配「屠夫松了绳 把狗交了出去」"),
    "N013": (2, 1950, 2015, "ep02 shot33 黑虎站起/沈山蹲旁：配「一条快没命的狗 就这么有了家」"),
    "N014": (3, 570, 621, "ep03 shot8 沈山手势「以后你住那」：配「进了家门 先立规矩」"),
    "N015": (3, 1408, 1484, "ep03 shot23 沈山特写「我现在就把你送回去」：配「你要是咬人 我现在就把你送回去」"),
    "N016": (3, 1300, 1354, "ep03 shot21 沈山特写「你咬不咬人」：配「三十二块 我宁可不要」"),
    "N017": (4, 20, 80, "ep04 shot0 大喇叭广播：配「可日子刚安稳一天 广播响了」"),
    "N018": (4, 290, 362, "ep04 shot3 沈山低头特写：配「养狗的正发愁 黑虎先看明白了」"),
    "N019": (4, 1385, 1475, "ep04 shot20 夜景赵德贵：配「赵德贵不是别人 就是村里的赵主任」"),
    "N020": (5, 1223, 1296, "ep05 shot16 夜狗场草堆黑虎现身：配「赵主任早盯上了 他家的狗场」"),
    "N021": (4, 580, 659, "ep04 shot7 沈山放狗入山「你走吧进山」：配「公社命令顶不住 他只能放狗走」"),
    "N022": (4, 847, 938, "ep04 shot12尾56+shot13头35 林间黑虎→黑虎特写：配「他把黑虎领进后山 让它躲过这三天」"),
    "N023": (4, 1306, 1370, "ep04 shot19 夜里两名跟班出院门：配「当天夜里 赵主任叫来俩跟班」"),
    "N024": (5, 1135, 1220, "ep05 shot15 油浇干草特写：配「打狗没打成 他转头就要烧狗场」"),
    "N025": (5, 618, 682, "ep05 shot8 夜色狗场远景/柴堆：配「可他不知道 黑虎根本没进山」"),
    "N026": (5, 688, 755, "ep05 shot8尾15+shot9全52 黑虎伏草垛：配「它绕回狗场 藏在草垛后面」"),
    "N027": (5, 1310, 1382, "ep05 shot17 黑虎绕柴堆现身：配「黑虎记着仇呢 谁放火就找谁」"),
    "N028": (5, 1001, 1095, "ep05 shot13 51+shot14 43 黑虎爪/瘦子倒油：配「瘦子刚浇上油 一抬头黑虎站跟前了」"),
    "N029": (5, 1649, 1745, "ep05 shot23 39+shot24 57 油瓶→裤裆油：配「吓得手一抖 一瓶油全浇进自己裤裆」"),
    "N030": (5, 1514, 1582, "ep05 shot20 47+shot21 21 瘦子蹲地回望黑虎：配「黑虎守着不让走 俩人全招了」"),
    "N031": (5, 1611, 1647, "ep05 shot22 瘦子/胖子对黑虎：配「是赵主任让干的」"),
    "N032": (7, 1225, 1270, "ep07 shot17 27（赵脚鞋特写）+shot18 18（黑虎叼鞋）：配「现场还落下了一只鞋」"),
    "N033": (6, 1277, 1367, "ep06 shot20 48+shot21 42 沈山带狗进村委会：配「养狗的拿着这只鞋 第二天进了村委会」"),
    "N034": (6, 1461, 1550, "ep06 shot23 沈山举鞋对质：配「鞋往桌上一放 问赵主任认不认识」"),
    "N035": (6, 1631, 1704, "ep06 shot26 42+shot27 31 赵德贵嘴硬「我哪认识」：配「赵主任嘴硬 一只破鞋我哪认识」"),
    "N036": (7, 545, 618, "ep07 shot9 赵德贵「你什么意思/少血口喷人」：配「赵主任脸皮厚 张嘴又编」"),
    "N037": (7, 783, 875, "ep07 shot11 赵德贵「在家点灯」特写：配「他说昨晚在家点灯 裤腿上的油是煤油」"),
    "N038": (7, 890, 974, "ep07 shot12 沈山特写「狗场后墙浇的是桐油」：配「狗场浇的是桐油 你身上是桐油味」"),
    "N039": (7, 1038, 1103, "ep07 shot13 38+shot14 27 赵德贵听/被戳穿：配「赵主任答不上来 起身想溜」"),
    "N040": (7, 1125, 1193, "ep07 shot15 43+shot16 25 赵退/黑虎现身：配「他刚退到门口 黑虎堵在那了」"),
    "N041": (7, 1286, 1359, "ep07 shot19 46+shot20 27 黑虎叼鞋/特写：配「黑虎扑上去 一口叼走他另一只鞋」"),
    "N042": (7, 1466, 1536, "ep07 shot22 赵德贵「沈山你带狗来打我你反了」：配「赵主任爬起来还喊 我是治保主任」"),
    "N043": (8, 380, 458, "ep08 shot6 村里老人说话：配「可他忘了 老邻居的眼睛都尖着呢」"),
    "N044": (8, 53, 117, "ep08 shot2 29+shot3 35 老人拄拐进门：配「话音刚落 老人拄着拐进门了」"),
    "N045": (8, 470, 531, "ep08 shot7 赵德贵脸色（刘二爷你一把年纪了）：配「这一回 赵主任没法再嘴硬了」"),
    "N046": (8, 1160, 1219, "ep08 shot17 赵德贵「这狗留不得」：配「可为了狗场 他还不死心」"),
    "N047": (8, 1753, 1818, "ep08 shot23 38+shot24 27 手掏油纸包：配「烧场不成 他转头就下毒」"),
    "N048": (8, 1685, 1744, "ep08 shot22 赵德贵下药：配「他弄来一包毒药 拌进肉里」"),
    "N049": (8, 1385, 1448, "ep08 shot19 赵德贵对跟班：配「还跟俩跟班说 这药狗闻不出来」"),
}

# O 段三证定帧：id -> (ep, S, E, sub_first, sub_last, onset_frame, note)
O_LIST = {
    "O001": (1, 1193, 1365, 1240, 1364, 1243,
             "ep01 黑虎「杀就杀 周大壮 绑我的是你 举刀的也是你 记着了」；S=1193=shot17 起点（该组镜头首镜「黑虎流泪特写」全镜45帧起，恢复原片原生镜头节奏：特写1.5s→趴地→泪眼；≤字幕亮1240；至起音1243约50帧1.67s预卷）；E=1365=shot20尾/镜头边界（字幕落1364，净余0帧，受限：撞镜头边界；下句「那狗哭了」字幕1372亮、声1377起）"),
    "O002": (2, 1275, 1371, 1282, 1353, 1285,
             "ep02 沈山「三十二 我兜里就三十二」；S=1275=shot22 镜头边界（≤字幕亮1282，至起音1285约10帧0.33s）；E=1371=shot23尾/镜头边界（字幕落1353，净余18帧≥15；下一声47.5s）"),
    "O003": (3, 1560, 1674, 1569, 1661, 1578,
             "ep03 黑虎「不咬好人」+「坏人看情况」；S=1560（≤字幕亮1569，预卷9帧；起音52.6s=1578约18帧0.6s）；E=1674=shot27 起点=shot26尾/镜头边界（字幕落1661，净余13帧受限：撞镜头边界1674）"),
    "O004": (3, 1939, 2176, 1956, 2161, 1956,
             "ep03 公社广播「公社通知 全公社所有家犬 3日内自行处理 逾期不处理的 由公社统一处理」；S=1939=shot31尾12帧+shot32（≤字幕亮1956；至起音1956约17帧0.57s）；E=2176（字幕落2161+15；跨shot33 18帧（2158–2176），无下句字幕/声）"),
    "O005": (4, 373, 507, 389, 506, 388,
             "ep04 黑虎「哎不冤 赵德贵打狗是假 要你狗场是真」；S=373=shot4 镜头边界（≤字幕亮389，至起音388`前 15帧0.5s`）；E=507=shot5尾/镜头边界（字幕落506，净余1帧受限：撞镜头边界）"),
    "O006": (4, 1493, 1698, 1510, 1683, 1513,
             "ep04 赵德贵「狗场后面堆着干草 你俩绕到后墙 把油浇上 火一点就走 别让人看见」；S=1493=shot20尾12帧+shot21（≤字幕亮1510，至起音1513约20帧0.67s）；E=1698（字幕落1683+15；跨shot22 19帧，无下句字幕/声）"),
    "O007": (5, 743, 935, 759, 917, 762,
             "ep05 黑虎内心「赵德贵 你亲眼看见的 但你看见的是我往山上跑 没看见我绕回来」；S=743=shot9尾12帧+shot10（≤字幕亮759，至起音762约19帧0.63s）；E=935=shot11尾/镜头边界（字幕落917，净余18帧）"),
    "O008": (6, 1706, 1908, 1718, 1907, 1722,
             "ep06 沈山「你左脚没鞋 这只右脚你的」→打狗队员「赵主任这鞋好像真是你的」→赵德贵「闭嘴」；S=1706=shot27尾12帧+shot28（≤字幕亮1718；至起音1722约16帧0.53s）；E=1908=片尾（总帧1908；字幕落1907，净余0帧，受限：撞片尾）"),
    "O009": (7, 1390, 1466, 1399, 1451, 1399,
             "ep07 黑虎「跑啊 你再跑」；S=1390（≤字幕亮1399，预卷9帧；起音1399）；E=1466（字幕落1451+15；跨shot22 15帧，谷底静音）"),
    "O010": (7, 1731, 1914, 1740, 1913, 1746,
             "ep07 沈山「昨晚来狗场放火的人是你指使的 你还要我说什么」→赵德贵「你你没证据」；S=1731（≤字幕亮1740，预卷9帧；起音1746）；E=1914=片尾（总帧1914；字幕落1913，净余1帧，受限：撞片尾）"),
    "O011": (8, 613, 811, 625, 799, 630,
             "ep08 刘二爷「你昨晚光着一只脚回家的 村东头卖豆腐的老陈看见了 你要不要我去把他叫来」；S=613=shot8尾12帧+shot9（=字幕亮625；至起音630约17帧0.57s）；E=811（=下一句字幕亮帧；字幕落799，净余11帧受限：撞下一句字幕亮811，下声816起）"),
    "O012": (8, 1944, 2123, 1951, 2121, 1953,
             "ep08 赵德贵「明天晚上 你俩去狗场后面 把肉扔进去 它吃了 天亮就是一条死狗」；S=1944（上句字幕落1943后1帧；≤字幕亮1951，至起音1953 9帧0.3s）；E=2123=片尾（总帧2123；字幕落2121，净余2帧，受限：撞片尾）"),
}

# O 段入点前推 12 帧带入上一镜时，若含上一句尾音 → 静音窗（Ref02：静音到上一句尾音结束点，本句起音前恢复）
# 值 = 静音截止帧（source frame，excl）；从 S 静到该帧
MUTE_HEAD_UNTIL = {"O006": 1504, "O008": 1717, "O011": 618}

ORDER = ["N001", "N002", "O001", "N003", "N004", "N005", "N006", "N007", "N008", "N009", "N010", "N011", "O002",
         "N012", "N013", "N014", "N015", "N016", "O003", "N017", "O004", "N018", "O005", "N019", "N020", "N021", "N022", "N023",
         "O006", "N024", "N025", "O007", "N026", "N027", "N028", "N029", "N030", "N031", "N032", "N033", "N034", "N035",
         "O008", "N036", "N037", "N038", "N039", "N040", "N041", "O009", "N042", "O010", "N043", "N044", "O011", "N045", "N046",
         "N047", "N048", "N049", "O012"]


def main():
    states = json.load(open(os.path.join(ROOT, "索引", "镜头字幕状态.json"), encoding="utf-8"))
    tts_list = json.load(open(os.path.join(ROOT, "解说配音", "tts_裁剪_%s.json" % VER), encoding="utf-8"))["sentences"]
    tts = {s["id"]: s for s in tts_list}
    ep_tot = {}
    for ep in range(1, 9):
        ep_tot[ep] = json.load(open(os.path.join(ROOT, "索引", "镜头表", "ep%02d.json" % ep), encoding="utf-8"))["total_frames"]
    segs = []
    out_frame = 0
    for item in ORDER:
        if item.startswith("N"):
            nid = item
            t = tts[nid]
            need = int(math.ceil((t["trim_s"] + 0.12) * FPS))
            ep, st, en_anchor, why = N_MAP[nid]
            en = st + need  # 按最新 TTS trim_s 实测重算段长（N 段长=ceil((trim+0.12)*30)）
            if not (0 <= st < en <= ep_tot[ep]):
                raise RuntimeError("%s OOB" % nid)
            shots = states["ep%02d" % ep]["shots"]
            ov = [s for s in shots if s["end_frame_excl"] > st and s["start_frame"] < en]
            if any(s["bright_any"] for s in ov):
                raise RuntimeError("%s hits bright shot" % nid)
            shot_frames = [[s["index"], max(st, s["start_frame"]), min(en, s["end_frame_excl"])] for s in ov]
            wsum = sum(s["sub_frac"] * (min(en, s["end_frame_excl"]) - max(st, s["start_frame"])) for s in ov)
            avg = round(wsum / need, 2)
            lm = round(max(s["luma_max"] for s in ov), 1)
            seg = {
                "id": nid, "type": "N", "num": t["num"], "text": t["text"], "trim_wav": t["trim_wav"],
                "trim_s": t["trim_s"], "frames": need, "out_start_frame": out_frame,
                "source": {"ep": ep, "start_frame": st, "end_frame_excl": en},
                "shot_count": len(shot_frames), "shot_frames": shot_frames,
                "sub_frac": avg, "luma_max": lm,
                "selected_reason": "%s；段长=ceil((trim_s+0.12)*30)=ceil((%.2f+0.12)*30)=%d帧；跨%d镜%s；原字幕均占比%.2f；luma_max %.1f；无bright_any" % (
                    why, t["trim_s"], need, len(shot_frames), str(shot_frames), avg, lm),
                "reason": "先词后画：%s" % t["text"],
                "entry_frame": st, "entry_time_s": round(st / FPS, 2),
                "exit_frame_excl": en, "exit_time_s": round(en / FPS, 2),
            }
            segs.append(seg)
            out_frame += need
        else:
            oid = item
            ep, S, E, sub_first, sub_last, onset_f, note = O_LIST[oid]
            if not (0 <= S < E <= ep_tot[ep]):
                raise RuntimeError("%s OOB" % oid)
            shots = states["ep%02d" % ep]["shots"]
            ov = [s for s in shots if s["end_frame_excl"] > S and s["start_frame"] < E]
            if any(s["bright_any"] for s in ov):
                raise RuntimeError("%s hits bright shot" % oid)
            shot_frames = [[s["index"], max(S, s["start_frame"]), min(E, s["end_frame_excl"])] for s in ov]
            pre_roll = sub_first - S
            entry_audit = {
                "entry_frame": S, "subtitle_frame": sub_first, "entry_le_subtitle": S <= sub_first,
                "pre_roll_frames": pre_roll, "pre_roll_s": round(pre_roll / FPS, 3),
                "speech_onset_frame": onset_f, "pre_roll_to_speech_frames": onset_f - S,
                "prev_sub_last_frame": None,
            }
            exit_audit = {
                "exit_frame_excl": E, "subtitle_last_frame": sub_last,
                "clean_margin_frames_after_subtitle": (E - 1) - sub_last,
                "margin_frames_after_sub_last": (E - 1) - sub_last,
                "restriction": note,
                "note": note,
            }
            seg = {
                "id": oid, "type": "O", "frames": E - S, "out_start_frame": out_frame,
                "source": {"ep": ep, "start_frame": S, "end_frame_excl": E},
                "shot_count": len(shot_frames), "shot_frames": shot_frames,
                "sub_first_frame": sub_first, "sub_last_frame": sub_last,
                "onset_frame": onset_f,
                "entry_audit": entry_audit, "exit_audit": exit_audit,
                "mute_head_until_frame": MUTE_HEAD_UNTIL.get(oid),
                "selected_reason": note + ("；静音窗[f%d,f%d)（上一句尾音，起音前已自然静默）" % (S, MUTE_HEAD_UNTIL[oid]) if oid in MUTE_HEAD_UNTIL else ""),
                "reason": "原声：%s" % note.split("；")[0],
            }
            segs.append(seg)
            out_frame += E - S
    total = out_frame
    edl = {
        "drama": "黑虎守村记", "ver": "V1", "fps": FPS, "ts_ver": VER,
        "total_frames": total, "total_s": round(total / FPS, 2), "segment_count": len(segs),
        "order": ORDER, "segments": segs,
        "short_cut_allow": [],
        "notes": "审核片 V1；解说字幕双字幕（ASS 在上，原片烧录字幕保留原位）；O 段原声，N 段原片静音＋TTS 解说；详见 分析\\字幕样式标定.md",
    }
    with open(EDL_TMP, "w", encoding="utf-8") as f:
        json.dump(edl, f, ensure_ascii=False, indent=2)
    print("total_frames=%d (%.2fs) segs=%d (N=%d O=%d)" % (
        total, total / FPS, len(segs), sum(1 for s in segs if s["type"] == "N"), sum(1 for s in segs if s["type"] == "O")))

    # preflight：连切/短镜检查（写 EDL 前必过；FAIL 拒绝写盘）
    checker = os.path.join(TOOLS, "tools", "工具_连切与短镜检查.py")
    shot_table = os.path.join(ROOT, "索引", "镜头表.json")
    out_j = os.path.join(TMP, "连切短镜检查_preflight.json")
    r = subprocess.run([sys.executable, checker, "--edl", EDL_TMP, "--shot-table", shot_table,
                        "--out", out_j, "--no-video"],
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    print(r.stdout[-4000:])
    if r.returncode != 0:
        print(r.stderr[-2000:])
        print("PREFLIGHT FAIL -> 拒绝写 EDL 最终文件")
        return 1
    with open(EDL_FINAL, "w", encoding="utf-8") as f:
        json.dump(edl, f, ensure_ascii=False, indent=2)
    print("EDL ->", EDL_FINAL)
    return 0


if __name__ == "__main__":
    sys.exit(main())
