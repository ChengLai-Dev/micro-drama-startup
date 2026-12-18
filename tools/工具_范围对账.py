# -*- coding: utf-8 -*-
"""范围/配额核对：只列核对信息，不判 PASS/FAIL，不做范围限制（2026-12-17 用户定版降级）。

为什么不再判 FAIL：范围由 AI 自己判断（可只挑一件/一组回合/两条线，也可全讲），判据只有目标观众第一次听
能不能跟上；选线决策是 AI 的判断留档，不是范围硬门。所以本脚本只把「声明的范围/判断 vs 定稿与画面实际
用到的集」「交付物里自愿写下的配额/节奏用语」列出来，供 AI 自己对照和用户复核——不拦、不判死。

三份数据（都只读）：
  1. 解说词\\选线决策.md      → 声明的「涉及集」「主动不讲的集」「观众只需记住的 1–2 件事」（缺了只提示）
  2. 解说词\\解说词定稿_V*.md → [O] 原声行实际引用的集；自加配额 / 节奏用语（只提示）
  3. 中间产物\\EDL_源段.json（或 N段选段.json，可选）→ 画面实际取自哪些集

任何情况下跑完都 exit 0（只输出信息，不判断对错）；读不到工作区 / 用法错 exit 2。

用法：
    python tools\\工具_范围对账.py --drama-dir 工作区\\我靠囤货救全家
    python tools\\工具_范围对账.py --drama-dir 工作区\\我靠囤货救全家 --json 审核\\范围对账.json
    python tools\\工具_范围对账.py --selftest
"""
import glob
import json
import os
import re
import sys

EP_RE = re.compile(r"ep\s*0?(\d{1,3})", re.I)
RANGE_RE = re.compile(r"ep\s*0?(\d{1,3})\s*[-–—~至到]\s*(?:ep\s*)?0?(\d{1,3})", re.I)

# 创作交付物里出现就列出提示的自加配额 / 节奏用语（只提示，不判 FAIL、不拦截）
QUOTA_PATTERNS = [
    (r"字数", "字数"), (r"句数", "句数"), (r"句长", "句长"), (r"句均", "句均"),
    (r"每句\s*[0-9０-９一二三四五六七八九十两]", "每句几字"),
    (r"语速\s*[+\-±]?\s*[0-9０-９]", "语速指标"),
    (r"字\s*/\s*秒", "字/秒"),
    (r"(?:压到|压进|压缩到|控制在|不超过|别超)\s*[0-9０-９一二三四五六七八九十两]+\s*(?:字|句|秒|分钟)", "自加配额"),
    (r"占比|百分比", "占比"),
]
STEER_PATTERNS = [r"对标参考片", r"节奏对标", r"一口气连讲"]

# 引号内（引用用户原话 / 规则原文）与否定语境（禁止写… / 不设…）不算自加配额
QUOTE_RE = re.compile(r"「[^」]*」|“[^”]*”|\"[^\"]*\"|『[^』]*』")
NEG_BEFORE = ("禁", "不得", "不许", "不要", "不设", "不写", "不按", "避免", "别", "勿", "拒绝", "非")

CREATIVE_DOCS = ["解说词/选线决策.md", "解说词/方向稿.md"]


def _read(path):
    with open(path, encoding="utf-8-sig") as f:
        return f.read()


def _eps_in(text):
    eps = set()
    for m in RANGE_RE.finditer(text):
        a, b = int(m.group(1)), int(m.group(2))
        if a <= b and b - a < 200:
            eps.update(range(a, b + 1))
    for m in EP_RE.finditer(text):
        eps.add(int(m.group(1)))
    return eps


def _sections(lines):
    """按标题切节，返回 [(标题, [行])]。"""
    out, cur = [], None
    for line in lines:
        m = re.match(r"^\s*#{1,6}\s*(.+?)\s*$", line)
        if m:
            cur = (m.group(1), [])
            out.append(cur)
        elif cur is not None:
            cur[1].append(line)
    return out


