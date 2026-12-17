# -*- coding: utf-8 -*-
# 工具_跟得上硬检.py — 「观众一遍听就懂、跟得上」硬门（对标 5 篇参考片实测；用户 2026-12-17 要求必须解决）
# 对标数据（5 篇参考片）：解说句均 10.0–12.7 字、中位 10–11、p90 13–17、最长 18–22；
#   单句时长 均 1.5–1.8s / 中位 1.4–1.6s / p90 2.1–2.2s / 最长 2.7–3.2s；短语块 1.0–1.1/句；≥4 块 0 句；数字/句 0.20–0.58
# 用法: python script\工具_跟得上硬检.py --md 解说词\解说词定稿_V5.md [--tts 解说配音\tts_裁剪_V5.json] [--json 审核\跟得上硬检_V5.json]
# exit 0 = PASS；exit 1 = FAIL（列超限项，不许交付）
import argparse
import json
import os
import re
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PUNCT = set("，。！？、；：,.!?;:\"“”‘’（）()《》〈〉【】[]…—-~～ 　\n\r\t")
NUM_RE = re.compile(r"\d+(?:\.\d+)?|[零一二两三四五六七八九十百千万亿]+")

LIMITS = {
    "chars_avg_max": 12.5,
    "chars_max": 16,
    "chars_p90_max": 15,
    "blocks_avg_max": 1.5,
    "blocks_ge4_max": 0,
    "blocks_ge3_ratio_max": 0.12,
    "dur_median_max": 1.7,
    "dur_p90_max": 2.2,
    "dur_max": 3.2,
    "nums_per_sentence_max": 0.5,
    "total_chars_max": 640,
}
# 称谓统一：禁用「同一角色多称呼」或出现真名
FORBIDDEN_TERMS = ["老冤家", "仇人", "李少", "楚贝贝", "楚京川", "楚曼妮", "李耀祖", "王猛", "贝贝"]
# 事件拍数上限（参考片 7718 约 8 回合/119.8s；2:30–2:45 片按 ≤10 回合/≤40 句逻辑动作）
# 粗估：每句「≥2 块」记 2 拍、1 块记 1 拍（总块数即粗拍数）


def chars(t):
    return len([x for x in t if x not in PUNCT])


def parse_md(p):
    rows = []
    insec = False
    for line in open(p, encoding="utf-8"):
        s = line.strip()
        if s.startswith("## 3."):
            insec = True
            continue
        if insec and s.startswith("## "):
            break
        if not insec or not s.startswith("|"):
            continue
        c = [x.strip() for x in s.strip("|").split("|")]
        if len(c) >= 2 and re.fullmatch(r"\d{1,3}", c[0]):
            rows.append({"num": int(c[0]), "text": c[1]})
    return rows


