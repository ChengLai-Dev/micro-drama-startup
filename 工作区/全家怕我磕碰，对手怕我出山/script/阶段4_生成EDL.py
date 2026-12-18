# -*- coding: utf-8 -*-
# 阶段4 生成 EDL（审核片 V1《全家怕我磕碰，对手怕我出山》；25fps）
# 口径：N 段长=ceil((trim_s+0.12)*25)；N 段优先单镜/宽景连续段；不跨 bright_any 镜头；
#       O 段三证定帧（entry≤字幕亮帧、pre_roll_to_speech≥7 帧；出口字幕/声落+15 帧，受限逐段注明）；
#       先词后画（N 画面依定稿语义选）；同集源帧零重叠；EDL 写盘前跑 tools\工具_连切与短镜检查.py preflight。
import json, math, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = os.path.join(ROOT, "中间产物")
FPS = 25

# N 段选镜（先词后画；依定稿语义选）：id -> (ep, start_frame, reason)
N_MAP = {
    "N001": (102, 128, "ep102 shot3 电话听筒（绑匪拨电话）"),
    "N002": (102, 0, "ep102 shot0+shot1 陆骁被绑坐椅上（电话那头 二儿子）"),
    "N003": (102, 406, "ep102 shot8 陆骁挨打脸（话没说完 棍子落下）"),
    "N004": (102, 481, "ep102 shot9 电话与绑匪（开出条件）"),
    "N005": (82, 436, "ep82 shot11 陆家三人护她出行（陆家上下最怕她磕碰）"),
    "N006": (82, 217, "ep82 shot6 她切水果（切水果划破点皮）"),
    "N007": (82, 3595, "ep82 shot78+shot79 叫家庭医生（家庭医生叫来）"),
    "N008": (82, 3848, "ep82 shot86 厨房所有水果刀全撤了"),
    "N009": (82, 4189, "ep82 shot91 陆骁「还得我妈自己切」/厨子换掉"),
    "N010": (82, 4497, "ep82 shot96 她端坐被全家捧着（被全家捧着的娇气太太）"),
    "N011": (102, 531, "ep102 shot10 她握电话（可她一开口）"),
    "N012": (102, 1330, "ep102 shot22尾+shot23 她「别围 我去换他」话尾（拦下围码头的人）"),
    "N013": (102, 1384, "ep102 shot24+shot25 丈夫「不行」→她「他指定我去」（丈夫当场就说不行）"),
    "N014": (103, 275, "ep103 shot4 她含泪回话（她红着眼回了一句）"),
    "N015": (103, 383, "ep103 shot5 丈夫拦她（丈夫说什么也不肯让她一个人去）"),
    "N016": (103, 679, "ep103 shot9 她握住丈夫手（她看着丈夫 只提了一个条件）"),
    "N017": (103, 793, "ep103 shot11 她「可以跟但必须按我的方式」（她敢说这话）"),
    "N018": (82, 31, "ep82 shot1 她自述豪门陆家最娇气阔太（被全家怕磕碰的娇气太太）"),
    "N019": (82, 1180, "ep82 shot31 她持械冷脸（曾是黑月组织最狠的头号杀手）"),
    "N020": (82, 840, "ep82 shot21 码头打斗（三年前杀光黑月七名高层）"),
    "N021": (82, 1298, "ep82 shot34 雪夜提箱走（带着黑月组织的暗码和底册跑了）"),
    "N022": (82, 935, "ep82 shot22+shot23 打斗/转身（最信任的搭档从背后打了她一枪）"),
    "N023": (82, 1738, "ep82 shot45 黑帮持枪杀入（如今黑月的头目就是这个搭档）"),
    "N024": (82, 1435, "ep82 shot37+shot38 陆沉扶她（丈夫在雪地里救了她的命）"),
    "N025": (82, 1602, "ep82 shot42 她坐家中（她发誓这辈子再不碰刀枪）"),
    "N026": (82, 4571, "ep82 shot97 全家围坐（只安心当这个被宠着的陆太太）"),
    "N027": (102, 953, "ep102 shot17 电话特写（可黑月没打算放过她）"),
    "N028": (102, 1078, "ep102 shot20 陆老爷子（如今对方绑她儿子 就是逼她出山）"),
    "N029": (103, 311, "ep103 shot4 她凝重特写（她太了解黑月这个老对手了）"),
    "N030": (105, 92, "ep105 shot2 她雨夜码头（码头边只要多出一辆陌生车）"),
    "N031": (105, 629, "ep105 shot13+shot14 二楼枪手列枪（屋顶上只要多出一杆枪）"),
    "N032": (102, 357, "ep102 shot7 蒙面人挥棍（对方就会先杀她儿子）"),
    "N033": (105, 308, "ep105 shot6 她按铁门（所以她不许任何人靠近码头）"),
    "N034": (103, 1075, "ep103 shot15 发报机（只让家里人守着一台电报机）"),
    "N035": (104, 534, "ep104 shot11 乱发青年（黑月里早有人盯着头目这位置）"),
    "N036": (103, 1468, "ep103 shot22 手按电键发报（一封电报发进了黑月老巢）"),
    "N037": (104, 595, "ep104 shot12 撬箱取电台（消息是真是假 根本没人去查）"),
    "N038": (104, 346, "ep104 shot7 灯下老者盘账（黑月自己人先乱了）"),
    "N039": (104, 764, "ep104 shot15 手拔枪（有人拔枪 有人翻脸）"),
    "N040": (104, 696, "ep104 shot14 长衫男腰枪（有人已在盘算 怎么坐上那个位置）"),
    "N041": (104, 1178, "ep104 shot24 手按夜枭牌纸（而她要的 就是这个）"),
    "N042": (105, 0, "ep105 shot0 怀表（午夜 七号仓库）"),
    "N043": (105, 247, "ep105 shot5 她走向仓库铁门（她真的一个人来了）"),
    "N044": (105, 699, "ep105 shot16 仓库全景二楼枪手（仓库二楼早就站着一排黑月枪手）"),
    "N045": (105, 759, "ep105 shot17+shot18 蒙面头目举枪（蒙面头目拿枪指着她）"),
    "N046": (105, 941, "ep105 shot21尾+shot22头 枪口/她特写（她半点不慌只冷冷回了一句）"),
    "N047": (105, 1097, "ep105 shot23 头目扯她（话音没落）"),
    "N048": (105, 1240, "ep105 shot27尾+shot28 刀架陆骁脖子（一把刀架上了她儿子的脖子）"),
    "N049": (105, 1293, "ep105 shot29 她仰脸（还有人一把揪住了她的衣领）"),
    "N050": (105, 567, "ep105 shot12 她沉静特写（她脸上一点慌都没有）"),
    "N051": (105, 1498, "ep105 shot33 她抬手两根手指（只抬起手 伸出两根手指）"),
    "N052": (105, 1542, "ep105 shot33尾+shot34头 点胸口（又点了点自己的胸口）"),
    "N053": (105, 361, "ep105 shot7 她推门入仓（这是她给二楼黑月枪手的信号）"),
    "N054": (104, 1117, "ep104 shot23 她与图纸（她一条假电报 说杀头目就能上位）"),
    "N055": (104, 652, "ep104 shot13 手按电台（黑月自己人先打了起来）"),
    "N056": (105, 1373, "ep105 shot31 蒙面头目喝令（二楼一排枪手齐刷刷调转枪口）"),
    "N057": (105, 1435, "ep105 shot32 二楼枪手列枪（所有的枪全对准了蒙面头目）"),
    "N058": (105, 501, "ep105 shot11 陆骁被绑椅上（绑匪绑了她儿子 逼她一个人来换）"),
    "N059": (105, 1679, "ep105 shot37 仓库远景（哪会想到）"),
    "N060": (82, 3259, "ep82 shot69+shot70 她端草莓/切草莓（这个被全家怕磕碰的娇气太太）"),
    "N061": (82, 2844, "ep82 shot63 她冷脸特写（她就是黑月最怕出山的头号杀手）"),
}

