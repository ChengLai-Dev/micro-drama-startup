# -*- coding: utf-8 -*-
"""接收端预检：把解说词定稿切成窗口，逐窗交给「只听一遍、不能回看」的评审，最后汇总。

为什么不是「让另一个 AI 读全文」：读全文可以回看、可以停、可以倒查，等于做阅读理解题——它抓得出
「拔枪就喊抢」连读会听岔这种解码层问题（抓得很准），但永远抓不出信息量层问题：43 句每句都懂，
连起来照样跟不上。历史 V3 / V4 两次都是 PASS、must-fix 0 条，而用户看片明确表示跟不上。
AI 读得懂 != 观众跟得上。

本脚本做三件事（信息隔离由「评审只读一个文件」保证，不靠主 Agent 拼 prompt）：

  分窗  按播出顺序把定稿切成若干窗口（默认每窗约 15 秒口播量），写出 窗口_NN.md（本窗内容清单，审计用）。
  输入  生成单文件评审输入 评审输入_NN.md：固定协议＋上一窗笔记（直接嵌进文件）＋本窗内容。
        评审只读这一个文件；主 Agent 只转交路径、把回答原样落盘成 笔记_NN.md，不拼 prompt、不改内容。
  汇总  读回各窗笔记，拼成报告，列出观察项（缺挂点 / 记忆吃紧 / 没记住 / 复述不出 等）——
        这是给 AI 的模拟听众反馈，不判硬性 PASS/FAIL、不封锁任何阶段。

不设任何创作阈值：不判字数、不判句长、不判事件数。负载高不高，由评审从自己的笔记里读出来。

用法：
    python tools\\工具_接收端预检.py 分窗 --drama-dir 工作区\\我靠囤货救全家
    python tools\\工具_接收端预检.py 分窗 --drama-dir 工作区\\我靠囤货救全家 --target 15
    python tools\\工具_接收端预检.py 输入 --drama-dir 工作区\\我靠囤货救全家          # 自动取下一窗
    python tools\\工具_接收端预检.py 输入 --drama-dir 工作区\\我靠囤货救全家 --win 2
    python tools\\工具_接收端预检.py 汇总 --drama-dir 工作区\\我靠囤货救全家
    python tools\\工具_接收端预检.py --selftest

退出码：0=报告已生成（不论里面有没有观察项；不判对错）  2=读不到文件 / 用法错误
"""
import glob
import json
import os
import re
import sys

EST_CPS = 6.3            # 没有 TTS 实测时的解说语速估算（字/秒）；只用于切窗，不作任何创作指标
DEFAULT_TARGET = 15.0    # 每窗目标口播量（秒）
NOTE_MAX_CHARS = 100     # 观众笔记字数上限（协议要求，不是创作指标）
NOTE_HARD_CHARS = 160    # 远超上限 = 笔记没压缩、等于把原文当记忆，判本轮无效

EP_RE = re.compile(r"ep\s*0?(\d{1,3})", re.I)
ROW_RE = re.compile(r"^\s*\|(.+)\|\s*$")
TIME_RANGE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*[-–—~至到]\s*(\d+(?:\.\d+)?)")

NOTE_KEYS = ["观众笔记", "缺挂点", "记忆吃紧", "这一窗记住了什么", "终局复述"]
NEG_HEAD = ("无", "没有", "暂无")
CONTRA = ("但", "不过", "只是", "除了", "除外", "然而")


def _read(path):
    with open(path, encoding="utf-8-sig") as f:
        return f.read()


def _norm(s):
    return re.sub(r"[\s，。、！？,.!?：:；;「」\"'（）()【】\[\]—\-·…]", "", s)


def _is_none(s):
    n = _norm(s)
    if not n or n.lower() in ("none", "n/a", "na"):
        return True
    return n.startswith(NEG_HEAD) and not any(c in n for c in CONTRA)


# ---------------------------------------------------------------- 解析定稿

def latest_script(drama_dir):
    cands = glob.glob(os.path.join(drama_dir, "解说词", "解说词定稿_V*.md"))
    if not cands:
        return None

    def ver(p):
        m = re.search(r"_V(\d+)\.md$", p)
        return int(m.group(1)) if m else 0

    return max(cands, key=ver)


PRON_RE = re.compile(r"<([^|>\n]+)\|([^>\n]+)>")


