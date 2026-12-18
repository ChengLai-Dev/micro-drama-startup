# -*- coding: utf-8 -*-
"""剧配置.py —— 通用脚本共用的剧信息解析（不写死剧名/集数/帧率/分辨率/源命名）。

原则：
  - 剧名 = 工作区目录名；集号/源文件名 = 扫描 原片\\ 实际文件得到；
  - fps/宽高/采样率 = 分析\\素材清单.json 或 ffprobe 实测；
  - 所有解析失败都明确报错，不静默回退 24/25fps 或 30 集之类的旧剧常量。

用法（其他脚本内）：
    from 剧配置 import (find_repo_root, resolve_drama_dir, drama_name,
                        discover_sources, load_profile, resolve_fps, load_account_config)
"""
import json
import os
import re
import statistics
import subprocess
import sys

VIDEO_EXTS = (".mp4", ".mov", ".mkv")

# ---------------------------------------------------------------------------
# 语速口径（单一事实源；2026-12-19 定版）
# 脚本（阶段5_TTS生成/裁剪、步骤8_机检关卡）与文档（AGENTS 规则 22/23、references/06）
# 都只引用这里的常量与 count_syllables，不再各自写死数字。
#
# 2026-12-19 用户定版：**用户本人是「观众跟不跟得上」的第一道关；不对创作内容设量化硬门。**
#   · 唯一保留的语速硬门＝发声速度（TTS 工艺：机器怎么念），区间 6.9–7.2，硬上限 7.2；
#   · 含停顿整体语速、逐句分布、句内停顿占比一律**只记录**（写进审核说明供用户判断），
#     不判 FAIL、不回改、不用于调 duration_factor——它们会反向约束创作（`/` 停顿标记数量、句长）；
#   · 计数口径＝送读音节数（测量正确性，不是创作约束）。
#
# 参考片实测依据（明细见 references/06 §9.1）：
#   发声速度（主对标 7718 词级复测，剔除 ≥0.15s 空隙）：7.03 / 7.11 / 7.07 字/秒
#   含停顿整体语速（5 部解说段级 ASR 时间）：6.45 / 6.83 / 6.86 / 6.93 / 7.07（合计 6.84）
#   逐段语速中位 6.45–7.06、p90 7.07–7.90
# ---------------------------------------------------------------------------
VOICED_MIN_CPS = 6.9           # 发声速度下沿（参考片 7.03–7.11，留约 2% 余量）
VOICED_MAX_CPS = 7.2           # 发声速度硬上限（超即 FAIL）
OVERALL_HARD_GATE = False      # 含停顿整体语速不做硬门（2026-12-19 用户定版）
OVERALL_MIN_CPS = 6.4          # 仅作记录参考区间（参考片 5 部最低 6.45）
OVERALL_MAX_CPS = 7.1          # 仅作记录参考区间（参考片 5 部最高 7.07）
SENTENCE_MEDIAN_MAX = 7.4      # 逐句发声速度中位（沿用 2026-12-18 原值）
SENTENCE_P90_MAX = 7.8         # 逐句发声速度 p90（沿用 2026-12-18 原值）
INNER_PAUSE_SHARE_WARN = 0.05  # 句内 ≥0.08s 停顿占 TTS 总时长超此值记 WARN（参考片主对标约 0.8%）

_CN_DIGITS = "零一二三四五六七八九"
_CN_UNITS = ["", "十", "百", "千"]
_CN_BIG = ["", "万", "亿", "兆"]
_NUM_TOKEN = re.compile(r"\d+(?:\.\d+)?%?")
_PINYIN_TAG = re.compile(r"<([^|<>]+)\|[A-Za-z0-9]+>")


def _int_to_cn(n):
    """非负整数 → 中文读法（只用于按音节计数）。"""
    if n == 0:
        return "零"
    digits = str(int(n))
    groups = []
    while digits:
        groups.append(digits[-4:])
        digits = digits[:-4]
    out = []
    need_zero = False
    for gi in range(len(groups) - 1, -1, -1):
        g = groups[gi]
        if int(g) == 0:
            if out:
                need_zero = True
            continue
        if out and (need_zero or g[0] == "0"):
            out.append("零")
        need_zero = False
        seg = ""
        zero_pending = False
        length = len(g)
        for i, ch in enumerate(g):
            d = int(ch)
            pos = length - 1 - i
            if d == 0:
                zero_pending = True
                continue
            if zero_pending and seg:
                seg += "零"
            zero_pending = False
            seg += _CN_DIGITS[d] + _CN_UNITS[pos]
        out.append(seg + _CN_BIG[gi])
    return "".join(out)


