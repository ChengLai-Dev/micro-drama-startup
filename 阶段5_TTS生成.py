# -*- coding: utf-8 -*-
# 阶段5-TTS 逐句生成（本地 IndexTTS-2.5，零样本克隆参考音色；通用：--drama-dir/DRAMA_DIR 定位剧工作区）
# 定稿表格写法（2026-12-18 用户定版）：
#   / 或 ／        = 句内停顿（送读转逗号，IndexTTS 按逗号停顿；字幕不显示）
#   空格           = 只作排版（送读直接删除，不产生停顿；字幕保留空格供排版/分条）
#   <字|PINYIN>    = 强制读音，如 <种|ZHONG4>（字幕只显示原字，送读原样保留标音）
#   其余标点       = 停顿（送读转逗号，字幕不显示）
# 示例（连读、但字幕分两行）：`南半球50个海岛 全<种|ZHONG4>上了大白菜`
#   → text=`南半球50个海岛 全种上了大白菜`，tts_text=`南半球50个海岛全<种|ZHONG4>上了大白菜`
# 2026-12-17 用户定版：用本地 IndexTTS-2.5 替换 edge-tts；2026-12-18 语速口径修正：默认 duration_factor=0.90（校准区间 0.85–1.00；按裁剪后成品发声速度 6.8–7.2 字/秒校准，硬上限 7.2 超即 FAIL；含停顿整体只记录；禁止为压时长低于 0.85）
# 用法: <index-tts>\.venv\Scripts\python.exe 阶段5_TTS生成.py --drama-dir 工作区\<剧名> --ver V2 [--ref-audio 解说配音\参考音色.wav]
# 输入: <剧>\解说词\解说词定稿_<ver>.md 第 3 节逐句表（跳过 [O] 行）
# 输出:
#   解说词\解说词句子_<ver>.json   [{id, text, tts_text, chars}]  text=字幕显示文本（无标点、保留排版空格），tts_text=送读文本（仅停顿标记转逗号、空格删除）
#   解说配音\N01.wav               逐句 IndexTTS 原始输出缓存（manifest 按 tts_text+engine+ref+lang+duration_factor 判定失效）
#   解说配音\N01_norm.wav          loudnorm I=-13:TP=-2:LRA=11（48k 立体声）
#   解说配音\tts_实测_<ver>.json   [{id,text,tts_text,chars,wav,norm_wav,dur_s}]
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time

REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
_TOOLS = os.path.join(REPO_ROOT, "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)
from GPU队列 import gpu_slot  # noqa: E402
from 剧配置 import resolve_drama_dir, find_repo_root, drama_name, count_syllables  # noqa: E402

try:
    REPO_ROOT = find_repo_root()
except SystemExit:
    pass

ENGINE_ROOT = os.environ.get("INDEXTTS_HOME", r"D:\Code\downloads\index-tts")
ENGINE = "IndexTTS-2.5"
LOUDNORM = "loudnorm=I=-13:TP=-2:LRA=11"
TTS_SPLIT_RE = re.compile(r"[，。！？、；：,.!?;:\"'“”‘’（）()《》〈〉【】\[\]…—\-~～]+")
PAUSE_MARK_RE = re.compile(r"[/／]")
WS_RE = re.compile(r"\s+")
PRON_RE = re.compile(r"<([^|>\n]+)\|([^>\n]+)>")


def make_tts_text(text):
    """送读文本：/（或／）作为句内停顿转逗号；空格只作排版、直接删除不产生停顿；保留 <字|PINYIN> 标音。"""
    t = PAUSE_MARK_RE.sub("，", text)
    t = WS_RE.sub("", t)
    t = TTS_SPLIT_RE.sub("，", t)
    t = re.sub(r"，+", "，", t).strip("，")
    return t


def make_display_text(text):
    """字幕显示文本：去掉 <字|PINYIN> 标音只留汉字；/（停顿符）转成排版空格；去掉标点；连续空白压成单个空格。"""
    t = PRON_RE.sub(r"\1", text)
    t = PAUSE_MARK_RE.sub(" ", t)
    t = re.sub(r"[，。！？、；：,.!?;:\"'“”‘’（）()《》〈〉【】\[\]…—\-~～]+", "", t)
    t = WS_RE.sub(" ", t)
    return t.strip()


def split_cells(line):
    inner = line.strip()
    if inner.startswith("|"):
        inner = inner[1:]
    if inner.endswith("|"):
        inner = inner[:-1]
    protected = re.sub(r"<[^<>\n]*>", lambda m: m.group(0).replace("|", "\x00"), inner)
    return [c.replace("\x00", "|").strip() for c in protected.split("|")]


SEC_STRICT_RE = re.compile(r"^##\s*3[.、]")
ROW_NUM_RE = re.compile(r"\d{1,3}")


def _table_rows(lines):
    """从一段 markdown 行里取「序号 | 文本」表格行。"""
    rows = []
    for line in lines:
        s = line.strip()
        if not s.startswith("|"):
            continue
        cells = split_cells(s)
        if len(cells) < 2 or not ROW_NUM_RE.fullmatch(cells[0]):
            continue
        num = int(cells[0])
        raw = cells[1].strip()
        rows.append({"id": "N%03d" % num, "num": num,
                     "text": make_display_text(raw), "tts_text": make_tts_text(raw)})
    return rows


def _consecutive_from_one(rows):
    nums = [r["num"] for r in rows]
    return bool(nums) and nums == list(range(1, len(nums) + 1))


def parse_md(md_path):
    """取「序号|文本」逐句表。

    优先 `## 3.` / `## 3、` 章节（遇下一个 `## ` 标题即止，与旧行为一致）；
    没有该章节时，退而找「编号从 1 连续递增」的表格章节（避免把已读清单之类的编号表当逐句表）。
    解析不到就返回空列表，由调用方报错——不允许静默产出 0 句。
    """
    with open(md_path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    sections = []  # [(heading, [body lines])]
    cur = None
    for line in lines:
        s = line.strip()
        if s.startswith("## "):
            cur = (s, [])
            sections.append(cur)
        elif cur is not None:
            cur[1].append(line)
    for head, body in sections:
        if SEC_STRICT_RE.match(head):
            return _table_rows(body)
    best = []
    for head, body in sections:
        rows = _table_rows(body)
        if _consecutive_from_one(rows) and len(rows) > len(best):
            best = rows
    return best


def write_json_atomic(path, obj):
    """先写临时文件再 os.replace，避免中断留下半截 json。"""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def resolve_ver(script_dir, arg):
    """--ver 显式给定时原样用；否则取 解说词定稿_V<N>.md 里 N 最大者。"""
    if arg:
        return arg
    cands = []
    if os.path.isdir(script_dir):
        for n in os.listdir(script_dir):
            m = re.match(r"^解说词定稿_V(\d+)\.md$", n)
            if m:
                cands.append((int(m.group(1)), "V%s" % m.group(1)))
    if not cands:
        raise SystemExit("[阶段5-TTS] %s 里没有 解说词定稿_V<N>.md，请用 --ver 指定" % script_dir)
    ver = max(cands)[1]
    print("未指定 --ver，自动选用最新定稿：%s" % ver, flush=True)
    return ver


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def probe_dur(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", path], capture_output=True, text=True)
    if r.returncode != 0 or not (r.stdout or "").strip():
        raise RuntimeError("ffprobe duration failed: %s\n%s" % (path, (r.stderr or "")[:300]))
    return round(float(r.stdout.strip()), 3)


def loudnorm_to_wav(src, wav):
    cmd = ["ffmpeg", "-v", "error", "-i", src, "-af", LOUDNORM,
           "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", "-y", wav]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise RuntimeError("loudnorm failed: %s\n%s" % (src, r.stderr[:400]))


def resolve_ref_audio(arg, voice_dir):
    cand = arg or os.environ.get("INDEXTTS_REF_AUDIO") or os.path.join(voice_dir, "参考音色.wav")
    if not os.path.isfile(cand):
        raise SystemExit(
            "缺少参考音频：%s\n"
            "请用 --ref-audio 指定本人录音或已获授权的声音（5-10 秒干净人声 wav）。" % cand)
    return os.path.abspath(cand)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--drama-dir", default=None, help="剧工作区（默认 DRAMA_DIR / 当前剧）")
    ap.add_argument("--ver", default=None, help="定稿版本（默认取 解说词定稿_V<N>.md 里 N 最大者）")
    ap.add_argument("--ref-audio", default=None, help="参考音色 wav（本人录音或已授权声音）；默认 解说配音\\参考音色.wav")
    ap.add_argument("--duration-factor", type=float, default=0.90, help=">1 变慢，<1 变快，0.5-2.0；默认 0.90（校准区间 0.85–1.00，按裁剪后发声速度 6.8–7.2 字/秒校准，硬上限 7.2，禁止为压时长低于 0.85）")
    ap.add_argument("--lang", default="ZH")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--engine-root", default=ENGINE_ROOT)
    ap.add_argument("--model-dir", default=None)
    ap.add_argument("--cfg", default=None)
    args = ap.parse_args(argv)
    drama_dir = resolve_drama_dir(args.drama_dir, script_file=__file__, repo_root=REPO_ROOT)
    script_dir = os.path.join(drama_dir, "解说词")
    voice_dir = os.path.join(drama_dir, "解说配音")
    model_dir = args.model_dir or os.path.join(args.engine_root, "checkpoints_25")

    ver = resolve_ver(script_dir, args.ver)
    md = os.path.join(script_dir, "解说词定稿_%s.md" % ver)
    if not os.path.isfile(md):
        avail = sorted(n for n in os.listdir(script_dir)
                       if n.startswith("解说词定稿") and n.endswith(".md")) if os.path.isdir(script_dir) else []
        raise SystemExit("找不到定稿文件: %s\n  可用: %s" % (md, "、".join(avail) or "（无）"))
    rows = parse_md(md)
    if not rows:
        raise SystemExit(
            "[阶段5-TTS] 定稿里没解析到「序号|文本」逐句表：%s\n"
            "  需要形如 `| 1 | 文本 |` 的表格（章节标题建议 `## 3. 逐句解说词`）；\n"
            "  纯文本逐句格式（如 `01 文本`）请先转成句表，再用 --ver 指定对应文件。" % md)
    print("parsed sentences:", len(rows), flush=True)
    for r in rows:
        syl, notes = count_syllables(r["text"])
        r["chars"] = len(r["text"].replace(" ", ""))
        r["syllables"] = syl
        if notes:
            r["syllable_notes"] = sorted(set(notes))
            print("[warn] %s 计数提示：%s" % (r["id"], "、".join(sorted(set(notes)))), flush=True)
    write_json_atomic(os.path.join(script_dir, "解说词句子_%s.json" % ver), rows)

    ref_audio = resolve_ref_audio(args.ref_audio, voice_dir)
    ref_hash = sha256_file(ref_audio)
    os.makedirs(voice_dir, exist_ok=True)
    manifest_path = os.path.join(voice_dir, "_tts_manifest.json")
    manifest = {}
    if os.path.exists(manifest_path):
        try:
            with open(manifest_path, encoding="utf-8") as f:
                manifest = json.load(f)
        except (OSError, ValueError) as e:
            print("[阶段5-TTS] manifest 读取失败，按空处理（将重生成）：%s" % e, flush=True)
            manifest = {}

    def key_of(r):
        return {"tts_text": r["tts_text"], "engine": ENGINE, "ref_sha256": ref_hash,
                "lang": args.lang, "duration_factor": args.duration_factor}

    todo = []
    for r in rows:
        wav = os.path.join(voice_dir, r["id"] + ".wav")
        if (not args.force) and os.path.exists(wav) and manifest.get(r["id"]) == key_of(r):
            continue
        todo.append(r)

    if todo:
        with gpu_slot("阶段5_TTS %s %s" % (drama_name(drama_dir), ver), "todo=%d" % len(todo)):
            if args.engine_root not in sys.path:
                sys.path.insert(0, args.engine_root)
            os.environ.setdefault("USE_MODELSCOPE", "true")
            from indextts.infer_v2_5 import IndexTTS2
            cfg = args.cfg or os.path.join(model_dir, "config.yaml")
            t0 = time.time()
            tts = IndexTTS2(cfg_path=cfg, model_dir=model_dir, use_bf16=True,
                            use_cuda_kernel=False, use_torch_compile=False, use_qwen_emo=False)
            print("model loaded %.1fs (todo=%d)" % (time.time() - t0, len(todo)), flush=True)
            for r in todo:
                wav = os.path.join(voice_dir, r["id"] + ".wav")
                t1 = time.time()
                tts.infer(spk_audio_prompt=ref_audio, text=r["tts_text"], lang=args.lang,
                          output_path=wav, duration_factor=args.duration_factor, verbose=False)
                manifest[r["id"]] = key_of(r)
                write_json_atomic(manifest_path, manifest)
                print("tts ok %s %.1fs %s" % (r["id"], time.time() - t1, r["tts_text"]), flush=True)

    out = []
    for r in rows:
        wav = os.path.join(voice_dir, r["id"] + ".wav")
        norm = os.path.join(voice_dir, r["id"] + "_norm.wav")
        loudnorm_to_wav(wav, norm)
        dur = probe_dur(norm)
        chars = len(r["text"].replace(" ", ""))
        syl = r.get("syllables")
        if syl is None:
            syl, _notes = count_syllables(r["text"])
        out.append({"id": r["id"], "num": r["num"], "text": r["text"], "tts_text": r["tts_text"],
                    "chars": chars, "syllables": syl,
                    "wav": r["id"] + ".wav", "norm_wav": r["id"] + "_norm.wav", "dur_s": dur})
        print("%s %5.2fs %s" % (r["id"], dur, r["tts_text"]), flush=True)
    total = round(sum(x["dur_s"] for x in out), 2)
    res = {"ver": ver, "engine": ENGINE, "ref_audio": ref_audio, "lang": args.lang,
           "duration_factor": args.duration_factor, "loudnorm": LOUDNORM,
           "count": len(out), "total_dur_s": total, "sentences": out}
    write_json_atomic(os.path.join(voice_dir, "tts_实测_%s.json" % ver), res)
    print("TOTAL %.2fs  count=%d  avg=%.2fs" % (total, len(out), total / max(1, len(out))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