def pctl(v, q):
    s = sorted(v)
    return s[min(len(s) - 1, int(len(s) * q))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--md", required=True)
    ap.add_argument("--tts", default=None)
    ap.add_argument("--json", default=None)
    args = ap.parse_args()
    md = args.md if os.path.isabs(args.md) else os.path.join(ROOT, args.md)
    rows = parse_md(md)
    fails = []
    # 每句
    lens, blocks, nums = [], [], []
    details = []
    for r in rows:
        t = r["text"]
        l = chars(t)
        bl = [x for x in re.split(r"[ 　]+", t.strip()) if x.strip()]
        nb = len(bl)
        nt = len(NUM_RE.findall(t))
        lens.append(l)
        blocks.append(nb)
        nums.append(nt)
        details.append({"num": r["num"], "chars": l, "blocks": nb, "nums": nt, "text": t})
    n = len(rows)
    res = {
        "file": md, "sentences": n, "chars_total": sum(lens),
        "chars_avg": round(statistics.mean(lens), 1), "chars_median": statistics.median(lens),
        "chars_p90": pctl(lens, 0.9), "chars_max": max(lens),
        "blocks_avg": round(statistics.mean(blocks), 2), "blocks_ge4": sum(1 for b in blocks if b >= 4),
        "blocks_ge3": sum(1 for b in blocks if b >= 3), "blocks_total": sum(blocks),
        "nums_per_sentence": round(sum(nums) / n, 2), "nums_total": sum(nums),
    }
    if res["chars_avg"] > LIMITS["chars_avg_max"]:
        fails.append("句均字数 %.1f > %.1f" % (res["chars_avg"], LIMITS["chars_avg_max"]))
    if res["chars_max"] > LIMITS["chars_max"]:
        fails.append("最长句 %d > %d 字" % (res["chars_max"], LIMITS["chars_max"]))
    if res["chars_p90"] > LIMITS["chars_p90_max"]:
        fails.append("p90 字数 %s > %s" % (res["chars_p90"], LIMITS["chars_p90_max"]))
    if res["blocks_avg"] > LIMITS["blocks_avg_max"]:
        fails.append("块/句均 %.2f > %.2f（参考片 1.0–1.1）" % (res["blocks_avg"], LIMITS["blocks_avg_max"]))
    if res["blocks_ge4"] > LIMITS["blocks_ge4_max"]:
        fails.append("≥4 块句 %d > 0" % res["blocks_ge4"])
    if res["blocks_ge3"] / max(1, n) > LIMITS["blocks_ge3_ratio_max"]:
        fails.append("≥3 块句占比 %.2f > %.2f" % (res["blocks_ge3"] / n, LIMITS["blocks_ge3_ratio_max"]))
    if res["nums_per_sentence"] > LIMITS["nums_per_sentence_max"]:
        fails.append("数字/句 %.2f > %.2f" % (res["nums_per_sentence"], LIMITS["nums_per_sentence_max"]))
    if res["chars_total"] > LIMITS["total_chars_max"]:
        fails.append("解说总字数 %d > %d" % (res["chars_total"], LIMITS["total_chars_max"]))
    # 称谓
    alltext = "\n".join(r["text"] for r in rows)
    hits = [w for w in FORBIDDEN_TERMS if w in alltext]
    if hits:
        fails.append("称谓不统一/出现真名：%s" % ",".join(hits))
    # TTS 时长（若给）
    if args.tts:
        tp = args.tts if os.path.isabs(args.tts) else os.path.join(ROOT, args.tts)
        tts = json.load(open(tp, encoding="utf-8"))
        durs = [s["trim_s"] for s in tts["sentences"]]
        res.update({
            "dur_avg": round(statistics.mean(durs), 2), "dur_median": round(statistics.median(durs), 2),
            "dur_p90": round(pctl(durs, 0.9), 2), "dur_max": round(max(durs), 2),
            "tts_trim_total_s": tts["trim_total_s"], "tts_cps": tts["avg_chars_per_s"],
        })
        if res["dur_median"] > LIMITS["dur_median_max"]:
            fails.append("单句中位时长 %.2fs > %.2fs" % (res["dur_median"], LIMITS["dur_median_max"]))
        if res["dur_p90"] > LIMITS["dur_p90_max"]:
            fails.append("单句 p90 时长 %.2fs > %.2fs" % (res["dur_p90"], LIMITS["dur_p90_max"]))
        if res["dur_max"] > LIMITS["dur_max"]:
            fails.append("最长单句 %.2fs > %.2fs" % (res["dur_max"], LIMITS["dur_max"]))
        # 对应逐句时长
        for i, d in enumerate(details):
            if i < len(durs):
                d["dur_s"] = durs[i]
        # 每句时长超限清单
        res["long_dur_sentences"] = [
            {"num": d["num"], "dur_s": d["dur_s"], "text": d["text"]} for d in details if d.get("dur_s", 0) > LIMITS["dur_max"]
        ]
    res["long_sentences"] = sorted(
        [{"num": d["num"], "chars": d["chars"], "blocks": d["blocks"], "text": d["text"]} for d in details],
        key=lambda x: -x["chars"])[:8]
    res["block3_sentences"] = [
        {"num": d["num"], "chars": d["chars"], "blocks": d["blocks"], "text": d["text"]} for d in details if d["blocks"] >= 3]
    res["conclusion"] = "PASS" if not fails else "FAIL"
    res["fails"] = fails
    out = args.json if args.json else os.path.join(ROOT, "审核", "跟得上硬检_%s.json" % os.path.splitext(os.path.basename(md))[0])
    if not os.path.isabs(out):
        out = os.path.join(ROOT, out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print("跟得上硬检 %s：%s（%d 句 %d 字；句均 %.1f / 最长 %s / 块均 %.2f / ≥4块 %d / 数字每句 %.2f%s）" % (
        os.path.basename(md), res["conclusion"], n, res["chars_total"], res["chars_avg"], res["chars_max"],
        res["blocks_avg"], res["blocks_ge4"], res["nums_per_sentence"],
        ("；时长中位 %.2f / p90 %.2f / 最长 %.2f" % (res["dur_median"], res["dur_p90"], res["dur_max"])) if "dur_median" in res else ""))
    for f in fails:
        print("  FAIL:", f)
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