def _num_token_to_cn(tok):
    """数字串（可含小数/百分号）→ 中文读法。"""
    pct = tok.endswith("%")
    body = tok.rstrip("%")
    if "." in body:
        a, b = body.split(".", 1)
        s = _int_to_cn(int(a or "0")) + "点" + "".join(_CN_DIGITS[int(c)] for c in b)
    else:
        s = _int_to_cn(int(body))
    return ("百分之" + s) if pct else s


def count_syllables(text):
    """按送读音节数计「字数」——语速门唯一计数口径。

    - 汉字 1 音节；`<字|PINYIN>` 只留原字，计 1；
    - 数字串按中文读法计（1000→一千=2、20%→百分之二十=5、3.5→三点五=3）；
    - 空格、标点、符号不计；
    - 拉丁字母按 1 音节计并记 note（文案里本不该出现，出现要回改）。
    返回 (音节数, notes)。
    """
    notes = []
    s = _PINYIN_TAG.sub(lambda m: m.group(1), str(text))
    s = _NUM_TOKEN.sub(lambda m: _num_token_to_cn(m.group(0)), s)
    n = 0
    for ch in s:
        if "\u4e00" <= ch <= "\u9fff":
            n += 1
        elif ch.isalpha():
            n += 1
            notes.append("拉丁字母按1音节计：%s" % ch)
    return n, notes


def find_repo_root(start=None):
    """向上查找仓库根（含 tools\\GPU队列.py 与 AGENTS.md 的目录）。"""
    cur = os.path.abspath(start or os.path.dirname(os.path.abspath(__file__)))
    if os.path.isfile(cur):
        cur = os.path.dirname(cur)
    while True:
        if os.path.isfile(os.path.join(cur, "tools", "GPU队列.py")) and \
                os.path.isfile(os.path.join(cur, "AGENTS.md")):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    here = os.path.dirname(os.path.abspath(__file__))
    cand = os.path.dirname(here)
    if os.path.isfile(os.path.join(cand, "AGENTS.md")):
        return cand
    raise SystemExit("[剧配置] 找不到仓库根（需含 tools\\GPU队列.py 与 AGENTS.md）")


def _available_dramas(repo_root):
    wdir = os.path.join(repo_root, "工作区")
    if not os.path.isdir(wdir):
        return []
    return sorted(n for n in os.listdir(wdir) if os.path.isdir(os.path.join(wdir, n)))


def resolve_drama_dir(arg=None, script_file=None, repo_root=None):
    """按 参数 > 环境变量 DRAMA_DIR > 脚本所在工作区 > 当前目录 解析剧工作区。"""
    repo_root = repo_root or find_repo_root()
    candidates = []
    if arg:
        candidates.append(arg)
    env_dir = os.environ.get("DRAMA_DIR")
    if env_dir:
        candidates.append(env_dir)
    if script_file:
        sf = os.path.abspath(script_file)
        # 工作区\<剧>\script\xxx.py → 工作区\<剧>
        script_dir = os.path.dirname(sf)
        if os.path.basename(script_dir).lower() == "script":
            candidates.append(os.path.dirname(script_dir))
    cwd = os.getcwd()
    if os.path.isdir(os.path.join(cwd, "原片")):
        candidates.append(cwd)
    for c in candidates:
        if not c:
            continue
        for cand in (c, os.path.join(cwd, c), os.path.join(repo_root, c),
                     os.path.join(repo_root, "工作区", c)):
            cand = os.path.abspath(cand)
            if os.path.isdir(cand) and (os.path.isdir(os.path.join(cand, "原片")) or
                                        os.path.basename(os.path.dirname(cand)) == "工作区"):
                return cand
    avail = _available_dramas(repo_root)
    raise SystemExit(
        "[剧配置] 无法确定剧工作区：请传 --drama-dir 或设置环境变量 DRAMA_DIR。\n"
        "  可用工作区（%s\\工作区）：%s" % (repo_root, "、".join(avail) or "（无）"))


