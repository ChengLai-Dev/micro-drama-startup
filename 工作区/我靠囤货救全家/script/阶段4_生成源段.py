# -*- coding: utf-8 -*-
# 阶段4 组装 EDL 源段：N 段来自 N段选段.json（含手动修正 override），O 段为定帧结果
# 输出 中间产物\EDL_源段.json → 再跑 阶段4_生成EDL.py 得 中间产物\EDL_决策.json
# 用法: python script\阶段4_生成源段.py --ver V3
import json
import math
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def parse_order(ver):
    """从解说词定稿 md 的 ## 3. 表格读 N/O 顺序：[O] 行按出现顺序映射 O001..O007"""
    md = os.path.join(ROOT, "解说词", "解说词定稿_%s.md" % ver)
    order = []
    oi = 0
    insec = False
    for line in open(md, encoding="utf-8"):
        s = line.strip()
        if s.startswith("## 3."):
            insec = True
            continue
        if insec and s.startswith("## "):
            break
        if not insec or not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) < 2:
            continue
        if re.fullmatch(r"\d{1,3}", cells[0]):
            order.append("N%03d" % int(cells[0]))
        elif cells[0] in ("—", "-") and "[O]" in cells[1]:
            oi += 1
            order.append("O%03d" % oi)
    return order

# 手动修正的 N 段（避开白闪/语义更贴）；V4 句号：N012=她端着叉子…、N022=说完他闭上眼…
N_OVERRIDE_V4 = {
    "N012": {"ep": 5, "start_frame": 770, "end_frame_excl": 841, "shot_count": 2, "shot_idx": [16, 17], "sub_frac": 0.55, "note": "手动改选：避开 f841 白闪，取贝贝端叉入画段"},
    "N022": {"ep": 12, "start_frame": 479, "end_frame_excl": 560, "shot_count": 1, "shot_idx": [9], "sub_frac": 1.0, "note": "手动改选：避开 O003 源帧重叠，取 ep12 楚父同镜 f479 起（按 TTS 实测帧数截取，≤shot09 末 f593）"},
}
N_OVERRIDE = {}

# O 段定帧结果（帧号 24fps；end_excl 独占）
O_SEGS = [
    {"id": "O001", "ep": 5, "start": 422, "end": 547,
     "text": "我平时吃的少，把我那份匀出来让给贝贝 / 不行，要省也该从我这个当大哥的开始",
     "reason": "让粮原声：入点 f422=镜头边界(shot09起=17.583s，字幕亮f424前2帧，起音17.80，预卷0.22s)；出点 f546(22.75s)，字幕落f531(22.13)+声落谷底22.4–22.85，下一声22.88起，余量受限至2帧(谷底末端)"},
    {"id": "O002", "ep": 12, "start": 595, "end": 798,
     "text": "好啊，楚董事长想当英雄，可以，现在立刻给老子跪下！当着所有人的面跟我说，爸爸我错了，我就考虑考虑放了你们！",
     "reason": "逼跪原声：入点 f595=24.79s(新镜shot10 f593起，字幕亮f597=24.875前2帧)；出点 f798=33.25s=镜头边界(shot11尾)且字幕落f797后1帧，下一声「你！」33.35起，余量回调至0帧避免撞声"},
    {"id": "O003", "ep": 12, "start": 855, "end": 926,
     "text": "好…我跪",
     "reason": "楚父「好…我跪」：入点 f855=35.625s(shot14内，字幕「好」亮f862=35.92前7帧预卷0.29s，起声36.05)；段内「好」36.05–36.35、「我跪」37.70–38.0(f899字幕亮，「我跪」字幕f899–911)；出点 f925=38.542s(声落38.0+谷底至38.6，景川反应镜头f911起同段保留)，下一声「爸你不能跪」39.25起，余量17帧≥15帧"},
    {"id": "O004", "ep": 13, "start": 842, "end": 997,
     "text": "逼我爸向你下跪，还要我二姐拿身子换你这几口猪食？李耀祖，就凭你也配！",
     "reason": "画外反杀原声：入点 f842=35.083s(字幕亮f849=35.375前7帧，起音约35.2)；出点 f997=41.542s(字幕落f982=40.92+15帧余量，41.5安静)，下一声「等等」42.7后"},
    {"id": "O005", "ep": 14, "start": 1010, "end": 1210,
     "text": "爸，我那1万吨五常大米，50个海岛的大白菜，还有80个冷库的黑猪肉，还不够咱家吃一辈子。",
     "reason": "报家底原声：入点 f1010=42.083s=镜头边界(shot23起，字幕亮f1012=42.17前2帧，起音42.45)；出点 f1210=50.42s(字幕落f1195=49.79+15帧余量)"},
    {"id": "O006", "ep": 19, "start": 467, "end": 564,
     "text": "（无台词动作原声：高压电劈中李少，弹飞摔地抽搐）",
     "reason": "电击动作原声（无台词）：入点 f467=19.458s=镜头边界(shot10起，电击声19.75起，预卷0.3s)；出点 f564=23.5s=shot11尾/字幕无，下一声贝贝23.95起，气口11帧"},
    {"id": "O007", "ep": 19, "start": 763, "end": 845,
     "text": "下一次通的，可是220伏的高压电",
     "reason": "停点原声：入点 f763=31.79s(字幕亮f770=32.083前7帧预卷0.3s，起音32.20，镜头shot17 f761起)；出点 f845=35.208s(字幕落f830=34.583+15帧余量，片尾音乐无气口，成片片尾淡出0.3s)"},
]
# V3 表格顺序：每项是 N 句号列表或 O 段 id
ORDER = (["N%03d" % i for i in range(1, 12)] + ["O001"] +
         ["N%03d" % i for i in range(12, 22)] + ["O002"] +
         ["N022", "N023", "O003", "N024", "O004"] +
         ["N%03d" % i for i in range(25, 30)] + ["O005"] +
         ["N%03d" % i for i in range(30, 44)] + ["O006"] +
         ["N044", "N045", "N046", "O007"])