def parse_selection(path):
    """从选线决策.md 解析 涉及集 / 主动不讲的集 / 观众只需记住的事（格式宽容，解析不到不报错）。"""
    lines = _read(path).splitlines()
    secs = _sections(lines)
    declared, dropped, takeaways = set(), set(), []
    for title, body in secs:
        if "涉及" in title or "覆盖" in title or "范围" in title:
            for line in body:
                declared |= _eps_in(line)
        if "放弃" in title or "舍弃" in title or "不选" in title or "不讲" in title:
            for line in body:
                s = line.strip()
                if not s:
                    continue
                if s.startswith("|"):
                    cells = [c.strip() for c in s.strip("|").split("|")]
                    if cells and not set(cells[0]) <= set("-: "):
                        dropped |= _eps_in(cells[0])
                else:
                    dropped |= _eps_in(s)
        if "记住" in title:
            takeaways = [l.strip() for l in body if l.strip() and not l.strip().startswith(">")]
    if not declared:
        for line in lines:
            if ("涉及集" in line or "涉及" in line or "覆盖" in line) and not line.lstrip().startswith(">"):
                declared |= _eps_in(line)
    if not dropped:
        for line in lines:
            if ("放弃" in line or "舍弃" in line) and not line.lstrip().startswith(">"):
                dropped |= _eps_in(line) or _eps_in(line.split("：", 1)[-1])
    dropped -= declared
    return declared, dropped, takeaways


def latest_script(drama_dir):
    cands = glob.glob(os.path.join(drama_dir, "解说词", "解说词定稿_V*.md"))
    if not cands:
        return None

    def ver(p):
        m = re.search(r"_V(\d+)\.md$", p)
        return int(m.group(1)) if m else 0

    return max(cands, key=ver)


def parse_script_o_eps(path):
    eps = {}
    for line in _read(path).splitlines():
        if "[O]" in line or re.match(r"^\s*\|\s*O\d+\s*\|", line):
            for e in _eps_in(line):
                eps[e] = eps.get(e, 0) + 1
    return eps


def parse_edl_eps(drama_dir):
    for name in ("EDL_源段.json", "N段选段.json"):
        p = os.path.join(drama_dir, "中间产物", name)
        if not os.path.exists(p):
            continue
        try:
            d = json.loads(_read(p))
        except (OSError, ValueError):
            continue
        segs = d.get("segments") or d.get("sentences") or []
        eps = {}
        for s in segs:
            src = s.get("source") or {}
            ep = src.get("ep")
            if isinstance(ep, int):
                eps[ep] = eps.get(ep, 0) + 1
        if eps:
            return eps, name
    return {}, None


def _hit(line, pat):
    """行内命中 pat，但引号内（引用原话/规则）与否定语境（禁止/不设/不写…）不算。"""
    masked = QUOTE_RE.sub(lambda m: "　" * len(m.group(0)), line)
    for m in re.finditer(pat, masked):
        before = masked[max(0, m.start() - 8):m.start()]
        if any(n in before for n in NEG_BEFORE):
            continue
        return True
    return False


def scan_creative_docs(drama_dir):
    """扫创作交付物里的自加配额 / 自加节奏用语（引号内与否定语境豁免；只返回提示项）。"""
    quota, steer = [], []
    docs = [os.path.join(drama_dir, p.replace("/", os.sep)) for p in CREATIVE_DOCS]
    script = latest_script(drama_dir)
    if script:
        docs.append(script)
    for p in docs:
        if not os.path.exists(p):
            continue
        rel = os.path.relpath(p, drama_dir)
        for i, line in enumerate(_read(p).splitlines(), 1):
            for pat, label in QUOTA_PATTERNS:
                if _hit(line, pat):
                    quota.append({"file": rel, "line": i, "what": label, "text": line.strip()})
                    break
            for pat in STEER_PATTERNS:
                if _hit(line, pat):
                    steer.append({"file": rel, "line": i, "text": line.strip()})
                    break
    return quota, steer