def drama_name(drama_dir):
    return os.path.basename(os.path.normpath(os.path.abspath(drama_dir)))


# 源文件命名候选（顺序：中文集名优先；未匹配再问显式 pattern）
def pattern_to_regex(pattern):
    """把 '第{ep}集.mp4' / 'ep{ep:02d}.mp4' / 'ep{ep:03d}.mp4' 等转成捕获集号的正则（0Nd 同时限定数字宽度）。"""
    pat = re.escape(pattern)
    rx_tok = re.compile(r"\\\{ep(?::0?(\d+)d)?\\\}")
    pat = rx_tok.sub(lambda m: r"(\d{%s})" % m.group(1) if m.group(1) else r"(\d+)", pat)
    return re.compile("^" + pat + "$", re.I)


def pattern_glob(pattern):
    """把源命名模板（{ep} / {ep:02d} / {ep:03d} 等）转成 glob 通配符串。"""
    return re.sub(r"\{ep(?::0?\d+d)?\}", "*", pattern)


def _ep_pad(prefix_num, digits):
    """由单集文件名（前缀+数字）推断补零宽度：有前导零或固定宽度才补零，否则 0=不补。"""
    if prefix_num.startswith("0") and len(prefix_num) > 1:
        return len(prefix_num)
    return 0


def _fmt_pattern(base, ext, pad):
    if pad:
        return "%s{ep:0%dd}%s" % (base, pad, ext)
    return "%s{ep}%s" % (base, ext)


def discover_sources(drama_dir, pattern=None):
    """扫描 原片\\ 返回 {sources: {ep:int -> path}, pattern, episodes}。
    源命名支持 第N集 / 第0N集 / 第00N集 / epN / ep0N / ep00N（保留原补零宽度为 {ep:0Nd}）。"""
    src_dir = os.path.join(drama_dir, "原片")
    if not os.path.isdir(src_dir):
        raise SystemExit("[剧配置] 找不到原片目录: %s" % src_dir)
    names = sorted(n for n in os.listdir(src_dir) if os.path.splitext(n)[1].lower() in VIDEO_EXTS)
    if pattern:
        rx = pattern_to_regex(pattern)
        hits = [(int(m.group(1)), n) for n in names for m in [rx.match(n)] if m]
        if hits:
            hits.sort()
            return {
                "sources": {ep: os.path.join(src_dir, n) for ep, n in hits},
                "pattern": pattern,
                "episodes": sorted(ep for ep, _ in hits),
            }
    rx_list = [
        (re.compile(r"^第0*(\d+)集\.(mp4|mov|mkv)$", re.I), "zh"),
        (re.compile(r"^ep0*(\d+)\.(mp4|mov|mkv)$", re.I), "ep"),
    ]
    for rx, kind in rx_list:
        hits = []
        for n in names:
            m = rx.match(n)
            if m:
                hits.append((int(m.group(1)), n, m.group(2).lower()))
        if not hits:
            continue
        hits.sort()
        ext = hits[0][2]
        first_name = hits[0][1]
        low_ep = hits[0][0]
        num_part = re.match(r"^第0*(\d+)集" if kind == "zh" else r"^ep0*(\d+)", first_name, re.I)
        # 取最小集号的原文件名判断补零宽度（ep001 -> 3; 第01集 -> 2）
        raw_num = None
        for ep, nm, _ in hits:
            m2 = re.match(r"^第(\d+)集" if kind == "zh" else r"^ep(\d+)", nm, re.I)
            if m2 and ep == low_ep:
                raw_num = m2.group(1)
                break
        pad = _ep_pad(raw_num or "1", len(raw_num or "1"))
        if kind == "zh":
            pat = _fmt_pattern("第", "集.%s" % ext, pad)
        else:
            pat = _fmt_pattern("ep", ".%s" % ext, pad)
        return {
            "sources": {ep: os.path.join(src_dir, n) for ep, n, _ in hits},
            "pattern": pat,
            "episodes": sorted(ep for ep, _, _ in hits),
        }
    raise SystemExit(
        "[剧配置] 原片目录里没匹配到剧集文件（支持 第N集.mp4 / epNN.mp4 等，或用 --source-pattern 指定）: %s"
        % src_dir)