def _display_text(raw):
    """定稿表格显示文本：去 <字|PINYIN> 标音，/ 作停顿不显示，其余按原样。"""
    t = PRON_RE.sub(r"\1", raw)
    t = re.sub(r"[/／]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _split_cells(inner):
    protected = re.sub(r"<[^<>\n]*>", lambda m: m.group(0).replace("|", "\x00"), inner)
    return [c.replace("\x00", "|").strip() for c in protected.split("|")]


def parse_script(path):
    """解析定稿表格：解说句（数字编号）与原声行（— / O1 / [O] 开头）。
    也兼容创作端的编号列表格式：`NN 文本` / `[O ep04 82-84]「…」`（2026-12-19）。"""
    rows = []
    for line in _read(path).splitlines():
        m = ROW_RE.match(line)
        if m:
            cells = _split_cells(m.group(1))
        else:
            m2 = re.match(r"^\s*(\d{1,3})\s+(\S.*)$", line)
            m3 = re.match(r"^\s*\[O\s+([^\]]+)\]\s*(.+)$", line)
            if m2:
                cells = [m2.group(1), m2.group(2)]
            elif m3:
                cells = ["—", "[O %s]%s" % (m3.group(1).strip(), m3.group(2).strip())]
            else:
                continue
        if len(cells) < 2:
            continue
        num, text = cells[0], cells[1]
        if not text or set(num) <= set("-: "):
            continue
        if re.fullmatch(r"\d+", num):
            rows.append({"kind": "N", "num": int(num), "text": _display_text(text)})
        elif num in ("—", "-", "–") or re.fullmatch(r"O\d*", num) or text.startswith("[O]"):
            body = text[3:].strip() if text.startswith("[O]") else text
            head, _, tail = body.partition("｜")
            ep = EP_RE.search(head)
            rng = TIME_RANGE_RE.search(head)
            rows.append({
                "kind": "O",
                "ep": int(ep.group(1)) if ep else None,
                "lines": re.findall(r"「([^」]*)」", tail or body),
                "desc": (tail or body).strip(),
                "dur": round(float(rng.group(2)) - float(rng.group(1)), 3) if rng else None,
            })
    return rows


def load_durations(drama_dir, ver):
    """优先用 TTS 裁剪实测时长；没有就按字数估算。"""
    if ver:
        for name in ("tts_裁剪_%s.json" % ver, "tts_裁剪_TTS_%s.json" % ver):
            p = os.path.join(drama_dir, "解说配音", name)
            if os.path.exists(p):
                try:
                    d = json.loads(_read(p))
                except (OSError, ValueError):
                    return {}, None
                m = {}
                for s in d.get("sentences", []):
                    if "num" in s and "trim_s" in s:
                        m[int(s["num"])] = float(s["trim_s"])
                if m:
                    return m, os.path.basename(p)
    return {}, None


def fill_durations(rows, durs):
    for r in rows:
        if r["kind"] == "N":
            r["dur"] = round(durs.get(r["num"], len(_norm(r["text"])) / EST_CPS), 3)
        else:
            if r.get("dur") is None:
                n = sum(len(_norm(x)) for x in r["lines"])
                r["dur"] = round(max(3.0, n / 4.5), 3)
    return rows


def build_windows(rows, target):
    wins, cur, dur = [], [], 0.0
    for r in rows:
        if cur and dur + r["dur"] > target:
            wins.append(cur)
            cur, dur = [], 0.0
        cur.append(r)
        dur += r["dur"]
    if cur:
        wins.append(cur)
    return wins


# ---------------------------------------------------------------- 写窗口文件

PROTOCOL_HEAD = """# 接收端预检 · 窗口 {idx:02d}/{total:02d}（评审输入；只读本文件）

你是第一次刷到这条视频的普通观众：小学 / 初中文化、累了一天、只听一遍、不能回看、不能暂停。

**你只能读本文件这一个文件**（只允许 read_file；不许写入、不许执行命令）。本文件里只有两样东西：你上一窗写的笔记、这一窗听到的内容。
不许读任何别的文件（尤其不许读解说词全文、观片笔记、全局理解、选线决策、参考片）；不许猜后面会发生什么；不许用你已知的剧情来补。

## 你上一份笔记（你唯一的记忆）

{prev_note}
## 这一窗你听到的内容（按播出顺序）

{content}
## 现在只凭「上一份笔记 + 这一窗」回答

不许回查、不许补充你没听到的、不许评价这条片子好不好看。

1. **观众笔记**（不超过 100 字，大白话）：现在脑子里知道什么、记住了谁、正在等什么。可以覆盖、可以删掉已经不重要的事。
2. **缺挂点**：这一窗里的新信息，需要笔记里没有的前置信息才听得懂吗？需要就写缺什么；不需要写「无」。
3. **记忆吃紧**：笔记是不是开始记不住了（要记的人 / 事 / 数字越来越多、出现「好像在哪听过」的模糊项）？是就写从哪一句开始；不是写「无」。
4. **这一窗观众真正记住了什么**：用自己的话说，不许照抄原文；实在说不出就写「没记住」。
{last_task}
## 输出格式（严格照抄这些标题，不要写别的，不要写解释）

## 观众笔记
（不超过 100 字）

## 缺挂点
（无 / 缺什么）

## 记忆吃紧
（无 / 从哪一句开始）

## 这一窗记住了什么
（自己的话）
{last_fmt}"""

WINDOW_HEAD = """# 接收端预检 · 窗口 {idx:02d}/{total:02d}（本窗内容清单，审计用；派出时只给评审 评审输入_NN.md）

## 这一窗听到的内容（按播出顺序）

{content}"""

FIRST_NOTE_HINT = "（这是第一窗：你现在对这条片子一无所知，脑子里是空的。）"

LAST_TASK = """5. **终局复述**：只凭笔记回答——这条片子讲的是一件什么事？停在哪？有没有哪一段你现在说不清它在讲什么？
"""

LAST_FMT = """
## 终局复述
- 这条片子讲的是：
- 停在哪：
- 有没有哪一段你现在说不清它在讲什么：
"""


def render_content(rows):
    out = []
    for i, r in enumerate(rows, 1):
        if r["kind"] == "N":
            out.append("%d. 【解说】%s" % (i, r["text"]))
        elif r["lines"]:
            out.append("%d. 【原声 · 演员说】%s" % (i, "".join("「%s」" % x for x in r["lines"])))
        else:
            out.append("%d. 【原声 · 无台词动作】%s" % (i, r["desc"]))
    return "\n".join(out) + "\n"


def window_content_text(idx, total, rows):
    return WINDOW_HEAD.format(idx=idx, total=total, content=render_content(rows))


def build_input_text(idx, total, rows, prev_note):
    return PROTOCOL_HEAD.format(
        idx=idx, total=total,
        prev_note=prev_note.strip() + "\n",
        content=render_content(rows),
        last_task=LAST_TASK if idx == total else "",
        last_fmt=LAST_FMT if idx == total else "",
    )


NOTE00 = """# 笔记_00（观众脑子里现在有什么）

（空。第一次刷到这条视频，还什么都没听到。）
"""


def cmd_split(drama_dir, target):
    script = latest_script(drama_dir)
    if not script:
        print("[预检] 找不到 解说词\\解说词定稿_V*.md")
        return 2
    m = re.search(r"_V(\d+)\.md$", script)
    ver = "V%s" % m.group(1) if m else ""
    rows = parse_script(script)
    if not rows:
        print("[预检] 定稿里没解析到解说句或原声行：%s" % script)
        return 2
    durs, dur_src = load_durations(drama_dir, ver)
    fill_durations(rows, durs)
    wins = build_windows(rows, target)

    out_dir = os.path.join(drama_dir, "审核", "接收端预检")
    os.makedirs(out_dir, exist_ok=True)
    for old in glob.glob(os.path.join(out_dir, "窗口_*.md")) + glob.glob(os.path.join(out_dir, "评审输入_*.md")) + glob.glob(os.path.join(out_dir, "笔记_*.md")):
        os.remove(old)
    with open(os.path.join(out_dir, "笔记_00.md"), "w", encoding="utf-8") as f:
        f.write(NOTE00)
    manifest = {
        "drama_dir": drama_dir,
        "script": os.path.relpath(script, drama_dir),
        "ver": ver,
        "target_s": target,
        "duration_source": dur_src or "估算（字数 / %.1f 字每秒；原声按起止秒）" % EST_CPS,
        "total_est_s": round(sum(r["dur"] for r in rows), 2),
        "windows": [],
    }
    for i, w in enumerate(wins, 1):
        name = "窗口_%02d.md" % i
        with open(os.path.join(out_dir, name), "w", encoding="utf-8") as f:
            f.write(window_content_text(i, len(wins), w))
        manifest["windows"].append({
            "index": i,
            "file": name,
            "note": "笔记_%02d.md" % i,
            "input": "评审输入_%02d.md" % i,
            "est_s": round(sum(r["dur"] for r in w), 2),
            "rows": w,
        })
    with open(os.path.join(out_dir, "分窗清单.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    with open(os.path.join(out_dir, "运行说明.md"), "w", encoding="utf-8") as f:
        f.write(RUN_GUIDE % {"n": len(wins), "out": os.path.relpath(out_dir, drama_dir)})

    print("[预检] 定稿：%s（%s）" % (manifest["script"], ver or "无版本号"))
    print("[预检] 时长来源：%s｜估算总口播量 %.1fs" % (manifest["duration_source"], manifest["total_est_s"]))
    print("[预检] 切出 %d 个窗口（目标每窗 %.0fs）→ %s" % (len(wins), target, os.path.relpath(out_dir, drama_dir)))
    for w in manifest["windows"]:
        nums = [str(r.get("num")) for r in w["rows"] if r["kind"] == "N"]
        print("        窗口 %02d｜%.1fs｜解说句 %s%s" % (
            w["index"], w["est_s"], "–".join([nums[0], nums[-1]]) if nums else "无",
            "＋原声" if any(r["kind"] == "O" for r in w["rows"]) else ""))
    print("[预检] 下一步：`输入` 生成第 1 窗单文件评审输入 → 派只读评审 → 原样落盘 笔记_NN.md → 再 `输入` 下一窗（见 运行说明.md / tools\\模板_接收端预检_主Agent.md），全部跑完后执行「汇总」。")
    return 0


def cmd_input(drama_dir, win=None):
    """生成某一窗的单文件评审输入：协议＋上一窗笔记（嵌入）＋本窗内容。"""
    out_dir = os.path.join(drama_dir, "审核", "接收端预检")
    man_path = os.path.join(out_dir, "分窗清单.json")
    if not os.path.exists(man_path):
        print("[预检] 还没有分窗清单：先跑「分窗」")
        return 2
    man = json.loads(_read(man_path))
    wins = man["windows"]
    total = len(wins)
    if win is None:
        for w in wins:
            if not os.path.exists(os.path.join(out_dir, w["note"])):
                win = w["index"]
                break
        else:
            print("[预检] 所有窗口都有笔记了：直接跑「汇总」")
            return 2
    if win < 1 or win > total:
        print("[预检] 窗口号越界：%d（共 %d 窗）" % (win, total))
        return 2
    w = wins[win - 1]
    if win == 1:
        prev = FIRST_NOTE_HINT
    else:
        prev_path = os.path.join(out_dir, "笔记_%02d.md" % (win - 1))
        if not os.path.exists(prev_path):
            print("[预检] 上一窗（窗口 %02d）的笔记还没落盘：先跑完上一窗再生成窗口 %02d 的输入" % (win - 1, win))
            return 2
        prev = _read(prev_path)
    text = build_input_text(win, total, w["rows"], prev)
    target = os.path.join(out_dir, "评审输入_%02d.md" % win)
    with open(target, "w", encoding="utf-8") as f:
        f.write(text)
    print("[预检] 已写窗口 %02d 的单文件评审输入：%s" % (win, target))
    print("[预检] 派活原文（逐窗只改路径；只给这一个文件）：")
    print("        你是第一次刷到这条视频的普通观众。只读 `%s` 这一个文件，严格按文件里的协议回答，只输出协议要求的四节（最后一窗五节）。不许读任何其他文件，不许猜后面会发生什么。" % target)
    return 0


RUN_GUIDE = """# 接收端预检 · 运行说明（共 %(n)d 个窗口）

> 信息隔离靠「评审只读一个文件」保证：每窗的 `评审输入_NN.md` 由脚本生成，里面只有「你上一窗写的笔记 + 这一窗听到的内容」，没有全文、没有后面、没有别的材料。主 Agent 不拼 prompt、不改内容、只转交路径。

1. 生成第 1 窗输入：`python tools\\工具_接收端预检.py 输入 --drama-dir <本工作区>` → `%(out)s\\评审输入_01.md`
2. 派 fresh-context、**只读**（只给 read_file，不给写入/执行）评审子 Agent，派活原文（逐窗只改路径，串行）：
   > 你是第一次刷到这条视频的普通观众。只读 `%(out)s\\评审输入_01.md` 这一个文件，严格按文件里的协议回答，只输出协议要求的四节（最后一窗五节）。不许读任何其他文件，不许猜后面会发生什么。
3. 收到回答后**原样落盘**到 `%(out)s\\笔记_01.md`；再跑 `python tools\\工具_接收端预检.py 输入 --drama-dir <本工作区>`（自动取下一窗）生成 `评审输入_02.md`，再派下一窗。
4. 全部跑完：`python tools\\工具_接收端预检.py 汇总 --drama-dir <本工作区>` → 出「模拟听众反馈报告」。
5. 报告交给 AI 自己判断改不改：采纳局部问题就只改那几句并复查受影响窗口；采纳范围性反馈可回阶段 2.5 重想；保留不改在审核说明写理由。汇总 exit 0 只表示报告已生成，不判对错。

`窗口_NN.md` 只是本窗内容清单（审计用），**不要**交给评审；评审只读 `评审输入_NN.md` 一个文件。细则见 `tools\\模板_接收端预检_主Agent.md`。
"""


# ---------------------------------------------------------------- 汇总

def parse_note(path):
    text = _read(path)
    text = re.sub(r"^```[a-zA-Z]*\s*$", "", text, flags=re.M)
    text = re.sub(r"^```\s*$", "", text, flags=re.M)
    secs, cur = {}, None
    for line in text.splitlines():
        m = re.match(r"^\s*#{1,6}\s*(.+?)\s*$", line)
        if m:
            cur = m.group(1).strip()
            secs[cur] = []
        elif cur is not None:
            secs[cur].append(line)
    return {k: "\n".join(v).strip() for k, v in secs.items()}


def _get(secs, key):
    for k, v in secs.items():
        if k.replace(" ", "") == key:
            return v
    return None


def cmd_merge(drama_dir):
    out_dir = os.path.join(drama_dir, "审核", "接收端预检")
    man_path = os.path.join(out_dir, "分窗清单.json")
    if not os.path.exists(man_path):
        print("[预检] 还没有分窗清单：先跑「分窗」")
        return 2
    man = json.loads(_read(man_path))
    wins = man["windows"]
    fails, violations, hints, rows_out = [], [], [], []

    for w in wins:
        i = w["index"]
        note_path = os.path.join(out_dir, w["note"])
        if not os.path.exists(note_path):
            violations.append("窗口 %02d 没有笔记（%s 未落盘）" % (i, w["note"]))
            rows_out.append((w, None))
            continue
        secs = parse_note(note_path)
        note = _get(secs, "观众笔记")
        hang = _get(secs, "缺挂点")
        tight = _get(secs, "记忆吃紧")
        got = _get(secs, "这一窗记住了什么")
        if note is None or hang is None or tight is None or got is None:
            violations.append("窗口 %02d 的笔记缺协议要求的标题（观众笔记 / 缺挂点 / 记忆吃紧 / 这一窗记住了什么）" % i)
        note = note or ""
        hang = hang or ""
        tight = tight or ""
        got = got or ""
        nlen = len(_norm(note))
        if nlen > NOTE_HARD_CHARS:
            violations.append("窗口 %02d 观众笔记 %d 字，远超协议上限 %d 字：笔记没有压缩，等于把原文当记忆，本轮无效"
                              % (i, nlen, NOTE_MAX_CHARS))
        elif nlen > NOTE_MAX_CHARS:
            hints.append("窗口 %02d 观众笔记 %d 字，略超协议上限 %d 字：压缩不够，敏感度会下降（不判 FAIL）"
                         % (i, nlen, NOTE_MAX_CHARS))
        body = _norm("".join(r.get("text", "") + "".join(r.get("lines", [])) + r.get("desc", "") for r in w["rows"]))
        if len(_norm(got)) >= 6 and _norm(got) in body:
            violations.append("窗口 %02d「记住了什么」是照抄原文，评审违规" % i)
        if not _is_none(hang):
            fails.append({"window": i, "type": "缺挂点", "say": hang})
        if not _is_none(tight):
            fails.append({"window": i, "type": "记忆吃紧", "say": tight})
        if not got or _norm(got) in ("没记住", "记不住", "不知道"):
            fails.append({"window": i, "type": "没记住", "say": got or "（空）"})
        rows_out.append((w, {"note": note, "hang": hang, "tight": tight, "got": got,
                            "final": _get(secs, "终局复述") if i == len(wins) else None}))

    final = None
    last = rows_out[-1][1] if rows_out else None
    if last is not None:
        final = last.get("final")
        if not final:
            violations.append("最后一窗（窗口 %02d）没有「终局复述」" % len(wins))
    else:
        violations.append("没有任何窗口笔记")

    unclear = ""
    if final:
        for line in final.splitlines():
            if "说不清" in line:
                unclear = line.split("：", 1)[-1].strip() if "：" in line else line.strip()
        if not _is_none(unclear):
            fails.append({"window": len(wins), "type": "终局说不清", "say": unclear})
        if not any("讲的是" in l and l.split("：", 1)[-1].strip() for l in final.splitlines()):
            fails.append({"window": len(wins), "type": "复述不出主线", "say": final})

    takeaways = []
    sel = os.path.join(drama_dir, "解说词", "选线决策.md")
    if os.path.exists(sel):
        for title, body in _sections(_read(sel).splitlines()):
            if "记住" in title:
                takeaways = [l.strip() for l in body if l.strip() and not l.strip().startswith(">")]

    n_obs = len(fails)
    lines = []
    lines.append("# 接收端预检 · %s 定稿 %s" % (os.path.basename(os.path.normpath(drama_dir)), man.get("ver") or ""))
    lines.append("")
    lines.append("- 口径：每个窗口一个 fresh-context、只读的评审子 Agent；它只能看到「自己上一窗的笔记 + 这一窗」，看不到全文、看不到后面、回不了前面。")
    lines.append("- 窗口：%d（目标每窗约 %.0fs；时长来源：%s；估算总口播量 %.1fs）" % (
        len(wins), man.get("target_s", DEFAULT_TARGET), man.get("duration_source", "?"), man.get("total_est_s", 0)))
    if n_obs or violations:
        lines.append("- **观察项：%d 处**（缺挂点/记忆吃紧/没记住/终局说不清/复述不出主线）＋ 反馈有效性提示 %d 项" % (n_obs, len(violations)))
    else:
        lines.append("- **观察项：0 处**（这份模拟听众反馈没有暴露明显卡点）")
    lines.append("- 性质：给 AI 的模拟听众反馈，不是硬判、不是硬门；改不改由 AI 自己决定（不采纳在审核说明写理由），最终是否跟得上由阶段 6 用户看片判定。")
    lines.append("")
    lines.append("## 1. 窗口记录")
    lines.append("")
    lines.append("| 窗 | 口播量 | 解说句 | 观众笔记（评审自己写的） | 缺挂点 | 记忆吃紧 | 观众记住了什么 |")
    lines.append("|---|---|---|---|---|---|---|")
    for w, n in rows_out:
        nums = [str(r.get("num")) for r in w["rows"] if r["kind"] == "N"]
        rng = "–".join([nums[0], nums[-1]]) if nums else "无"
        if n is None:
            lines.append("| %02d | %.1fs | %s | （未跑） | | | |" % (w["index"], w["est_s"], rng))
        else:
            cell = lambda s: s.replace("|", "/").replace("\n", " ") or "（空）"  # noqa: E731
            lines.append("| %02d | %.1fs | %s | %s | %s | %s | %s |" % (
                w["index"], w["est_s"], rng, cell(n["note"]), cell(n["hang"]), cell(n["tight"]), cell(n["got"])))
    lines.append("")
    lines.append("## 2. 终局复述（评审只凭笔记）")
    lines.append("")
    lines.append(final if final else "（缺失：最后一窗没有写终局复述）")
    lines.append("")
    lines.append("## 3. 声明要点 vs 终局复述（主 Agent 逐条对照后填；怎么处理由 AI 自己定）")
    lines.append("")
    if takeaways:
        lines.append("- 选线决策声明「观众看完只需要记住的 1–2 件事」逐条对照：")
        for k, t in enumerate(takeaways, 1):
            lines.append("  - [ ] 声明要点 %d：%s → 终局复述里：□说到了　□被压缩/含糊　□没有" % (k, t))
    else:
        lines.append("- 选线决策声明：缺 `解说词\\选线决策.md` 或第 2 节没写（没有复述对照标准）")
    lines.append("- 接收端终局复述原文：见第 2 节（主 Agent 把复述原话摘到这里对照）")
    lines.append("- **复述缺项**（声明有话、复述没说到或只剩空词如「底牌」的）：（主 Agent 填）")
    lines.append("- 注：预检只是文本分窗，**看不到句密度、长句连听、无原声疲劳**；0 观察项 ≠ 观众跟得上——最终以阶段 6 用户看片为准。")
    lines.append("")
    lines.append("## 4. 观察项（只列现象给 AI 参考；主 Agent 可回查定稿定位到句，但不许替创作端改写）")
    lines.append("")
    if fails:
        lines.append("| 窗 | 类型 | 评审原话 | 原句（主 Agent 回查后填） | 建议改法（创作端定） |")
        lines.append("|---|---|---|---|---|")
        for f in fails:
            lines.append("| %02d | %s | %s | | |" % (f["window"], f["type"], f["say"].replace("|", "/").replace("\n", " ")))
    else:
        lines.append("无。")
    lines.append("")
    lines.append("## 5. 反馈有效性提示（若有 → 该轮反馈不可信，建议重跑）")
    lines.append("")
    if violations:
        for v in violations:
            lines.append("- %s" % v)
    else:
        lines.append("无。")
    lines.append("")
    lines.append("## 6. 其他提示")
    lines.append("")
    if hints:
        for h in hints:
            lines.append("- %s" % h)
    else:
        lines.append("无。")
    lines.append("")

    rep = os.path.join(drama_dir, "审核", "接收端预检_%s.md" % (man.get("ver") or "V"))
    with open(rep, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print("[预检] 窗口 %d 个｜观察项 %d｜反馈有效性提示 %d｜其他提示 %d" % (len(wins), n_obs, len(violations), len(hints)))
    for f in fails:
        print("        窗口 %02d %s：%s" % (f["window"], f["type"], f["say"].replace("\n", " ")[:70]))
    for v in violations:
        print("        有效性提示：%s" % v)
    for h in hints:
        print("        提示：%s" % h)
    print("[预检] 模拟听众反馈报告已生成 → %s（不判对错；改不改由 AI 自己决定）" % os.path.relpath(rep, drama_dir))
    return 0


def _sections(lines):
    out, cur = [], None
    for line in lines:
        m = re.match(r"^\s*#{1,6}\s*(.+?)\s*$", line)
        if m:
            cur = (m.group(1), [])
            out.append(cur)
        elif cur is not None:
            cur[1].append(line)
    return out


# ---------------------------------------------------------------- 自检

def selftest():
    import tempfile
    ok = True
    with tempfile.TemporaryDirectory() as td:
        d = os.path.join(td, "剧")
        os.makedirs(os.path.join(d, "解说词"))
        with open(os.path.join(d, "解说词", "解说词定稿_V1.md"), "w", encoding="utf-8") as f:
            f.write("| 编号 | 文本 |\n|---|---|\n"
                    "| 1 | 千亿豪门的小女儿 打小只有一样怕的 就是饿 |\n"
                    "| 2 | 别人家千金有钱买车买包 她有钱只往家里搬吃的 |\n"
                    "| — | [O] ep05 17.6–22.1｜「我平时吃的少，把我那份匀出来让给贝贝」 |\n"
                    "| 3 | 末世真的来了 |\n")
        rc = cmd_split(d, 2.0)
        ok &= (rc == 0)
        out_dir = os.path.join(d, "审核", "接收端预检")
        man = json.loads(_read(os.path.join(out_dir, "分窗清单.json")))
        ok &= (len(man["windows"]) >= 2)
        print("[自检] 分窗：%d 个窗口（应 >=2）" % len(man["windows"]))
        # 单文件评审输入：第 1 窗 → 应生成，含协议与本窗内容
        rc_in = cmd_input(d, 1)
        in1 = _read(os.path.join(out_dir, "评审输入_01.md")) if rc_in == 0 else ""
        ok_in1 = (rc_in == 0 and "只能读本文件这一个文件" in in1 and "这一窗你听到的内容" in in1 and "终局复述" not in in1)
        ok &= ok_in1
        print("[自检] 单文件评审输入（第 1 窗，不含终局题）：%s" % ("通过" if ok_in1 else "未通过"))
        # 写一份「跟得上」的笔记 → 报告观察项应为 0
        for w in man["windows"]:
            last = w["index"] == len(man["windows"])
            body = "## 观众笔记\n有个怕饿的豪门小女儿在囤吃的。\n\n## 缺挂点\n无\n\n## 记忆吃紧\n无\n\n## 这一窗记住了什么\n她怕饿，所以拼命囤吃的。\n"
            if last:
                body += "\n## 终局复述\n- 这条片子讲的是：怕饿的小女儿囤货。\n- 停在哪：末世来了。\n- 有没有哪一段你现在说不清它在讲什么：无\n"
            with open(os.path.join(out_dir, w["note"]), "w", encoding="utf-8") as f:
                f.write(body)
        # 第 2 窗输入应把第 1 窗笔记嵌进同一个文件
        rc_in2 = cmd_input(d, 2)
        in2 = _read(os.path.join(out_dir, "评审输入_02.md")) if rc_in2 == 0 else ""
        ok_in2 = (rc_in2 == 0 and "她怕饿，所以拼命囤吃的。" in in2)
        ok &= ok_in2
        print("[自检] 窗口 02 评审输入嵌入上一窗笔记：%s" % ("通过" if ok_in2 else "未通过"))
        rep_path = os.path.join(d, "审核", "接收端预检_V1.md")
        rc = cmd_merge(d)
        rep_txt = _read(rep_path)
        ok_p = (rc == 0 and "观察项：0 处" in rep_txt and "复述缺项" in rep_txt and "看不到句密度" in rep_txt)
        print("[自检] 全程跟得上 → 报告观察项 0（exit 0）：%s" % ("通过" if ok_p else "未通过"))
        ok &= ok_p
        # 把中间一窗改成「记忆吃紧」→ 报告应列出观察项（exit 仍 0）
        mid = man["windows"][0]
        with open(os.path.join(out_dir, mid["note"]), "w", encoding="utf-8") as f:
            f.write("## 观众笔记\n有个怕饿的豪门小女儿在囤吃的。\n\n## 缺挂点\n无\n\n## 记忆吃紧\n从第 2 句开始，要记的人太多了。\n\n## 这一窗记住了什么\n她怕饿。\n")
        rc = cmd_merge(d)
        rep_txt = _read(rep_path)
        hit_tight = (rc == 0 and "记忆吃紧" in rep_txt and "观察项：1 处" in rep_txt)
        print("[自检] 中途记忆吃紧 → 报告列出观察项（exit 仍 0）：%s" % ("命中" if hit_tight else "未命中"))
        ok &= hit_tight
        # 照抄检测 → 应列为反馈有效性提示
        with open(os.path.join(out_dir, mid["note"]), "w", encoding="utf-8") as f:
            f.write("## 观众笔记\n有个怕饿的豪门小女儿在囤吃的。\n\n## 缺挂点\n无\n\n## 记忆吃紧\n无\n\n## 这一窗记住了什么\n千亿豪门的小女儿 打小只有一样怕的 就是饿\n")
        rc = cmd_merge(d)
        rep_txt = _read(rep_path)
        hit_copy = (rc == 0 and "照抄原文" in rep_txt)
        print("[自检] 照抄原文 → 列为反馈有效性提示（exit 仍 0）：%s" % ("命中" if hit_copy else "未命中"))
        ok &= hit_copy
    print("[自检] %s" % ("通过" if ok else "未通过"))
    return 0 if ok else 1


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 2
    if "--selftest" in args:
        return selftest()
    if args[0] not in ("分窗", "输入", "汇总"):
        print(__doc__)
        return 2
    if "--drama-dir" not in args:
        print(__doc__)
        return 2
    drama_dir = args[args.index("--drama-dir") + 1]
    if not os.path.isdir(drama_dir):
        print("[预检] 读不到工作区：%s" % drama_dir)
        return 2
    if args[0] == "分窗":
        target = float(args[args.index("--target") + 1]) if "--target" in args else DEFAULT_TARGET
        return cmd_split(drama_dir, target)
    if args[0] == "输入":
        win = int(args[args.index("--win") + 1]) if "--win" in args else None
        return cmd_input(drama_dir, win)
    return cmd_merge(drama_dir)


if __name__ == "__main__":
    sys.exit(main())