def check(drama_dir):
    res = {"drama_dir": drama_dir, "notes": [], "info": {}}
    sel_path = os.path.join(drama_dir, "解说词", "选线决策.md")
    declared, dropped, takeaways = set(), set(), []
    if not os.path.exists(sel_path):
        res["notes"].append("没有 解说词\\选线决策.md（AI 的判断留档，建议写；不强制）")
    else:
        declared, dropped, takeaways = parse_selection(sel_path)
        if not declared:
            res["notes"].append("选线决策里没解析到「涉及集」（建议第 3 节写 - 涉及集：epNN–epNN 便于核对；不强制）")
        if not takeaways:
            res["notes"].append("选线决策没写「观众看完只需记住的 1–2 件事」（接收端预检没有对照标准）")

    script = latest_script(drama_dir)
    o_eps = {}
    if not script:
        res["notes"].append("找不到 解说词\\解说词定稿_V*.md")
    else:
        o_eps = parse_script_o_eps(script)
        res["info"]["script"] = os.path.relpath(script, drama_dir)
        for ep in sorted(set(o_eps) & dropped):
            res["notes"].append("定稿 [O] 原声用到声明主动不讲的 ep%02d：复核是否一致" % ep)
        for ep in sorted(set(o_eps) - declared - dropped):
            if declared:
                res["notes"].append("定稿 [O] 原声用到 ep%02d，不在声明的涉及集里：复核是否一致" % ep)

    edl_eps, edl_name = parse_edl_eps(drama_dir)
    if edl_eps:
        res["info"]["edl"] = edl_name
        for ep in sorted(set(edl_eps) & dropped):
            res["notes"].append("%s 里画面取自声明主动不讲的 ep%02d（%d 段）：复核是否一致"
                                 % (edl_name, ep, edl_eps[ep]))
        for ep in sorted(set(edl_eps) - declared - dropped):
            if declared:
                res["notes"].append("%s 里画面取自 ep%02d（%d 段），不在声明的涉及集里：复核是否一致"
                                     % (edl_name, ep, edl_eps[ep]))

    quota, steer = scan_creative_docs(drama_dir)
    for q in quota:
        res["notes"].append("交付物里出现自加数字配额词（%s）：%s L%d「%s」（仅提示，不拦；写取舍可以，写指标没必要）"
                             % (q["what"], q["file"], q["line"], q["text"][:60]))
    for s in steer:
        res["notes"].append("交付物里出现自加节奏用语：%s L%d「%s」（仅提示）"
                             % (s["file"], s["line"], s["text"][:60]))

    res["info"].update({
        "declared_eps": sorted(declared),
        "dropped_eps": sorted(dropped),
        "o_eps": {str(k): v for k, v in sorted(o_eps.items())},
        "edl_eps": {str(k): v for k, v in sorted(edl_eps.items())},
        "takeaways": takeaways,
    })
    return res


