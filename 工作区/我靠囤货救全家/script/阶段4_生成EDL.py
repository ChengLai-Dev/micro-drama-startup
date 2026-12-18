# -*- coding: utf-8 -*-
# 阶段4 生成 EDL（V1 审核片；2026-12-18 重算：TTS df=0.87，N 段长=ceil((trim_s+0.12)*24)，允许在原选范围外顺势延展）：46 N + 9 O = 55 段；先词后画；O 段三证定帧
# 口径：24fps 原片（第N集.mp4）；O 段入点≤字幕亮帧且含≥0.3s预卷；出口取声落/字幕落幕较晚者后尽量≥15帧，
#       撞下一声/镜头边界/闪白时回调余量并逐段注明（受限原因写入 exit_audit）。
import argparse, json, math, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = os.path.join(ROOT, "中间产物")
_TOOLS = os.path.join(ROOT, "..", "..", "tools")
if os.path.isdir(_TOOLS) and os.path.abspath(_TOOLS) not in sys.path:
    sys.path.insert(0, os.path.abspath(_TOOLS))
from 剧配置 import load_profile  # noqa: E402
_PROFILE = load_profile(ROOT)
FPS = float(_PROFILE["fps"])
# 2026-12-18 阶段4 preflight：写 EDL 前强制过「连切/短残留/N跨镜/O首尾残片」通用检查
from 工具_连切与短镜检查 import analyze_edl as cut_short_analyze, render_markdown as cut_short_md  # noqa: E402