def resolve_source_path(source_dir, pattern, ep):
    """按源命名模板定位某集真实文件。

    先用与 pattern 等价的正则扫描目录（保留真实补零宽度，第01集/ep001 都能命中），
    找不到再退回 `pattern.format(ep=ep)`；都没有就报错——不允许返回不存在的路径让下游静默跳过。
    """
    if not os.path.isdir(source_dir):
        raise SystemExit("[剧配置] 源目录不存在: %s" % source_dir)
    rx = pattern_to_regex(pattern)
    if rx.groups:
        for n in sorted(os.listdir(source_dir)):
            m = rx.match(n)
            if m and int(m.group(1)) == int(ep):
                return os.path.join(source_dir, n)
    cand = os.path.join(source_dir, pattern.format(ep=ep))
    if os.path.isfile(cand):
        return cand
    raise SystemExit("[剧配置] 源目录里找不到第 %s 集（pattern=%s）: %s" % (ep, pattern, source_dir))


def _parse_fps(s):
    if not s:
        return 0.0
    if "/" in str(s):
        a, b = str(s).split("/", 1)
        try:
            return float(a) / float(b) if float(b) else 0.0
        except ValueError:
            return 0.0
    try:
        return float(s)
    except ValueError:
        return 0.0


def probe_video(path):
    """ffprobe 探测单个视频：尺寸/fps/帧数/时长/音频采样率。"""
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
        capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise RuntimeError("ffprobe failed: %s\n%s" % (path, (r.stderr or "")[:400]))
    info = json.loads(r.stdout)
    streams = info.get("streams", [])
    v = next((x for x in streams if x.get("codec_type") == "video"), None)
    a = next((x for x in streams if x.get("codec_type") == "audio"), None)
    if v is None:
        raise RuntimeError("no video stream: " + path)
    fps = _parse_fps(v.get("r_frame_rate")) or _parse_fps(v.get("avg_frame_rate"))
    dur = float(info.get("format", {}).get("duration") or v.get("duration") or 0.0)
    nb = int(v.get("nb_frames") or 0)
    if nb <= 0 and dur > 0 and fps > 0:
        nb = int(round(dur * fps))
    return {
        "path": os.path.abspath(path),
        "width": int(v.get("width") or 0),
        "height": int(v.get("height") or 0),
        "fps": round(fps, 4),
        "fps_str": v.get("r_frame_rate") or (("%.6f" % fps).rstrip("0").rstrip(".") + "/1" if fps else "0/1"),
        "nb_frames": nb,
        "duration": round(dur, 3),
        "vcodec": v.get("codec_name"),
        "acodec": a.get("codec_name") if a else None,
        "sample_rate": int(a.get("sample_rate") or 0) if a else 0,
        "channels": int(a.get("channels") or 0) if a else 0,
        "has_audio": a is not None,
        "bitrate": int(info.get("format", {}).get("bit_rate") or 0),
        "has_subtitle_track": any(x.get("codec_type") == "subtitle" for x in streams),
    }