def selftest():
    import tempfile
    ok = True
    with tempfile.TemporaryDirectory() as td:
        d = os.path.join(td, "剧")
        os.makedirs(os.path.join(d, "解说词"))
        os.makedirs(os.path.join(d, "中间产物"))
        # 样例 A：声明主动不讲 ep01–ep07，定稿 [O] 引用 ep05 → 列一致性提示（不拦）
        with open(os.path.join(d, "解说词", "选线决策.md"), "w", encoding="utf-8") as f:
            f.write("# 选线决策\n\n## 2. 观众看完只需要记住的 1–2 件事\n- 仇人拿两箱泡面逼爸爸下跪\n\n"
                    "## 3. 涉及范围\n- 涉及集：ep08–ep19\n\n## 4. 主动不讲的\n| 不讲的集 | 为什么 |\n|---|---|\n| ep01–ep07 | 铺垫拖 |\n")
        with open(os.path.join(d, "解说词", "解说词定稿_V1.md"), "w", encoding="utf-8") as f:
            f.write("| 编号 | 文本 |\n|---|---|\n| 1 | 仇人堵门 |\n| — | [O] ep05 17.6–22.1｜「让给她」 |\n")
        r = check(d)
        hit = any("ep05" in x and "复核" in x for x in r["notes"])
        print("[自检] A 声明不讲的集被 [O] 用到 → 只列复核提示：%s" % ("命中" if hit else "未命中"))
        ok &= hit
        # 样例 B：声明与实际一致 → 无任何提示
        with open(os.path.join(d, "解说词", "解说词定稿_V1.md"), "w", encoding="utf-8") as f:
            f.write("| 编号 | 文本 |\n|---|---|\n| 1 | 仇人堵门 |\n| — | [O] ep12 24.7–33.2｜「跪下」 |\n")
        r = check(d)
        print("[自检] B 一致 → 无提示：%s" % ("通过" if not r["notes"] else "未通过 %s" % r["notes"]))
        ok &= not r["notes"]
        # 样例 B2：引用规则/用户原话（引号内）与否定语境里的配额词 → 不算自加配额，无提示
        with open(os.path.join(d, "解说词", "解说词定稿_V1.md"), "a", encoding="utf-8") as f:
            f.write("\n> 规则原文：「把总字数压到 3 分钟以内」属于禁止的自加配额；不设字数上限，不写每句 12 字这类指标。\n")
        r = check(d)
        hit_b2 = any("自加" in x for x in r["notes"])
        print("[自检] B2 引号内/否定语境豁免：%s" % ("通过" if not r["notes"] and not hit_b2 else "未通过 %s" % r["notes"]))
        ok &= (not r["notes"] and not hit_b2)
        # 样例 C：定稿里自加配额 → 只列提示（不拦）
        with open(os.path.join(d, "解说词", "解说词定稿_V1.md"), "a", encoding="utf-8") as f:
            f.write("\n按云溪 +25% 默认语速把总字数压到 3 分钟以内。\n")
        r = check(d)
        hit = any("自加数字配额" in x for x in r["notes"])
        print("[自检] C 自加配额 → 只列提示：%s" % ("命中" if hit else "未命中"))
        ok &= hit
        # 样例 D：全讲（不放弃任何集、涉及全部集）→ 不算错、无提示
        with open(os.path.join(d, "解说词", "选线决策.md"), "w", encoding="utf-8") as f:
            f.write("# 选线决策\n\n## 2. 观众看完只需要记住的 1–2 件事\n- 小女儿囤货护全家\n\n"
                    "## 3. 涉及范围\n- 涉及集：ep01–ep19\n\n## 4. 主动不讲的\n这次不放弃任何集，全讲。\n")
        with open(os.path.join(d, "解说词", "解说词定稿_V1.md"), "w", encoding="utf-8") as f:
            f.write("| 编号 | 文本 |\n|---|---|\n| 1 | 仇人堵门 |\n| — | [O] ep12 24.7–33.2｜「跪下」 |\n")
        r = check(d)
        print("[自检] D 全讲 → 不算错、无提示：%s" % ("通过" if not r["notes"] else "未通过 %s" % r["notes"]))
        ok &= not r["notes"]
    print("[自检] %s" % ("通过" if ok else "未通过"))
    return 0 if ok else 1


def main():
    args = sys.argv[1:]
    if "--selftest" in args:
        return selftest()
    if "--drama-dir" not in args:
        print(__doc__)
        return 2
    drama_dir = args[args.index("--drama-dir") + 1]
    out_json = args[args.index("--json") + 1] if "--json" in args else None
    if not os.path.isdir(drama_dir):
        print("[对账] 读不到工作区：%s" % drama_dir)
        return 2
    res = check(drama_dir)
    if out_json:
        os.makedirs(os.path.dirname(os.path.abspath(out_json)), exist_ok=True)
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=2)
    info = res["info"]
    print("[对账] 声明涉及集：%s" % (", ".join("ep%02d" % e for e in info.get("declared_eps", [])) or "（无）"))
    print("[对账] 声明主动不讲的集：%s" % (", ".join("ep%02d" % e for e in info.get("dropped_eps", [])) or "（无/全讲）"))
    print("[对账] 定稿 [O] 用到：%s" % (", ".join("ep%02d" % int(k) for k in info.get("o_eps", {})) or "（无）"))
    if info.get("edl_eps"):
        print("[对账] 画面取自（%s）：%s" % (info["edl"], ", ".join("ep%02d" % int(k) for k in info["edl_eps"])))
    for t in info.get("takeaways", []):
        print("[对账] 声明观众只需记住：%s" % t)
    if res["notes"]:
        for n in res["notes"]:
            print("[对账] 提示：%s" % n)
        print("[对账] 以上只是核对信息（不判 PASS/FAIL）；改不改由 AI 自己决定。")
    else:
        print("[对账] 没有需要复核的差异（仅供核对，不判 PASS/FAIL）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