# N 段源镜：(ep, start_frame, end_frame_excl, 选择理由)
N_MAP = {
    "N001": (13, 930, 978, "ep13 shot20 贝贝叼棒棒糖眨眼特写（73帧取48，2026-12-18 发布版去字幕修正：原 ep01 f543–591 婴儿米色床品 STTN 残留灰白字块可见，换本镜——黑发/深背景/粉裙 STTN 样张干净；配「楚家这个小丫头 有个怪毛病」）"),
    "N002": (1, 281, 300, "ep01 shot6 干净无字幕（f275-303 28帧）中段取19：饿死鬼捧碗狼吞虎咽，配「她怕饿」"),
    "N003": (1, 707, 760, "ep01 shot18-19 小贝贝拉衣柜→满柜零食：配「怕到把半个地球的粮都搬回了家」"),
    "N004": (1, 766, 821, "ep01 shot20-21 华尔街大哥交易画面（连续两镜）：配「大哥给她的副卡全拿去囤粮」"),
    "N005": (1, 835, 910, "ep01 shot22-24 海岛鸟瞰→菜地→收白菜（连续三镜）：配「南半球50个海岛全种上大白菜」"),
    "N006": (1, 1050, 1104, "ep01 shot27 收割机在黑土地收割（74帧取54）：配「东北黑土地连夜收大米」"),
    "N007": (1, 1150, 1213, "ep01 shot29-30 超大型冷库外景→冷库内挂肉：配「建了80个大冷库塞满黑猪肉」"),
    "N008": (14, 589, 644, "ep14 shot13 李耀祖隔栏嘲笑（原字幕「连一粒米都没有」「还敢在这说大话」；2026-12-18 V6 连切修复：旧 ep14 shot6+shot7 首8帧造成 N008 尾8帧残片；换单镜 shot13 [589,655) 长66帧，取前55帧 f589–644，与其它段零重叠；STTN 稳健掩码样张 f592/605/620/635/650 去字干净无残影；配「旁人都笑她大小姐活成了饭桶」）"),
    "N009": (4, 396, 444, "ep04 shot12 电视插播紧急通知/病毒全面爆发（66帧取前48）：配「可谁也没想到末世真的来了」"),
    "N010": (2, 1405, 1443, "ep02 shot39-40 窗外丧尸扑人→众人惊呼（连续两镜）：配「外面到处是咬人的丧尸」"),
    "N011": (5, 0, 46, "ep05 shot0 楚京川报市面粮食被神秘买家清空（56帧取前46）：配「市面上连一袋米都换不到了」"),
    "N012": (6, 533, 583, "ep06 shot12 贝贝餐桌前淡定吃牛排/无辜脸（single-shot 51帧取前50帧 f533–582；sub_frac=0 无原字幕、STTN mask=0 样张干净；2026-12-18 V6 连切修复：旧 ep04 shot32+shot33 首5帧造成 N012 尾5帧残片；与其它段零重叠；配「别人都慌着逃命她反倒乐了」）"),
    "N013": (4, 1183, 1230, "ep04 shot31 贝贝低头（原字幕「还是先藏起来」）：配「悄悄把囤的粮全藏了起来」"),
    "N014": (5, 97, 150, "ep05 shot2 楚京川黑西装客厅说话（53帧，深背景；2026-12-18 发布版去字幕修正：原 ep05 f174–227 楚曼妮条纹白衬衫 STTN 涂抹残留可见，换本镜——同场餐厅/深色服装 STTN 干净；配「楚家仓库的粮 眼看就要见底」）"),
    "N015": (5, 572, 628, "ep05 shot13 楚母在客厅（O1 后顺接全家匀口粮）：配「全家宁可自己饿着也要省口粮给她」"),
    "N016": (5, 844, 870, "ep05 shot18 干净无字幕（26帧）：贝贝拿叉子现身，配「可他们不知道」"),
    "N017": (16, 0, 49, "ep16 shot0 干净无字幕（65帧取49）：蓝色货架满仓通道，配「这丫头的粮够全家吃几辈子」"),
    "N018": (9, 0, 60, "ep09 shot0-1 李耀祖带打手跳下军车（连续两镜）：配「末世才几天死对头就带人上门了」"),
    "N019": (9, 61, 105, "ep09 shot1-2 贝贝隔窗画外（原字幕「当年疯狂纠缠我二姐」）：配「当年他追小丫头的二姐不成」"),
    "N020": (9, 105, 155, "ep09 shot2 贝贝（原字幕「背地里耍阴招下药」）：配「下药使坏被楚爸打断双腿」"),
    "N021": (9, 193, 235, "ep09 shot4 贝贝（原字幕「自此两家结下死仇」）：配「两家从此结下死仇」"),
    "N022": (9, 552, 602, "ep09 shot12 李耀祖隔栏得意仰头：配「他早把市面上的粮全扫空了」"),
    "N023": (9, 330, 382, "ep09 shot7 李耀祖仰头得意（原字幕「风水轮流转」）：配「今天上门就是来看楚家笑话的」"),
    "N024": (10, 345, 385, "ep10 shot7-8 打手抬纸箱→长毛发霉的饼特写：配「他抬来几箱长毛发霉的饼」"),
    "N025": (11, 1226, 1265, "ep11 shot25 楚曼妮含泪特写：配「放话要二姐陪他几天」"),
    "N026": (11, 838, 863, "ep11 shot18 李耀祖隔栏放话（77帧取前25）：配「对头撂下狠话」"),
    "N027": (11, 869, 914, "ep11 shot18 续（同镜后45帧）：配「一小时后丧尸大军就到」"),
    "N028": (10, 1238, 1292, "ep10 shot27 李耀祖放狠话（原字幕「你们一个都活不了」）：配「到时候门破一家老小谁都活不了」"),
    "N029": (12, 278, 339, "ep12 shot6 楚曼妮含泪（原字幕「所有人因为我而死」）：配「二姐哭着要跟他走换全家一条活路」"),
    "N030": (12, 419, 479, "ep12 shot8 楚父深色西装近景（2026-12-18 发布版去字幕：原 f479–539 白衬衫背景 STTN 残留可见，换本镜 f419–479 STTN 样张干净；配「可对头又加码要楚爸当众跪下认错」）"),
    "N031": (13, 45, 103, "ep13 shot1-2 楚景川护父怒吼（原字幕「不能向这畜生低头」）：配「为了女儿楚爸膝盖一弯就要跪下去」"),
    "N032": (13, 829, 889, "ep13 shot19 贝贝玻璃门后叼棒棒糖亮相（76帧取前60）：配「就在这时小丫头叼着棒棒糖出来了」"),
    "N033": (13, 1070, 1116, "ep13 shot24-25 贝贝拿棒棒糖走到铁门口：配「她站到门口指着对头就骂」"),
    "N034": (14, 186, 219, "ep14 shot5 李耀祖隔栏轻蔑（40帧取33）：配「对头压根没把她放眼里」"),
    "N035": (14, 282, 319, "ep14 shot7 李耀祖隔栏说话（N008 改用 ep14 f226–281 后顺延至 f282 起，54帧内取37）：配「还笑她是只会吃的废物」"),
    "N036": (14, 426, 479, "ep14 shot11 贝贝（原字幕「可是我们家的粮食吃都吃不完」）：配「小丫头回他我家粮吃都吃不完」"),
    "N037": (14, 515, 555, "ep14 shot12 李耀祖仰头大笑（原字幕「哈哈哈我看你是饿疯了」）：配「对头当场笑她饿疯了」"),
    "N038": (15, 44, 79, "ep15 shot1 李耀祖指着贝贝大笑（38帧取35）：配「对头愣了半天还嘴硬」"),
    "N039": (15, 116, 159, "ep15 shot3 李耀祖（原字幕「早就被我派人盯死了」）：配「说楚家仓库他早盯死了」"),
    "N040": (15, 166, 195, "ep15 shot4 李耀祖仰脸（56帧取29，原字幕「里面除了几箱过期罐头」）：配「里头连老鼠都没有」"),
    "N041": (15, 357, 411, "ep15 shot8 干净无字幕（60帧取54）：贝贝低头摸遥控器：配「她笑着摸出个遥控器轻轻一按」"),
    "N042": (16, 65, 101, "ep16 shot1 干净无字幕（70帧取36）：冷库挂满肉：配「这丫头哪来这么多粮」"),
    "N043": (1, 0, 48, "ep01 shot0-1 地府忘川画面（原字幕「我是地府里最让阎王爷」）：配「原来她上辈子是个饿死鬼」"),
    "N044": (1, 417, 458, "ep01 shot10-11 阎王爷→轮回漩涡（连续两镜）：配「被阎王爷一脚踹来投胎」"),
    "N045": (1, 374, 417, "ep01 shot9 阎王爷「既然如此怕饿/本王直接给/你安排个千亿豪门」（单镜 [374,417) 长43帧取前39帧 f374–412；2026-12-18 V6 连切修复：旧 ep01 shot8+shot9 首10帧造成 N045 尾10帧残片；STTN 稳健掩码样张 f376/385/393/402/411 去字干净无残影；与 N044 ep01 f417 起零重叠；配「饿怕了才拼命囤粮」）"),
    "N046": (15, 755, 808, "ep15 shot16 楚景川（大哥）抬头仰望地下仓库（原字幕「这…庄园下面什么时候有这种东西」，紧接O8尾f755续播；2026-12-18 漏洞审 MF-01 修正归属：原误记李耀祖）：配「大哥抬头一看眼睛都看直了」"),
}

