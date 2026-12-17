# -*- coding: utf-8 -*-
# 分析_解说词对比_参考片.py — 对比 5 篇参考片解说词 与 本片 V4 解说词 的文本/句长/节奏/信息密度指标
# 输出: 分析\解说词对比_数据.json + 分析\解说词对比_参考片vs本片.md
import json
import os
import re
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE_ROOT = os.path.dirname(os.path.dirname(ROOT))
REF_DIR = os.path.join(WORKSPACE_ROOT, "营销号解说词风格参考", "快节奏短剧风格", "参考片字幕")
OUT_DIR = os.path.join(ROOT, "分析")
PUNCT = set("，。！？、；：,.!?;:\"“”‘’（）()《》〈〉【】[]…—-~～ 　\n\r\t")
NUM_RE = re.compile(r"\d+(?:\.\d+)?|[零一二两三四五六七八九十百千万亿]+")


def chars(t):
    return len([x for x in t if x not in PUNCT])


def time_s(rng):
    m = re.findall(r"(\d+):(\d+(?:\.\d+)?)", rng)
    if len(m) == 2:
        a = int(m[0][0]) * 60 + float(m[0][1])
        b = int(m[1][0]) * 60 + float(m[1][1])
        return b - a
    return None


def pctl(vals, q):
    if not vals:
        return None
    s = sorted(vals)
    return s[min(len(s) - 1, int(len(s) * q))]


def parse_ref(p):
    rows = []
    n_orig = 0
    for line in open(p, encoding="utf-8"):
        s = line.strip()
        if not s.startswith("|"):
            continue
        c = [x.strip() for x in s.strip("|").split("|")]
        if len(c) < 5:
            continue
        if c[2] == "解说":
            rows.append({"t": c[1], "dur": time_s(c[1]), "text": c[4]})
        elif c[2] == "原片台词":
            n_orig += 1
    return rows, n_orig


def stats(rows, sample=True):
    lens = [chars(r["text"]) for r in rows]
    durs = [r["dur"] for r in rows if r.get("dur") and r["dur"] > 0]
    # 单句信息点粗估：文本按空格/标点切分成"短语块"，统计每句块数
    blocks = [len([x for x in re.split(r"[ ，。！？、；：,]+", r["text"]) if x.strip()]) for r in rows]
    nums = [len(NUM_RE.findall(r["text"])) for r in rows]
    res = {
        "n": len(rows), "chars": sum(lens),
        "char_avg": round(statistics.mean(lens), 1), "char_median": statistics.median(lens),
        "char_p90": pctl(lens, 0.9), "char_max": max(lens),
        "dur_avg": round(statistics.mean(durs), 2) if durs else None,
        "dur_median": round(statistics.median(durs), 2) if durs else None,
        "dur_p90": round(pctl(durs, 0.9), 2) if durs else None,
        "dur_max": round(max(durs), 2) if durs else None,
        "blocks_avg": round(statistics.mean(blocks), 1), "blocks_median": statistics.median(blocks),
        "blocks_ge4": sum(1 for b in blocks if b >= 4),
        "num_avg": round(statistics.mean(nums), 2), "num_total": sum(nums),
        "longest": sorted([(chars(r["text"]), r["text"]) for r in rows], reverse=True)[:5],
    }
    return res


def main():
    refs = {}
    for f in sorted(os.listdir(REF_DIR)):
        if not f.endswith(".md"):
            continue
        rows, norig = parse_ref(os.path.join(REF_DIR, f))
        st = stats(rows)
        st["n_orig_rows"] = norig
        refs[f] = st
    # 本片 V4（文本来自解说词定稿_V4.md，时长来自 tts_裁剪_V4.json 的 trim_s）
    md = os.path.join(ROOT, "解说词", "解说词定稿_V4.md")
    import re as _re
    rows = []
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
        c = [x.strip() for x in s.strip("|").split("|")]
        if len(c) >= 2 and _re.fullmatch(r"\d{1,3}", c[0]):
            rows.append({"t": None, "dur": None, "text": c[1]})
    tts = json.load(open(os.path.join(ROOT, "解说配音", "tts_裁剪_V4.json"), encoding="utf-8"))
    dmap = {"N%03d" % s["num"]: s["trim_s"] for s in tts["sentences"]}
    for i, r in enumerate(rows):
        r["dur"] = dmap.get("N%03d" % (i + 1))
    ours = stats(rows)
    ours["trim_total_s"] = tts["trim_total_s"]
    ours["chars_per_s_voiced"] = tts["avg_chars_per_s"]
    ours["n_to_o_share"] = None

    out = {"refs": refs, "ours_v4": ours}
    with open(os.path.join(OUT_DIR, "解说词对比_数据.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    # markdown
    lines = ["# 解说词对比：5 篇参考片 vs 本片 V4（怎么讲、信息负载、节奏）", ""]
    lines.append("## 1. 句长与单句时长（纯文本统计；参考片取字幕表「解说」行，本片取 V4 43 句 + TTS 裁剪实测）")
    lines.append("")
    lines.append("| 片 | 解说句 | 总字 | 句均字 | 中位字 | p90字 | 最长字 | 句时长均 | 中位s | p90s | 最长s | 短语块/句均 | ≥4块句数 | 数字/句均 |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for k, v in refs.items():
        lines.append("| %s | %d | %d | %.1f | %s | %s | %s | %s | %s | %s | %s | %.1f | %d | %.2f |" % (
            k.replace("_字幕.md", ""), v["n"], v["chars"], v["char_avg"], v["char_median"], v["char_p90"], v["char_max"],
            v["dur_avg"], v["dur_median"], v["dur_p90"], v["dur_max"], v["blocks_avg"], v["blocks_ge4"], v["num_avg"]))
    v = ours
    lines.append("| **本片 V4（我们）** | %d | %d | %.1f | %s | %s | %s | %s | %s | %s | %s | %.1f | %d | %.2f |" % (
        v["n"], v["chars"], v["char_avg"], v["char_median"], v["char_p90"], v["char_max"],
        v["dur_avg"], v["dur_median"], v["dur_p90"], v["dur_max"], v["blocks_avg"], v["blocks_ge4"], v["num_avg"]))
    lines.append("")
    lines.append("注：短语块＝按空格/标点切开的「一口气词块」数，粗略衡量单句塞了几件事；参考片字幕表是 ASR 分句（通常一句一条），本片是手写句。")
    lines.append("")
    lines.append("## 2. 参考片 5 篇的长句样例（看它们一句最多装多少事）")
    for k, v in refs.items():
        lines.append("- **%s**：" % k.replace("_字幕.md", ""))
        for l, t in v["longest"][:3]:
            lines.append("  - %d字：%s" % (l, t))
    lines.append("")
    lines.append("## 3. 本片 V4 的长句样例")
    for l, t in ours["longest"]:
        lines.append("- %d字：%s" % (l, t))
    with open(os.path.join(OUT_DIR, "解说词对比_参考片vs本片.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("OK -> 分析\\解说词对比_参考片vs本片.md")
    print("ours: n=%d chars=%d avg=%.1f median=%s p90=%s max=%s dur_avg=%s dur_med=%s dur_p90=%s blocks_avg=%.1f blocks>=4=%d nums/句=%.2f" % (
        v["n"], v["chars"], v["char_avg"], v["char_median"], v["char_p90"], v["char_max"],
        v["dur_avg"], v["dur_median"], v["dur_p90"], v["blocks_avg"], v["blocks_ge4"], v["num_avg"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
