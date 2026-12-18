# -*- coding: utf-8 -*-
"""派活前哨：拦主 Agent 派活文本里的「数字配额」和「越权创作指导」。

背景（2026-12-17《我靠囤货救全家》事故）：用户只说了「目标时长三分钟以内」，主 Agent 自己换算成
「800–900 字 / 35–55 句 / 每句 12–25 字 / 原声 25–40 秒 / 4 处」塞给创作端；创作端按配额填满，
把两三件事塞进一句 —— 指标全绿，但观众跟不上。

本脚本只管主 Agent 的派活文本，不评价创作内容本身（AGENTS 规则 28 / 38）。

用法：
    python tools\\工具_派活前哨.py 派活记录\\阶段3_创作.md
    python tools\\工具_派活前哨.py 派活记录\\阶段3_创作.md --json 审核\\派活前哨.json
    python tools\\工具_派活前哨.py --stdin
    python tools\\工具_派活前哨.py --selftest

退出码：0=可以派活  1=命中，必须删掉或改写后重跑  2=读不到文件 / 用法错误

豁免：
    - 标题里带「原话」的小节（`## 用户原话`、`## 现象原话`…）里的所有行：原话必须逐字转述，
      不许改写、也不许拦（主 Agent 自己的配额不许藏进「原话」小节——派活记录留痕，出问题可回溯）
    - 行内带 <!-- 派活前哨:allow --> 的行（例如引用参考片实测事实、交付格式里的行数上限）
"""
import json
import re
import sys

# 注意：NUM 必须自带非捕获组，否则拼接后顶层 alternation 会把整条规则拆成两支
# （阿拉伯数字那支会丢掉单位，「60–80 字」只匹配到「60」——2026-12-17 自检抓到的真 bug）
AR_NUM = r"[0-9０-９]+(?:\.[0-9]+)?"
CN_NUM = r"[零一二三四五六七八九十百千万两]+"
NUM = r"(?:%s|%s)" % (AR_NUM, CN_NUM)

# 否定语境：命中点前 6 字内有这些词，说明是在「禁止写配额」而不是在下配额
# （「不写字数上限」「不用一句带过」不该拦）。窗口取窄，免得漏掉「不要再写长句，每句 12–25 字」。
NEG_WORDS = ["不写", "不要", "别写", "禁止", "不许", "不会", "避免", "无需", "不用",
             "不得写", "别让", "不改", "免得", "省得", "不该", "不是", "不再"]
UNITS = r"(?:字|句|秒|分钟|处|拍|条|个回合|个事件|个爆点)"

# 预算语气词：出现在数字前 14 字内才判为配额，避免把「ep05 17.6–22.1 秒」这类素材引用误伤
BUDGET_WORDS = [
    "每", "约", "大概", "不超过", "不超", "别超", "控制", "目标", "上限", "以内",
    "左右", "合计", "总共", "总", "压到", "压进", "压缩到", "留出", "预算",
    "不得", "最多", "最少", "至少", "保底", "量级", "区间",
]

# 字 / 句 计数在派活里几乎总是配额（「开头 10–12 句样稿」「主线 60–80 字」也算），
# 所以这两个单位不需要预算语气词，见一个拦一个；真属于交付格式的，用 allow 标记豁免。
ALWAYS_UNITS = ("字", "句")

# 直接判死的配额关键词（出现即说明在谈配额）
HARD_KEYWORDS = [
    r"字数", r"句数", r"句长", r"句均", r"总字数", r"占比", r"百分比",
    r"语速", r"字\s*/\s*秒", r"节奏[^。\n]{0,6}(?:中位|p90|指标)",
    # 「每句」必须跟着数字才算配额（「每句话」「每句压到多少字」不算）
    r"每句\s*[0-9０-９]",
    # 原声配额：数字必须贴着秒/处（「原声点粗标（集+秒+台词原文）」是格式说明，不算）
    r"原声[^。\n]{0,8}?[0-9０-９]+(?:\s*[-~–—至到]\s*[0-9０-９]+)?\s*(?:秒|处)",
    r"[0-9０-９]+\s*处\s*原声",
    # 自加时限（规则 38：时限只留在主 Agent 自己的进度表里）
    r"(?:分钟|小时|秒)内(?:完成|交|出)", r"时间(?:很)?紧", r"限时", r"尽快",
]

# 越权创作指导：节奏 / 句式 / 取舍该由创作端读参考片后自定，主 Agent 不该替他定
STEER = [
    "参考片那样", "像参考片", "对标参考片", "节奏对标", "一口气连讲",
    "一句一事", "一句只讲", "每句只讲", "别写长句", "不要长句", "写成短句", "短句为主",
    "讲快一点", "讲慢一点", "删到", "砍到", "压缩到", "精简到",
]

ALLOW = "派活前哨:allow"

PATH_WIN = re.compile(r"[A-Za-z]:\\[^\s，,。；;）)\]]*")
PATH_ANY = re.compile(r"(?<![\w])(?:[\w\-.]+[\\/])+[\w\-.]+")
FILE_EXT = re.compile(r"[\w\-]+\.(?:md|py|json|mp4|wav|jpg|jpeg|png|ass|txt|srt)", re.I)
TECH = re.compile(r"\b(?:ep\d+|V\d+|f\d+|\d+fps|\d+\s*[x×]\s*\d+|\d+p)\b", re.I)
SKIP_LINE = re.compile(r"^\s*(?:\||#*\s*$|[-=]{3,}\s*$)")


def _mask(line):
    """抹掉路径、文件名、集号/版本号/分辨率等非配额数字，再扫配额。"""
    line = PATH_WIN.sub(" ", line)
    line = PATH_ANY.sub(" ", line)
    line = FILE_EXT.sub(" ", line)
    line = TECH.sub(" ", line)
    return line