def main():
    args = sys.argv[1:]
    ver = args[args.index("--ver") + 1] if "--ver" in args else "V3"
    n_data = json.load(open(os.path.join(ROOT, "中间产物", "N段选段.json"), encoding="utf-8"))
    n_map = {x["id"]: x for x in n_data["sentences"]}
    tts = json.load(open(os.path.join(ROOT, "解说配音", "tts_裁剪_%s.json" % ver), encoding="utf-8"))
    tts_map = {"N%03d" % s["num"]: s for s in tts["sentences"]}
    o_map = {o["id"]: o for o in O_SEGS}
    ovr = N_OVERRIDE_V4 if ver == "V4" else N_OVERRIDE
    order = parse_order(ver) if ver == "V4" else ORDER
    n_o = sum(1 for k in order if k.startswith("O"))
    if n_o != len(O_SEGS):
        raise SystemExit("md 中 [O] 行数 %d 与 O_SEGS %d 不一致" % (n_o, len(O_SEGS)))
    segs = []
    for key in order:
        if key.startswith("O"):
            o = o_map[key]
            segs.append({
                "id": o["id"], "type": "O", "text": o["text"],
                "source": {"ep": o["ep"], "start_frame": o["start"], "end_frame_excl": o["end"]},
                "reason": o["reason"],
            })
        else:
            n = n_map[key]
            ep, a, b = n["source"]["ep"], n["source"]["start_frame"], n["source"]["end_frame_excl"]
            sc, notes = n["shot_count"], ""
            shot_idx = n.get("shot_idx", [])
            ts = tts_map[key]
            need = int(math.ceil((ts["trim_s"] + 0.12) * 24 - 1e-9))
            if key in ovr:
                ov = ovr[key]
                if ov["end_frame_excl"] - ov["start_frame"] >= need:
                    ep, a, b = ov["ep"], ov["start_frame"], ov["end_frame_excl"]
                    sc = ov["shot_count"]
                    shot_idx = ov["shot_idx"]
                    notes = ov.get("note", "")
                else:
                    notes = "（override 段长不足 %d<%d，回退自动选段）" % (ov["end_frame_excl"] - ov["start_frame"], need)
            segs.append({
                "id": key, "type": "N", "tts_id": key, "text": ts["text"], "trim_s": ts["trim_s"],
                "source": {"ep": ep, "start_frame": a, "end_frame_excl": b},
                "shot_count": sc, "shot_idx": shot_idx,
                "reason": "依词选画面：" + ("无烧录字幕镜头" if n.get("sub_frac", 1) < 0.3 else "剧本语义窗口镜头") + ("；" + notes if notes else ""),
            })
    raw = {
        "ver": ver,
        "spec": "《我靠囤货救全家》解说版 %s：19集/24fps/1080x1920 原片；N=%d O=%d；先词后画、原声4簇7段定帧；解说云溪默认 %s（不靠调语速，V4 内容编排压进 3 分钟）。" % (
            ver, sum(1 for s in segs if s["type"] == "N"), sum(1 for s in segs if s["type"] == "O"), "25%"),
        "segments": segs,
        "deletion_registry": [
            {"candidate": "ep02 宴会打脸(掌掴红裙女/黑卡)、ep03 封庄园查伤、ep04 电视新闻前段", "type": "整集删", "reason": "三分钟内只留怕饿囤货→断粮让粮→仇人逼跪→亮底牌打脸的因果主线，宴会支线与查伤支线不承载主线因果"},
            {"candidate": "ep06–07 兄妹饭桌对话（「你那的粮还有多少」「就囤了亿点点」）", "type": "整段删", "reason": "信息并入解说第 6/12/15 句与后文报家底原声，避免重复"},
            {"candidate": "ep08–11 护卫表忠/丧尸大军一小时/李少泡面利诱等长段", "type": "压缩为解说", "reason": "只保留旧仇、堵门、逼陪、逼跪的因果链，原声只留情绪顶点"},
            {"candidate": "ep16 王猛表忠、ep17 撞墙后自愈细节、ep18 手下内讧长段", "type": "压缩为解说", "reason": "三分钟体量内保留撞墙/翻墙/电击的连续动作线即可"},
            {"candidate": "ep19 35.0 后白茫淡出镜头", "type": "删尾", "reason": "停点原声字幕落 34.58+15帧余量 f845 收尾，片尾 0.3s 淡出"},
        ],
    }
    out_path = os.path.join(ROOT, "中间产物", "EDL_源段.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(raw, f, ensure_ascii=False, indent=2)
    print("segs=%d -> %s" % (len(segs), out_path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