# O 段：(id, ep, S, E, sub_first, sub_last, onset_s, note)
O_LIST = [
    ("O01", 102, 278, 326, 286, 318, 11.44, "ep102 二儿子「妈，别来！」；S=278（≤字幕亮 f286，预卷8帧/距起音0.32s）；E=326（受限：下一句字幕『他们要的根本不是…』f326 亮，定稿要求掐在『他们要…』前，余量回调至7帧；f325 口型已闭）"),
    ("O02", 102, 615, 921, 623, 896, 24.96, "ep102 绑匪（电话）「午夜之前，一个人来西港七号码头，带上组织暗码和机密底册，否则，我就把陆二少一块一块寄回陆家。」；S=615（shot12 起，≤字幕亮 f623，预卷8帧/距起音9帧0.36s）；E=921（字幕 f896 落、声落≈f896，余量24帧≥15；f897 起 shot16 静默画面，下一声 f967）"),
    ("O03", 102, 1220, 1330, 1228, 1314, 49.28, "ep102 护卫「我去点人，先把西港围住」→ 她「别围，我去换他」；S=1220（≤字幕亮 f1228，预卷8帧/距起音12帧）；E=1330（字幕落幕 f1314，声落≈f1314，余量15帧）"),
    ("O04", 102, 1598, 1700, 1606, 1692, 64.24, "ep102 她「可儿子是因为我被抓的」→ 丈夫「他也是我儿子」；S=1598（≤字幕亮 f1606，预卷8帧/距起音8帧）；E=1700（受限：f1700 起源镜#29 闪白 luma254，不得跨入，余量回调至7帧）"),
    ("O05", 103, 64, 176, 72, 172, 2.88, "ep103 丈夫「救他不是你一个人的事，别一出事就把我们都往外推。」；S=64（shot1 内≤字幕亮 f72，预卷8帧/距起音8帧）；E=176（受限：下一声 f176 抬头，字幕落幕 f172 后气口仅 f173–175，余量3帧）"),
    ("O06", 103, 459, 630, 477, 604, 19.08, "ep103 她「这次听我的，儿子要带回来，你也得回来。」；S=459（跨 shot5尾12帧+shot6，≤字幕亮 f477，预卷18帧/距起音18帧）；E=630（字幕落幕 f604，声落≈f604，余量25帧）"),
    ("O07", 103, 1207, 1345, 1212, 1327, 48.56, "ep103 她「不必人人都听，只要有人想坐夜枭的位置，他就得分神防自己人。」；S=1207（shot18 起=镜头边界，≤字幕亮 f1212，距起音 f1214 7帧；预卷5帧因前镜尾残片<12帧不可取）；E=1345（字幕落幕 f1327，声落≈f1327，余量17帧；含 shot19 首12帧）"),
    ("O08", 104, 194, 333, 201, 317, 8.16, "ep104 电报播报「七号仓库出现叛徒，凡击杀夜枭者可取代他，成为黑月新首领。」；S=194（shot4 起=镜头边界，≤字幕亮 f201，距起音 f204 10帧）；E=333（字幕落幕 f317，声落≈f317，余量15帧；含 shot6 首15帧）"),
    ("O09", 105, 844, 892, 851, 876, 34.04, "ep105 蒙面头目「暗码和底册呢？」；S=844（≤字幕亮 f851，预卷7帧/距起音7帧）；E=892（字幕落幕 f876，余量15帧；含 shot20 首15帧）"),
    ("O10", 105, 992, 1097, 999, 1079, 40.00, "ep105 她「夜枭连见我都不敢，让你来替他死。」；S=992（≤字幕亮 f999，预卷7帧/距起音8帧）；E=1097（字幕落幕 f1079，余量17帧；含 shot23 首24帧）"),
    ("O11", 105, 1118, 1240, 1126, 1219, 45.00, "ep105 蒙面头目「东西交出来」→ 她「先放人」→ 蒙面头目「你没有资格谈条件」；S=1118（shot24 起=镜头边界，≤字幕亮 f1126，距起音 f1125 7帧）；E=1240（字幕落幕 f1219，余量20帧；含 shot27 首24帧）"),
    ("O12", 105, 1613, 1670, 1629, 1650, 65.20, "ep105 她「二楼反了」（停点）；S=1613（含 shot34尾12帧，≤字幕亮 f1629，距起音17帧；避开 f1623–1624 原片白闪转场过短不可单独作预卷）；E=1670（字幕落幕 f1650，余量19帧；含 shot36 尾24帧）"),
]