def _budget_word_before(line, idx, window=14):
    seg = line[max(0, idx - window):idx]
    return any(w in seg for w in BUDGET_WORDS)


def scan_line(line, lineno):
    hits = []
    if SKIP_LINE.match(line):
        return hits
    masked = _mask(line)
    for kw in HARD_KEYWORDS:
        m = re.search(kw, masked)
        if m:
            hits.append({"line": lineno, "kind": "配额关键词", "text": m.group(0), "context": line.strip()})
    for m in re.finditer(NUM + r"\s*(?:[-~–—至到]\s*" + NUM + r"\s*)?" + UNITS, masked):
        text = m.group(0).rstrip()
        if (text and text[-1] in ALWAYS_UNITS) or _budget_word_before(masked, m.start()):
            hits.append({"line": lineno, "kind": "数字配额", "text": m.group(0), "context": line.strip()})
    for w in STEER:
        if w in masked:
            hits.append({"line": lineno, "kind": "越权指导", "text": w, "context": line.strip()})
    return hits


def scan_text(text):
    hits = []
    in_verbatim = False
    for i, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip()
        if re.match(r"^\s*#{1,6}\s*.*原话", line):
            in_verbatim = True
            continue
        if in_verbatim and re.match(r"^\s*#{1,6}\s+", line):
            in_verbatim = False
        if in_verbatim or ALLOW in line:
            continue
        hits.extend(scan_line(line, i))
    return hits


BAD_SAMPLE = """你是《我靠囤货救全家》短剧推广解说版的创作员（阶段 3）。

## 用户原话
「按照正常流程剪辑我靠囤货救全家，目标时长三分钟以内」

## 本棒任务
成片总时长目标 3 分钟以内（2.5–2.9 分钟量级）：参考片实测语速约 6.5–7.0 字/秒；请按此估算——
解说总字数控制在约 800–900 字（约 35–55 句、每句 12–25 字左右）、原声段合计约 25–40 秒（4 处原声簇）。
别超 3 分钟，也别为短而写得干瘪。节奏对标参考片，一口气连讲。5 分钟内完成。
"""

GOOD_SAMPLE = """你是《我靠囤货救全家》短剧推广解说版的创作员（阶段 3）。

## 用户原话
「按照正常流程剪辑我靠囤货救全家，目标时长三分钟以内」

## 素材（只读）
- 工作区\\我靠囤货救全家\\观看笔记\\全局理解.md
- 参考片字幕原文（自己读、自己感受）：营销号解说词风格参考\\快节奏短剧风格\\参考片字幕\\

## 主观目标
见 tools\\主观目标.md

## 硬约束
- 动笔前先落盘 解说词\\选线决策.md（格式见 tools\\模板_选线决策.md）
- 不得臆造事实；台词原文以观片笔记里记的烧录字幕为准

## 交付
- 工作区\\我靠囤货救全家\\解说词\\解说词定稿_V5.md（表格 | 编号 | 文本 |，解说句不带标点）
"""


STEER_SAMPLE = """你是《我靠囤货救全家》短剧推广解说版的创作员（阶段 3）。

## 用户原话
「按照正常流程剪辑我靠囤货救全家，目标时长三分钟以内」

## 现象原话（评审 / 预检反馈，逐字）
「第 20–24 句听众复述不出谁在逼谁」

## 交付
方向稿：主线 60–80 字｜开头 10–12 句样稿
"""


def selftest():
    bad = scan_text(BAD_SAMPLE)
    good = scan_text(GOOD_SAMPLE)
    steer = scan_text(STEER_SAMPLE)
    ok = bool(bad) and not good
    print("[自检] 事故原文应命中 >=1 处（实际 %d）" % len(bad))
    for h in bad:
        print("        L%-3d %-6s %s" % (h["line"], h["kind"], h["text"]))
    print("[自检] 白名单派活应为零命中（实际 %d）" % len(good))
    for h in good:
        print("        L%-3d %-6s %s" % (h["line"], h["kind"], h["text"]))
    # 「原话」小节里的句号引用要豁免；交付里的字/句配额要拦住
    steer_hits = [h for h in steer if h["line"] == 10]
    quote_hits = [h for h in steer if h["line"] == 7]
    print("[自检] 交付里的「60–80 字 / 10–12 句」应被拦（实际 %d 处）" % len(steer_hits))
    print("[自检] 现象原话里的「第 20–24 句」应豁免（实际 %d 处）" % len(quote_hits))
    ok &= bool(steer_hits) and not quote_hits
    print("[自检] %s" % ("通过" if ok else "未通过"))
    return 0 if ok else 1


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 2
    if "--selftest" in args:
        return selftest()
    out_json = args[args.index("--json") + 1] if "--json" in args else None
    if "--stdin" in args:
        text = sys.stdin.read()
        path = "<stdin>"
    else:
        cands = [a for a in args if not a.startswith("--") and a != out_json]
        if not cands:
            print(__doc__)
            return 2
        path = cands[0]
        try:
            with open(path, encoding="utf-8-sig") as f:
                text = f.read()
        except OSError as e:
            print("[前哨] 读不到文件：%s（%s）" % (path, e))
            return 2

    hits = scan_text(text)
    res = {"file": path, "count": len(hits), "pass": not hits, "hits": hits}
    if out_json:
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
    if hits:
        print("[前哨] FAIL：%s 命中 %d 处，派活前必须删掉或改回用户原话。" % (path, len(hits)))
        for h in hits:
            print("  L%-4d %-6s %s" % (h["line"], h["kind"], h["text"]))
            print("        %s" % h["context"])
        return 1
    print("[前哨] PASS：%s 没有配额与越权指导，可以派活。" % path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