def load_manifest(drama_dir):
    p = os.path.join(drama_dir, "分析", "素材清单.json")
    if not os.path.isfile(p):
        return None
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def load_shot_table(drama_dir):
    p = os.path.join(drama_dir, "索引", "镜头表.json")
    if not os.path.isfile(p):
        return None
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def load_profile(drama_dir, probe_missing=True, source_pattern=None):
    """返回剧规格：drama/episodes/sources/pattern/width/height/fps/sample_rate/ep_info。"""
    drama_dir = os.path.abspath(drama_dir)
    if not os.path.isdir(drama_dir):
        raise SystemExit("[剧配置] 剧工作区不存在: %s" % drama_dir)
    name = drama_name(drama_dir)
    manifest = load_manifest(drama_dir)
    cfg_pattern = None
    dcfg = os.path.join(drama_dir, "分析", "去字幕配置.json")
    if os.path.isfile(dcfg):
        try:
            cfg_pattern = json.load(open(dcfg, encoding="utf-8")).get("source_pattern")
        except (OSError, ValueError):
            cfg_pattern = None
    pat = source_pattern or (manifest or {}).get("source_pattern") or cfg_pattern
    try:
        disc = discover_sources(drama_dir, pat)
    except SystemExit:
        if not manifest or not manifest.get("episodes"):
            raise
        disc = {"sources": {}, "pattern": pat or "第{ep}集.mp4",
                "episodes": sorted(int(e["ep"]) for e in manifest["episodes"])}
    ep_info = {}
    for e in (manifest or {}).get("episodes", []):
        try:
            ep = int(e["ep"])
        except (KeyError, TypeError, ValueError):
            continue
        ep_info[ep] = {
            "width": int(e.get("width") or 0),
            "height": int(e.get("height") or 0),
            "fps": float(e.get("fps") or 0.0),
            "frame_count": int(e.get("nb_frames") or 0),
            "sample_rate": int(e.get("sample_rate") or 0),
            "path": e.get("path") or disc["sources"].get(ep),
        }
    # 镜头表含 total_frames / fps，可覆盖/补全
    st = load_shot_table(drama_dir) or {}
    for k, v in st.items():
        m = re.match(r"^ep0?(\d+)$", str(k), re.I)
        if not m or not isinstance(v, dict):
            continue
        ep = int(m.group(1))
        info = ep_info.setdefault(ep, {})
        if v.get("total_frames"):
            info["frame_count"] = int(v["total_frames"])
        if v.get("fps"):
            info["fps"] = float(v["fps"])
    # 缺规格的集用 ffprobe 补
    for ep in disc["episodes"]:
        info = ep_info.setdefault(ep, {})
        info.setdefault("path", disc["sources"].get(ep))
        if probe_missing and (not info.get("fps") or not info.get("width") or not info.get("height")):
            path = disc["sources"].get(ep) or info.get("path")
            if path and os.path.isfile(path):
                pr = probe_video(path)
                info.update({k: pr[k] for k in ("width", "height", "fps", "nb_frames", "duration", "sample_rate")})
                info["frame_count"] = info.get("frame_count") or pr["nb_frames"]

    def majority(key, eps=None):
        vals = [float(ep_info[e][key]) for e in (eps or ep_info) if ep_info.get(e, {}).get(key)]
        if not vals:
            return None
        vals.sort()
        return vals[len(vals) // 2]

    episodes = sorted(set(disc["episodes"]) | set(ep_info.keys()))
    if not episodes:
        raise SystemExit("[剧配置] 找不到任何剧集（原片\\ 与 素材清单.json 都为空）: %s" % drama_dir)
    fps = majority("fps", disc["episodes"]) or majority("fps")
    width = int(majority("width") or 0)
    height = int(majority("height") or 0)
    if width and height:
        width = int(round(width))
        height = int(round(height))
    sr = int(majority("sample_rate") or 0)
    return {
        "drama": name,
        "drama_dir": drama_dir,
        "episodes": episodes,
        "sources": disc["sources"],
        "source_pattern": disc["pattern"],
        "width": width,
        "height": height,
        "fps": float(fps) if fps else None,
        "sample_rate": sr or None,
        "ep_info": ep_info,
    }


def resolve_fps(explicit=None, edl=None, shot_table=None, video_path=None, profile=None,
                required=True, default=None):
    """fps 解析顺序：显式参数 > EDL.fps > 镜头表各集 fps > 原片/profile > 视频探测。"""
    if explicit:
        return float(explicit)
    if isinstance(edl, dict) and edl.get("fps"):
        return float(edl["fps"])
    if isinstance(shot_table, dict):
        vals = []
        for v in shot_table.values():
            if isinstance(v, dict) and v.get("fps"):
                try:
                    vals.append(float(v["fps"]))
                except (TypeError, ValueError):
                    pass
        if vals:
            vals.sort()
            return vals[len(vals) // 2]
    if isinstance(profile, dict) and profile.get("fps"):
        return float(profile["fps"])
    if video_path and os.path.isfile(video_path):
        fps = probe_video(video_path).get("fps")
        if fps:
            return float(fps)
    if required:
        raise SystemExit("[剧配置] 无法确定帧率 fps：请显式传 fps，或提供含 fps 的 EDL/镜头表/剧配置/视频")
    return default


def load_o_expected(drama_dir, edl, cfg_rel=None):
    """O 段期望口播原文：优先 O台词原文.json（或 cfg_rel 指定），其次 EDL expect_text；
    无显式预期文本时在 EDL.text 与 reference_text 间选择：
      - EDL.text 明显是定帧说明（含 入点/出口/预卷/字幕亮/字幕落 等）且 reference_text 存在 → 用 reference_text；
      - 否则用 EDL.text（月薪旧格式 text 即台词，reference_text 只是摘要）；
      - 两者都没有时用 reference_text。
    """
    cands = []
    if cfg_rel:
        cands.append(cfg_rel if os.path.isabs(cfg_rel) else os.path.join(drama_dir, cfg_rel))
    cands.append(os.path.join(drama_dir, "中间产物", "O台词原文.json"))
    for p in cands:
        if p and os.path.isfile(p):
            try:
                d = json.load(open(p, encoding="utf-8"))
            except (OSError, ValueError):
                continue
            texts = d.get("texts", d) if isinstance(d, dict) else {}
            if isinstance(texts, dict) and texts:
                return {str(k): str(v) for k, v in texts.items()}
    out = {}
    note_rx = re.compile(r"(入点|出口|预卷|字幕亮|字幕落|镜头边界|静音窗|声落|气口)")
    for s in edl.get("segments", []):
        if s.get("type") != "O":
            continue
        exp = s.get("expect_text")
        if exp:
            out[s["id"]] = exp
            continue
        txt = s.get("text", "") or ""
        ref = s.get("reference_text", "") or ""
        if ref and (note_rx.search(txt) or (len(txt) > len(ref) * 3 and not txt.startswith(ref[:2]))):
            out[s["id"]] = ref
        else:
            out[s["id"]] = txt or ref
    return out


def resolve_drama_path(drama_dir, p):
    """输入路径解析（防跨剧串读）：绝对路径原样；
    相对路径：cwd 在 drama_dir 内或首段为 工作区（且 cwd 下存在）→ cwd 路径；
    否则优先 drama_dir 下路径，再退回 cwd（存在时），最后 drama_dir 候选（供报错用）。"""
    if p is None:
        return None
    p = str(p)
    if os.path.isabs(p):
        return os.path.abspath(p)
    cwd = os.getcwd()
    drama_abs = os.path.abspath(drama_dir)
    cwd_in_drama = False
    try:
        cwd_in_drama = os.path.commonpath([os.path.abspath(cwd), drama_abs]) == drama_abs
    except ValueError:
        cwd_in_drama = False
    parts = re.split(r"[\\/]+", p)
    cand_cwd = os.path.abspath(os.path.join(cwd, p))
    cand_drama = os.path.abspath(os.path.join(drama_abs, p))
    if (cwd_in_drama or (parts and parts[0] == "工作区")) and os.path.exists(cand_cwd):
        return cand_cwd
    if os.path.exists(cand_drama):
        return cand_drama
    if os.path.exists(cand_cwd):
        return cand_cwd
    return cand_drama


def resolve_cli_out(drama_dir, p, default_dir):
    """输出路径解析：绝对原样；相对路径含目录 → 相对 drama_dir（若首段是 工作区 则相对 cwd）；纯文件名 → default_dir。"""
    if p is None:
        return None
    if os.path.isabs(str(p)):
        return os.path.abspath(str(p))
    p = str(p)
    parts = re.split(r"[\\/]+", p)
    if parts and parts[0] == "工作区":
        return os.path.abspath(p)
    if len(parts) > 1 and os.path.dirname(p):
        return os.path.abspath(os.path.join(drama_dir, p))
    return os.path.abspath(os.path.join(default_dir, p))


def next_versioned_path(dir_path, prefix, suffix=".mp4", start=1):
    """在 dir_path 下按 prefix_V{N}.suffix 找下一个未占用版本路径（两位数以上版本按整数比较）。"""
    os.makedirs(dir_path, exist_ok=True)
    rx = re.compile(r"^%sV(\d+)%s$" % (re.escape(prefix), re.escape(suffix)))
    mx = start - 1
    for n in os.listdir(dir_path):
        m = rx.match(n)
        if m:
            mx = max(mx, int(m.group(1)))
    return os.path.join(dir_path, "%sV%d%s" % (prefix, mx + 1, suffix))


def latest_versioned_master(drama_dir, prefix="发布版_去字幕_视频_", suffix=".mp4"):
    """在 中间产物\\ 下取 发布版_去字幕_视频_V{N}.mp4/N 最大者；无版本号文件时取不带补丁后缀的最新。"""
    mdir = os.path.join(drama_dir, "中间产物")
    if not os.path.isdir(mdir):
        return None
    rx = re.compile(r"^%sV(\d+)%s$" % (re.escape(prefix), re.escape(suffix)))
    best, best_n = None, -1
    for n in os.listdir(mdir):
        m = rx.match(n)
        if m and int(m.group(1)) > best_n:
            best, best_n = os.path.join(mdir, n), int(m.group(1))
    if best:
        return best
    # 旧无版本命名：排除 before_patch/prepatch/bak 等
    plain = os.path.join(mdir, (prefix[:-1] if prefix.endswith("_") else prefix) + suffix)
    if os.path.isfile(plain):
        return plain
    others = [os.path.join(mdir, n) for n in os.listdir(mdir)
              if n.startswith(prefix[:-1]) and n.endswith(suffix) and not any(
                  k in n for k in ("before", "prepatch", "patch", "bak", "_old"))]
    if others:
        others.sort(key=os.path.getmtime)
        return others[-1]
    return None


def load_account_config(repo_root=None):
    """读取仓库根 账号配置.json（缺文件返回 {}）。"""
    repo_root = repo_root or find_repo_root()
    p = os.path.join(repo_root, "账号配置.json")
    if not os.path.isfile(p):
        return {}
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        raise SystemExit("[剧配置] 账号配置读取失败 %s: %s" % (p, e))


def account_path(cfg, key, repo_root=None):
    """把账号配置里的相对路径转成仓库根绝对路径；绝对路径/空值原样返回。"""
    repo_root = repo_root or find_repo_root()
    v = (cfg or {}).get(key)
    if not v:
        return None
    v = os.path.expanduser(str(v))
    return v if os.path.isabs(v) else os.path.join(repo_root, v)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--selftest":
        # 基础逻辑自检（不依赖具体剧）
        assert _parse_fps("24/1") == 24.0 and _parse_fps("30000/1001") > 29.9
        rx = pattern_to_regex("第{ep}集.mp4")
        assert rx.match("第12集.mp4") and rx.match("第7集.mp4")
        rx2 = pattern_to_regex("ep{ep:02d}.mp4")
        assert rx2.match("ep05.mp4")
        rx3 = pattern_to_regex("ep{ep:03d}.mp4")
        assert rx3.match("ep005.mp4") and not rx3.match("ep05.mp4")
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            os.makedirs(os.path.join(td, "原片"))
            for nm in ("ep001.mp4", "ep002.mp4", "ep010.mp4"):
                open(os.path.join(td, "原片", nm), "wb").close()
            disc = discover_sources(td)
            assert disc["pattern"] == "ep{ep:03d}.mp4", disc["pattern"]
            assert disc["episodes"] == [1, 2, 10], disc["episodes"]
        # 语速计数口径（按送读音节，不是 len(text)）
        assert count_syllables("南半球50个海岛 全种上了大白菜")[0] == 15
        assert count_syllables("还建了80个大冷库")[0] == 9
        assert count_syllables("花了1000万买下")[0] == 7      # 一千(2)+万(1)+花了买下(4)；len 口径会算成 9
        assert count_syllables("利润20%")[0] == 7             # 百分之二十(5)+利润(2)；len 口径会算成 5
        assert count_syllables("涨了3.5倍")[0] == 6           # 三点五(3)
        assert count_syllables("全<种|ZHONG4>上了大白菜")[0] == 7  # 标音只计原字
        assert count_syllables("100000000")[0] == 2           # 一亿
        assert count_syllables("1010")[0] == 5 and count_syllables("1200")[0] == 4
        assert VOICED_MIN_CPS < VOICED_MAX_CPS and OVERALL_MIN_CPS < OVERALL_MAX_CPS
        print("SELFTEST 剧配置 PASS")
        sys.exit(0)
    print(__doc__)