# O 段三证定帧：(ep, S, E, sub_first, sub_last, speech_onset_s, note)
O_LIST = [
    ("O001", 5, 227, 548, 234, 536, 9.86,
     "ep05 楚父「一天 这件事先瞒下来 不能让贝贝知道 / 贝贝从小最怕饿 要是让她知道 会承受不住的」+ 楚曼妮「我平时吃的少 把我那份匀出来 让给贝贝」+ 楚京川「不行 要省也该从我这个当大哥的开始」；入点 f227=镜头边界（≤字幕亮帧f234，预卷7帧/距起音9.86约0.4s）；出口取f548（尾帧f547，字幕f536落、声落f535≈22.3s），下句楚母「别争了」f548字幕亮/f549起音，气口仅12帧<15，扩下一回合须含整场争口粮对话，故回调小余量至f548（受限原因：整场对话连续、下句无缝衔接）"),
    ("O002", 10, 527, 698, 536, 688, 22.38,
     "ep10 李耀祖「楚董事长 想要粮很简单 让你的宝贝女儿楚曼妮陪老子玩几天」；入点f527（≤字幕亮帧f536，预卷9帧/距起音10帧）；出口f698=镜头边界（字幕f688落、声落≈28.68，净余9帧只因下句「只要把小爷伺候尽兴了」f698换镜/f702字幕亮，气口9帧<15，回调小余量至镜头边界）"),
    ("O003", 12, 593, 849, 597, 810, 25.04,
     "ep12 李耀祖「好啊 楚董事长想当英雄 可以 现在立刻给老子跪下 当着所有人的面 跟我说爸爸我错了 我就考虑考虑放了你们」+ 楚景川「你！」；入点f593=镜头边界（≤字幕亮帧f597，距起音25.04约8帧0.33s）；出口f849=镜头边界（字幕「你」f810落、声落≈33.7，净余38帧≥15；含f813-849楚父拦人无台词动作，不跨闪白）"),
    ("O004", 12, 849, 965, 862, 964, 35.98,
     "ep12 楚父「好，我跪！」+ 楚景川「爸！你不能跪！」；入点f849=镜头边界（≤字幕亮帧f862，预卷13帧/距起音15帧）；出口f965=镜头边界，紧贴字幕落幕f964（净余0帧，受限：下镜f965起闪白 L217，不得跨入闪白）"),
    ("O005", 13, 1276, 1371, 1287, 1360, 53.68,
     "ep13 楚贝贝「李耀祖，我看你是垃圾吃多了，连脑子都被腌坏了！」；入点f1276=镜头边界（≤字幕亮帧f1287，预卷11帧/距起音12帧）；出口f1371（字幕f1360落、声落≈56.7，净余10帧，受限：f1371起 luma 升至136→199 闪白，回调至闪白前）"),
    ("O006", 14, 903, 1225, 909, 1194, 37.98,
     "ep14 李耀祖「别以为我不知道，你楚家的存量最多只能撑4天」+ 楚贝贝「爸，我那一万吨五常大米，50个海岛的大白菜，还有80个冷库的黑猪肉，还不够咱家吃一辈子」+ 李耀祖瞪眼愣住（f1196-1224 无台词反应）；入点f903（≤字幕亮帧f909，预卷6帧/距起音约8.5帧0.35s）；出口f1225（字幕f1194落，净余30帧≥15；f1227起闪白，避开）"),
    ("O007", 15, 240, 300, 245, 277, 10.28,
     "ep15 楚贝贝「谁说我家只有一个仓库啊？」；2026-12-18 V6 连切修复：入点 239→240=下一源镜 shot6 首帧（删掉旧版 shot5 尾 1 帧残片；≤字幕亮帧 f245，预卷 5 帧/距起音 10.28s≈f247 7 帧 0.29s，阈值≥7 帧）；出口 f300（尾帧 f299，字幕 f277 落、声落≈11.6，净余 22 帧≥15；下句李耀祖「行啊」f300 字幕亮，不连续切）"),
    ("O008", 15, 462, 749, 476, 494, 20.24,
     "ep15 楚贝贝「好啊」→ 按遥控器红钮（f497-519）→ 草坪下合金仓门升起（f519-618）→ 蓝光货架满仓（f618-697）→ 楚景川（大哥）回头仰望（f697-748，无台词动作段）；2026-12-18 V6 连切修复：入点 468→462（f462-467 为贝贝微笑近景，无字幕/无台词；距字幕亮帧 f476 预卷 14 帧、距起音 20.24s≈f486 24 帧）、出口 755→749（删掉旧版 shot16 首 6 帧残片 f749-754；入出同移保持段长 287 帧，f462-748 内字幕仅「好啊」476-494，下句楚景川 f778 字幕亮在 N046 后）"),
    ("O009", 15, 1002, 1044, 1010, 1039, 42.13,
     "ep15 李耀祖「这这不可能！」（停点收尾）；入点f1002=镜头边界（≤字幕亮帧f1010，预卷8帧）；出口f1044（字幕f1039落、声落≈43.34，净余4帧，受限：f1044起 luma 100→113→145 闪白，回调至闪白前）"),
]