ORDER = ["N001","N002","O01","N003","N004","O02","N005","N006","N007","N008","N009","N010","N011","N012",
         "O03","N013","N014","O04","N015","O05","N016","O06","N017","N018","N019","N020","N021","N022","N023","N024",
         "N025","N026","N027","N028","N029","N030","N031","N032","N033","N034","N035","O07","N036","O08",
         "N037","N038","N039","N040","N041","N042","N043","N044","N045","O09","N046","O10","O11",
         "N047","N048","N049","N050","N051","N052","N053","N054","N055","N056","N057","N058","N059","N060","N061","O12"]


def main():
    states = json.load(open(os.path.join(ROOT, "索引", "镜头字幕状态.json"), encoding="utf-8"))
    tts_list = json.load(open(os.path.join(ROOT, "解说配音", "tts_裁剪_V1.json"), encoding="utf-8"))["sentences"]
    tts = {s["id"]: s for s in tts_list}
    ep_tot = {}
    for ep in (82, 102, 103, 104, 105):
        ep_tot[ep] = json.load(open(os.path.join(ROOT, "索引", "镜头表", "ep%02d.json" % ep), encoding="utf-8"))["total_frames"]
    o_by_id = {x[0]: x for x in O_LIST}
    segs = []
    out_frame = 0
    for item in ORDER:
        if item.startswith("N"):
            t = tts[item]
            need = int(math.ceil((t["trim_s"] + 0.12) * FPS))
            ep, st, why = N_MAP[item]
            en = st + need
            if not (0 <= st < en <= ep_tot[ep]):
                raise RuntimeError("%s OOB ep%d %d-%d (tot %d)" % (item, ep, st, en, ep_tot[ep]))
            shots = states["ep%02d" % ep]["shots"]
            ov = [s for s in shots if s["end_frame_excl"] > st and s["start_frame"] < en]
            if any(s["bright_any"] for s in ov):
                raise RuntimeError("%s hits bright shot %s" % (item, [s["index"] for s in ov if s["bright_any"]]))
            shot_frames = [[s["index"], max(st, s["start_frame"]), min(en, s["end_frame_excl"])] for s in ov]
            for si, a, b in shot_frames:
                if b - a < 12:
                    raise RuntimeError("%s cross-shot fragment <%d: shot%d %d-%d (%d)" % (item, 12, si, a, b, b - a))
            wsum = sum(s["sub_frac"] * (min(en, s["end_frame_excl"]) - max(st, s["start_frame"])) for s in ov)
            avg = round(wsum / need, 2)
            lm = round(max(s["luma_max"] for s in ov), 1)
            seg = {
                "id": item, "type": "N", "num": t["num"], "text": t["text"], "trim_wav": t["trim_wav"],
                "trim_s": t["trim_s"], "frames": need, "out_start_frame": out_frame,
                "source": {"ep": ep, "start_frame": st, "end_frame_excl": en},
                "shot_count": len(shot_frames), "shot_frames": shot_frames,
                "sub_frac": avg, "luma_max": lm,
                "selected_reason": "%s；段长=ceil((trim_s+0.12)*25)=ceil((%.2f+0.12)*25)=%d帧；跨%d镜%s；平均原字幕占比%.2f；luma_max %.1f；无bright_any" % (
                    why, t["trim_s"], need, len(shot_frames), str(shot_frames), avg, lm),
                "reason": "先词后画：%s" % t["text"],
                "entry_frame": st, "entry_time_s": round(st / FPS, 2),
                "exit_frame_excl": en, "exit_time_s": round(en / FPS, 2),
            }
            segs.append(seg)
            out_frame += need
        else:
            _, ep, S, E, sub_first, sub_last, onset_s, note = o_by_id[item]
            if not (0 <= S < E <= ep_tot[ep]):
                raise RuntimeError("%s OOB" % item)
            shots = states["ep%02d" % ep]["shots"]
            ov = [s for s in shots if s["end_frame_excl"] > S and s["start_frame"] < E]
            shot_frames = [[s["index"], max(S, s["start_frame"]), min(E, s["end_frame_excl"])] for s in ov]
            # O boundary fragments >=12；内部片段 <12 不允许
            for i, (si, a, b) in enumerate(shot_frames):
                if b - a < 12:
                    raise RuntimeError("%s O cross-shot fragment: shot%d %d-%d (%d)" % (item, si, a, b, b - a))
            pre_roll = sub_first - S
            onset_frame = int(round(onset_s * FPS))
            entry_audit = {
                "entry_frame": S, "subtitle_frame": sub_first, "entry_le_subtitle": S <= sub_first,
                "pre_roll_frames": pre_roll, "pre_roll_s": round(pre_roll / FPS, 3),
                "speech_onset_s": onset_s, "pre_roll_to_speech_frames": onset_frame - S,
                "prev_subtitle_last_frame": None,
            }
            exit_audit = {
                "exit_frame_excl": E, "last_frame": E - 1,
                "subtitle_last_frame": sub_last,
                "clean_margin_frames_after_subtitle": (E - 1) - sub_last,
                "margin_ge_15": ((E - 1) - sub_last) >= 15,
                "note": note,
            }
            if entry_audit["pre_roll_to_speech_frames"] < 7:
                raise RuntimeError("%s pre_roll_to_speech<7: %d" % (item, entry_audit["pre_roll_to_speech_frames"]))
            if not entry_audit["entry_le_subtitle"]:
                raise RuntimeError("%s entry>subtitle" % item)
            seg = {
                "id": item, "type": "O", "text": note, "frames": E - S, "out_start_frame": out_frame,
                "source": {"ep": ep, "start_frame": S, "end_frame_excl": E},
                "shot_count": len(shot_frames), "shot_frames": shot_frames,
                "entry_audit": entry_audit, "exit_audit": exit_audit,
                "selected_reason": note,
                "reason": "原声三证定帧：%s" % note,
                "entry_frame": S, "entry_time_s": round(S / FPS, 2),
                "exit_frame_excl": E, "exit_time_s": round(E / FPS, 2),
            }
            segs.append(seg)
            out_frame += E - S

    # same-episode zero overlap
    ranges = {}
    for s in segs:
        ranges.setdefault(s["source"]["ep"], []).append((s["source"]["start_frame"], s["source"]["end_frame_excl"], s["id"]))
    overlaps = []
    for ep, arr in ranges.items():
        arr.sort()
        for i in range(len(arr)):
            for j in range(i + 1, len(arr)):
                a0, a1, aid = arr[i]; b0, b1, bid = arr[j]
                if a1 > b0:
                    overlaps.append("%s vs %s ep%02d [%d,%d)/[%d,%d)" % (aid, bid, ep, a0, a1, b0, b1))
    if overlaps:
        raise RuntimeError("source overlaps: %s" % overlaps)

    n_segs = [s for s in segs if s["type"] == "N"]
    o_segs = [s for s in segs if s["type"] == "O"]
    total_frames = out_frame
    n_frames = sum(s["frames"] for s in n_segs)
    o_frames = sum(s["frames"] for s in o_segs)
    if [s["id"] for s in n_segs] != ["N%03d" % i for i in range(1, 62)]:
        raise RuntimeError("N ids not sequential")
    if [s["id"] for s in o_segs] != ["O%02d" % i for i in range(1, 13)]:
        raise RuntimeError("O ids not sequential")
    edl = {
        "version": "V1",
        "drama": "全家怕我磕碰，对手怕我出山",
        "fps": FPS,
        "total_frames": total_frames,
        "total_s": round(total_frames / FPS, 2),
        "segment_count": len(segs),
        "generated_by": "script/阶段4_生成EDL.py",
        "spec": "审核片 V1：61 N + 12 O = 73 段；先词后画；N 段长=ceil((trim_s+0.12)*25)；O 段三证定帧（entry≤字幕亮帧、pre_roll_to_speech≥7帧；出口余量≥15帧，受限 O01/O04/O05 注明）；同集源帧零重叠；保留原片烧录字幕（双字幕注明）；停点 O12 ep105 65–66s『二楼反了』；EDL 写盘前须过 连切与短镜检查 preflight",
        "segments": segs,
        "deletion_registry": [
            {"candidate": "ep82–ep101 寿宴反杀/身份揭晓/公馆炸药/家人交底", "type": "原片大回合", "reason": "选线决策主动不讲（自然要 4–5 分钟，超上限；停点要停在后果未展开处）；ep82 仅取反差日常与雪地救援闪回画面"},
            {"candidate": "ep106 救出儿子及后续清剿", "type": "原片大回合", "reason": "选线决策主动不讲；停点 O12 ep105 65–66s『二楼反了』后不再展开"},
            {"candidate": "定稿原声点 ep103 47–53s 程野问句「他们还会听您的？」", "type": "原声点", "reason": "第5轮预检采纳：原声 O ep103 缩为 48–53s 只留她答句，去问句（『您/他们』在文本分窗里指代不清）"},
            {"candidate": "定稿 O 粗标 ep102 49–53s 中程野「我去点人，先把西港围住」前两镜后段", "type": "原声段内", "reason": "O03 含整句（f1220–1330）：程野「我去点人，先把西港围住」+ 她「别围，我去换他」"},
            {"candidate": "ep82 闪回段落（18–33、34–40、43–66 等）未入 N 的其余部分", "type": "N 画面未取", "reason": "N 段按定稿语义取最贴合镜头，同一源镜不同时入多段"},
            {"candidate": "ep105 49–54s 动作段中部分画面", "type": "N 画面未取", "reason": "O11 已含 44–48s 台词；49s 以后部分画面给 N048/N049 三证镜头"},
        ],
        "frame_ledger": {
            "N_count": len(n_segs), "O_count": len(o_segs),
            "N_frames": n_frames, "O_frames": o_frames,
            "total_frames": total_frames, "total_s": round(total_frames / FPS, 2),
            "tts_trim_total_s": round(sum(s["trim_s"] for s in n_segs), 2),
            "O_total_s": round(o_frames / FPS, 2),
            "O_share": round(o_frames / total_frames, 4),
        },
        "short_cut_allow": [],
    }
    out_path = os.path.join(TMP, "EDL_决策.json")
    # 先写临时文件，preflight 通过后才落正式
    tmp_path = os.path.join(TMP, "EDL_决策.preflight.json")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(edl, f, ensure_ascii=False, indent=2)
    print("EDL candidate ->", tmp_path)
    print("segs=%d N=%d O=%d total_frames=%d total_s=%.2f N_fr=%d O_fr=%d O_s=%.2f O_share=%.1f%%" % (
        len(segs), len(n_segs), len(o_segs), total_frames, total_frames / FPS, n_frames, o_frames, o_frames / FPS, 100.0 * o_frames / total_frames))
    for s in segs:
        src = s["source"]
        print("%s %s ep%02d f%4d-%4d fr=%3d out=%4d %s" % (s["id"], s["type"], src["ep"], src["start_frame"], src["end_frame_excl"], s["frames"], s["out_start_frame"], s["text"][:30]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
