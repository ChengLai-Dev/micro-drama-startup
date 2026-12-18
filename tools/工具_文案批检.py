# -*- coding: utf-8 -*-
"""解说词机械批检（定稿后安全网，只用于定位局部改；不得写回创作 prompt 当规则）

用法:
  python tools\\工具_文案批检.py 解说词定稿_V3.md
  python tools\\工具_文案批检.py 解说词定稿_V3.md --names "林北,苏婉,赵刚,唐小鱼,周敏" --json out.json
  python tools\\工具_文案批检.py 解说词定稿_V3.md --watch "只松半句,一口没付"

检查（全部只报数不修改）:
  - 句数/字数/预估时长(@--cps 字/秒，默认 7.0)/句长分布/长句>13字
  - 人名出现次数（--names 给名单；解说正文应为 0）
  - 转折/钩子词占比（参考片约 20%，仅作体感指标）
  - 连续无原声区间估算（md 中 `| — | [O] ...` 原声标记切段；每句=字数/cps+0.4s；**仅记录提示，不作硬规则**——参考片自己也不统一）
  - 可疑缩略/病句扫描（--watch 关键词表）
"""
import json
import re
import sys


def parse_md(path):
    rows = []
    in_sec3 = False
    for line in open(path, encoding="utf-8"):
        s = line.strip()
        if s.startswith("## 3"):
            in_sec3 = True
            continue
        if in_sec3 and s.startswith("## "):
            break
        if not in_sec3 or not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) < 2:
            continue
        if re.fullmatch(r"\d{1,3}", cells[0]):
            rows.append(("N", int(cells[0]), cells[1]))
        elif cells[0] in ("—", "-") and "[O]" in cells[1]:
            rows.append(("O", None, cells[1]))
    return rows


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 1
    path = args[0]
    names = []
    if "--names" in args:
        names = [x.strip() for x in args[args.index("--names") + 1].split(",") if x.strip()]
    watch = []
    if "--watch" in args:
        watch = [x.strip() for x in args[args.index("--watch") + 1].split(",") if x.strip()]
    out_json = args[args.index("--json") + 1] if "--json" in args else None
    rows = parse_md(path)
    sents = [(n, t) for k, n, t in rows if k == "N"]
    if not sents:
        print("no sentences parsed")
        return 1
    cps = float(args[args.index("--cps") + 1]) if "--cps" in args else 7.0
    lens = [len([c for c in t if not c.isspace()]) for _, t in sents]
    est = [round(l / cps + 0.4, 2) for l in lens]
    res = {
        "file": path,
        "sentences": len(sents),
        "chars": sum(lens),
        "est_total_s": round(sum(est), 1),
        "est_total_min": round(sum(est) / 60, 2),
        "avg_len": round(sum(lens) / len(lens), 1),
        "max_len": max(lens),
        "over13": [{"num": n, "len": l, "text": t} for (n, t), l in zip(sents, lens) if l > 13],
        "name_hits": {},
        "hook_ratio": 0.0,
        "regions_over20": [],
        "watch_hits": [],
    }
    if names:
        for nm in names:
            hit = [n for n, t in sents if nm in t]
            if hit:
                res["name_hits"][nm] = hit
    hooks = ["谁知", "可谁", "没想到", "结果", "竟然", "居然", "偏偏", "谁料", "怎料", "可", "却", "但", "原来", "本以为", "以为", "下一秒", "转眼", "竟"]
    hc = sum(1 for _, t in sents if any(w in t for w in hooks))
    res["hook_ratio"] = round(hc / len(sents), 2)
    # 连续无原声区间
    cur, cur_est = [], 0.0
    regions = []

    def flush():
        nonlocal cur, cur_est
        if cur:
            regions.append({"first": cur[0], "last": cur[-1], "n": len(cur), "est_s": round(cur_est, 2)})
        cur, cur_est = [], 0.0

    for k, n, t in rows:
        if k == "O":
            flush()
        else:
            l = len([c for c in t if not c.isspace()])
            cur.append(n)
            cur_est += l / cps + 0.4
    flush()
    res["regions"] = regions
    res["regions_over20"] = [r for r in regions if r["est_s"] > 20.0]
    if watch:
        for (n, t) in sents:
            if any(w in t for w in watch):
                res["watch_hits"].append({"num": n, "text": t})
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if out_json:
        json.dump(res, open(out_json, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(main())