def preflight_edl(edl, preflight_out=None, strict_n_single_shot=False):
    """用通用检查器（EDL+镜头表，纯逻辑）检查连切/短残片/跨镜 N/O 首尾残片。"""
    shot_table = json.load(open(os.path.join(ROOT, "索引", "镜头表.json"), encoding="utf-8"))
    rep = cut_short_analyze(edl, shot_table, fps=FPS, min_frag=8, min_gap=12, min_run_warn=24,
                            strict_n_single_shot=strict_n_single_shot)
    rep["tool"] = "阶段4_生成EDL preflight → 工具_连切与短镜检查"
    rep["inputs"] = {"shot_table": os.path.join(ROOT, "索引", "镜头表.json")}
    if preflight_out:
        preflight_out = os.path.abspath(preflight_out)
        os.makedirs(os.path.dirname(preflight_out), exist_ok=True)
        with open(preflight_out, "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False, indent=2)
        md = os.path.splitext(preflight_out)[0] + ".md"
        with open(md, "w", encoding="utf-8") as f:
            f.write(cut_short_md(rep))
        rep["out_path"] = preflight_out
        rep["md_path"] = md
    return rep


def print_preflight(rep):
    s = rep["summary"]
    print("PREFLIGHT 连切/短镜：%s fails=%d allowed=%d warns=%d runs=%d (%s)" % (
        "PASS" if s["passed"] else "FAIL", s["fail_count"], s["allowed_count"],
        s["warn_count"], s["run_count"], rep.get("out_path", "not_written")))
    for i, fi in enumerate(rep.get("fail_items", []), 1):
        print("  FAIL F%02d [%s] out %s-%s len=%s seg=%s ep%s shot%s/%s %s" % (
            i, ",".join(fi["codes"]), fi["out_start_frame"], fi["out_end_excl"], fi["len_frames"],
            ",".join(fi["segment_ids"]), fi["ep"], fi["source_shot_index"], fi["source_shot_len"],
            fi["fragment_type"]))
        print("    %s" % fi["message"])
        for sg in fi.get("suggestions", []):
            print("    建议: %s" % sg)


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="阶段4 生成 EDL（写盘前强制过连切/短镜 preflight）")
    ap.add_argument("--dry-run", action="store_true", help="只生成并跑 preflight，不写 EDL_决策.json")
    ap.add_argument("--check-edl", default=None, help="不生成，只对指定 EDL JSON 跑 preflight（用于临时副本验证）")
    ap.add_argument("--preflight-out", default=None, help="preflight 报告 JSON 路径（同时写同名 .md）")
    ap.add_argument("--force-shortcut", action="store_true", help="preflight FAIL 仍写 EDL（报告记录 forced，非默认）")
    ap.add_argument("--strict-n-single-shot", action="store_true", help="任意 N 段跨源镜均判 FAIL（更严）")
    return ap.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    if args.check_edl:
        edl_in = json.load(open(args.check_edl, encoding="utf-8"))
        rep = preflight_edl(edl_in, args.preflight_out, args.strict_n_single_shot)
        print_preflight(rep)
        return 0 if rep["summary"]["passed"] else 1
    states = json.load(open(os.path.join(ROOT, "索引", "镜头字幕状态.json"), encoding="utf-8"))
    tts_list = json.load(open(os.path.join(ROOT, "解说配音", "tts_裁剪_V1.json"), encoding="utf-8"))["sentences"]
    tts = {s["id"]: s for s in tts_list}
    ep_tot = {}
    for ep in _PROFILE["episodes"]:
        ep_tot[ep] = json.load(open(os.path.join(ROOT, "索引", "镜头表", "ep%02d.json" % ep), encoding="utf-8"))["total_frames"]
    # 组装顺序：按定稿第 3 节顺序（N/O 交替，O 位置来自定稿粗标）
    order = ["N001", "N002", "N003", "N004", "N005", "N006", "N007", "N008", "N009", "N010", "N011", "N012", "N013",
             "N014", "N015", "O001", "N016", "N017", "N018", "N019", "N020", "N021", "N022", "N023", "N024", "N025",
             "O002", "N026", "N027", "N028", "N029", "N030", "O003", "N031", "O004", "N032", "N033", "O005",
             "N034", "N035", "N036", "N037", "O006", "N038", "N039", "N040", "O007", "N041", "O008",
             "N042", "N043", "N044", "N045", "N046", "O009"]
    o_by_id = {x[0]: x for x in O_LIST}
    segs = []
    out_frame = 0
    for item in order:
        if item.startswith("N"):
            nid = item
            t = tts[nid]
            need = int(math.ceil((t["trim_s"] + 0.12) * FPS))
            ep, st, old_end, why = N_MAP[nid]
            en = st + need
            # 2026-12-18 语速口径修正：df 0.82→0.87 后 trim 变长，起点按 N_MAP、终点=起点+need；
            # 允许顺势延展（不越集、不碰 bright_any、不与同集其他段重叠由下方检查保证）
            if not (0 <= st < en <= ep_tot[ep]):
                raise RuntimeError("%s OOB" % nid)
            shots = states["ep%02d" % ep]["shots"]
            ov = [s for s in shots if s["end_frame_excl"] > st and s["start_frame"] < en]
            if any(s["bright_any"] for s in ov):
                raise RuntimeError("%s hits bright shot %s" % (nid, [s["index"] for s in ov if s["bright_any"]]))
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
                "selected_reason": "%s；段长=ceil((trim_s+0.12)*24)=ceil((%.2f+0.12)*24)=%d帧；跨%d镜%s；平均原字幕占比%.2f；luma_max %.1f；无bright_any" % (
                    why, t["trim_s"], need, len(shot_frames), str(shot_frames), avg, lm),
                "reason": "先词后画：%s" % t["text"],
                "entry_frame": st, "entry_time_s": round(st / FPS, 2),
                "exit_frame_excl": en, "exit_time_s": round(en / FPS, 2),
            }
            segs.append(seg)
            out_frame += need
        else:
            oid = item
            _, ep, S, E, sub_first, sub_last, onset_s, note = o_by_id[oid]
            if not (0 <= S < E <= ep_tot[ep]):
                raise RuntimeError("%s OOB" % oid)
            shots = states["ep%02d" % ep]["shots"]
            ov = [s for s in shots if s["end_frame_excl"] > S and s["start_frame"] < E]
            shot_frames = [[s["index"], max(S, s["start_frame"]), min(E, s["end_frame_excl"])] for s in ov]
            pre_roll = sub_first - S
            onset_frame = int(round(onset_s * FPS))
            entry_audit = {
                "entry_frame": S, "subtitle_frame": sub_first, "entry_le_subtitle": S <= sub_first,
                "pre_roll_frames": pre_roll, "pre_roll_s": round(pre_roll / FPS, 3),
                "speech_onset_s": onset_s, "pre_roll_to_speech_frames": onset_frame - S,
                "prev_subtitle_last_frame": sub_last,
            }
            sub_last_next = (sub_last + 1) if oid in ("O001", "O002", "O004", "O005", "O009") else None
            margin = (sub_last_next - sub_last) if sub_last_next is not None else None
            exit_audit = {
                "exit_frame_excl": E, "last_frame": E - 1,
                "subtitle_last_frame": sub_last,
                "clean_margin_frames_after_subtitle": (E - 1) - sub_last,
                "margin_ge_15": ((E - 1) - sub_last) >= 15,
                "note": note,
            }
            seg = {
                "id": oid, "type": "O", "text": note, "frames": E - S, "out_start_frame": out_frame,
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

    # 同集源帧零重叠检查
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
    if [s["id"] for s in n_segs] != ["N%03d" % i for i in range(1, 47)]:
        raise RuntimeError("N ids not sequential")
    if [s["id"] for s in o_segs] != ["O%03d" % i for i in range(1, 10)]:
        raise RuntimeError("O ids not sequential")
    edl = {
        "version": "V1",
        "drama": "我靠囤货救全家",
        "fps": FPS,
        "total_frames": total_frames,
        "total_s": round(total_frames / FPS, 2),
        "segment_count": len(segs),
        "generated_by": "script/阶段4_生成EDL.py",
        "spec": "审核片/看片版 V4（2026-12-18 阶段7 漏洞审 MF-01 回改：N046 改「大哥抬头一看 / 眼睛都看直了」配 ep15 楚景川画面，EDL 归属 O008 尾段 f697–754/N046 改为楚景川（大哥））；`/`=句内停顿、空格=排版口径；IndexTTS df=0.87；46 N + 9 O = 55 段（ep12 下跪要求+「你！」与「好我跪+爸你不能跪」拆为 O003/O004 两簇；ep05 O001 扩含曼妮+京川匀口粮两句成完整回合；ep10 O002 只取李耀祖逼二姐句（未取 ep09 楚父回击，避免跨集倒跳）；其余按定稿顺序）；先词后画；N 段长=ceil((trim_s+0.12)*24)；O 段三证定帧；全片同集源帧零重叠；审核片/看片版保留原片烧录字幕（N 段双字幕注明）；停点 O009 ep15 42–43s「这这不可能！」",
        "segments": segs,
        "deletion_registry": [
            {"candidate": "V3 N046 原句「对头站在门外 / 眼睛都看直了」+ EDL 误记「O008 尾段 f697–754/N046 ep15 f749–808 为李耀祖」", "type": "阶段7漏洞审 MF-01 回改", "reason": "原画面实为楚景川（大哥）回头仰望并说「这…庄园下面什么时候有这种东西？」（ep15 f778–829 字幕），角色错位；按漏洞审建议①改文案配画面并把 EDL 归属改回楚景川；O009 李耀祖「这这不可能！」结尾悬念不变；其余 45 句未动"},
            {"candidate": "ep09 29–32s 楚父「就算我楚家断粮 全都饿死 也绝不向你这种畜生低头」（定稿 O 粗标第二句）", "type": "原声点", "reason": "位于 ep10 22–28 李耀祖逼婚句之前（时间线在前），放 O002 后会跨集倒跳；单放需另起一簇且压节奏；解说已交代楚爸宁死不从（N26「对头撂下狠话」语境），弃选登记"},
            {"candidate": "ep12 33–36s 楚景川「你！」后楚父拦人段", "type": "原声段尾", "reason": "已并入 O003 尾部（f798-849，含「你！」+拦人无台词动作，出口余量38帧）"},
            {"candidate": "ep16–ep19 合金墙/高压电网/80多个仓库等后续剧情", "type": "原片大回合", "reason": "留作停点后钩子（选线决策主动不讲）；仅借用 ep16 f0–49、f65–101 两处无台词仓库空镜作 N017/N042 囤货画面"},
            {"candidate": "ep02–03 生日宴贵妇、保安变异；ep06–08 大哥试探、装甲车撞门", "type": "原片大回合", "reason": "选线决策主动不讲，避免信息绕晕；ep02 仅借 f1405–1443 窗外丧尸扑人 1.5s 作 N010 画面"},
            {"candidate": "定稿 O 粗标 ep15 20–32 中「好啊」之前的 19–20s 李耀祖「那你倒是把粮食拿出来」等句", "type": "原声点", "reason": "O008 从「好啊」f468 起，只取亮仓动作段；前句留给 N040/N041 解说"},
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
    pf_out = args.preflight_out or os.path.join(TMP, "EDL_preflight_连切短镜.json")
    pf = preflight_edl(edl, pf_out, args.strict_n_single_shot)
    print_preflight(pf)
    if not pf["summary"]["passed"] and not args.force_shortcut:
        print("PREFLIGHT FAIL：拒绝写 EDL（%s）；按上方建议修正选镜/边界后重跑，或用 --force-shortcut 强制并留档" % pf_out)
        return 1
    if args.dry_run:
        print("DRY-RUN：未写 EDL_决策.json（preflight 报告 %s）" % pf_out)
        return 0 if pf["summary"]["passed"] else 1
    if args.force_shortcut and pf["summary"]["fail_count"] > 0:
        pf["forced_shortcut"] = True
        pf["force_note"] = "--force-shortcut 强制写出 EDL（preflight FAIL 未消除）"
        with open(pf_out, "w", encoding="utf-8") as f:
            json.dump(pf, f, ensure_ascii=False, indent=2)
        with open(os.path.splitext(pf_out)[0] + ".md", "w", encoding="utf-8") as f:
            f.write(cut_short_md(pf))
        print("WARN: --force-shortcut 已强制写出 EDL（preflight FAIL 记录在 %s）" % pf_out)
    with open(os.path.join(TMP, "EDL_决策.json"), "w", encoding="utf-8") as f:
        json.dump(edl, f, ensure_ascii=False, indent=2)
    print("EDL V1 ->", os.path.join(TMP, "EDL_决策.json"))
    print("segs=%d N=%d O=%d total_frames=%d total_s=%.2f N_fr=%d O_fr=%d O_s=%.2f O_share=%.1f%% overlaps=0" % (
        len(segs), len(n_segs), len(o_segs), total_frames, total_frames / FPS, n_frames, o_frames, o_frames / FPS, 100.0 * o_frames / total_frames))
    for s in segs:
        src = s["source"]
        print("%s %s ep%02d f%4d-%4d fr=%3d out=%4d %s" % (s["id"], s["type"], src["ep"], src["start_frame"], src["end_frame_excl"], s["frames"], s["out_start_frame"], s["text"][:26]))


if __name__ == "__main__":
    sys.exit(main())
