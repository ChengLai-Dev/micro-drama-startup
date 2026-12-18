# -*- coding: utf-8 -*-
# 阶段7 全帧机检关卡（通用：读 EDL + 剧规格 + 分析\质检配置.json qc 段 + 中间产物\O台词原文.json/EDL reference_text）
# 用法: python 步骤8_机检关卡.py --drama-dir 工作区\<剧名> --video 成片\审核片_V*.mp4 --ver V3 [--tts-ver V1]
# 覆盖: 规格/帧率、帧账、N段长（n_tts_min_extra_s 可配）、字幕宽度实测、O三证/余量（兼容新旧 audit 字段）、
#       接点±12帧tile、接点闪白扫描、头尾像素、连切/短镜/闪切（调用 工具_连切与短镜检查.py）、N静音窗、响度差、
#       语速与停顿硬判（按 qc.enable_speech_speed_check 开关）、分段转写（GPU 强制）。
import argparse
import glob
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import wave
from difflib import SequenceMatcher

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
_TOOLS = os.path.join(REPO_ROOT, "tools")
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)
from 通用GPU工具模板 import load_whisper_gpu  # noqa: E402
from 剧配置 import (resolve_drama_dir, load_profile, find_repo_root, probe_video,
                    resolve_drama_path, resolve_cli_out, resolve_fps, resolve_source_path,
                    count_syllables,
                    VOICED_MIN_CPS, VOICED_MAX_CPS, OVERALL_MIN_CPS, OVERALL_MAX_CPS,
                    OVERALL_HARD_GATE, SENTENCE_MEDIAN_MAX, SENTENCE_P90_MAX,
                    INNER_PAUSE_SHARE_WARN,
                    load_o_expected as _jc_load_o_expected)  # noqa: E402

try:
    REPO_ROOT = find_repo_root()
except SystemExit:
    pass

FONT_CANDIDATES = [r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\msyh.ttc",
                   "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
                   "/System/Library/Fonts/PingFang.ttc"]
WHISPER_MODEL = os.environ.get("WHISPER_MODEL_PATH") or os.environ.get("WHISPER_MODEL") or \
    r"D:\Users\Administrator\AppData\Local\VideoCaptioner\AppData\models\faster-whisper-medium"

QC_DEFAULTS = {
    "n_tts_min_extra_s": 0.12,
    "o_prep_min_frames": 7,
    "o_prep_warn_frames": 8,
    "o_margin_min_frames": 15,
    "compare_top_frac": 0.552,
    "flash_luma": 190.0,
    "max_width": 952.0,
    "font_px": 75,
    "tts_lead_s": 0.05,
    "silence_head_guard_s": 0.04,
    "silence_tail_guard_s": 0.01,
    # 注：o_prep_min_frames / o_margin_min_frames 为帧数阈值（按本剧 fps 写入配置；如 24fps 的 0.3s≈7 帧、15 帧余量）
    "enable_speech_speed_check": True,
    "enable_cut_short_check": True,
}

T2S_PAIRS = ('兩两 還还 錢钱 為为 說说 當当 場场 騷骚 擾扰 罵骂 開开 錄录 實实 節节 嚴严 錯错 誤误 對对 過过 這这 個个 們们 嗎吗 麼么 沒没 來来 時时 會会 樣样 裡里 後后 進进 員员 經经 與与 給给 讓让 從从 問问 題题 關关 於于 點点 無无 愛爱 見见 現现 際际 萬万 億亿 塊块 張张 號号 碼码 掃扫 單单 買买 賣卖 帳账 記记 據据 證证 頭头 親亲 質质 長长 門门 陰阴 陽阳 響响 應应 該该 發現 發現 計劃 計畫 廣广 東东 車车 馬马 鳥鸟 魚鱼 龍龙 鳳凤 醫医 藥药 學学 國国 際际 權权 義义 務务 華华 麗丽 豔艳 廠厂 樓楼 電电 視视 話话 機机 網网 絡络 線线 總总 結结 論论 語语 讀读 寫写 書书 畫画 圖图 樣样 種种 麼么 為为 著着 隻只 雙双 邊边 遠远 進进 運运 動动 員员 賽赛 勝胜 負负 擊击 殺杀 傷伤 護护 衛卫 隊队 軍军 戰战 爭争 氣气 勢势 聲声 響响 樂乐 歡欢 樂乐 淚泪 濕湿 燈灯 煙烟 霧雾 雲云 風风 雨雨 電电 閃闪 驚惊 嚇吓 騙骗 謊谎 認认 錯错 罰罚 獎奖 勵励 賺赚 虧亏 賠赔 償偿 債债 貸贷 銀银 帳账 單单 價价 錢钱 貴贵 便宜 賤贱 貧贫 窮穷 富富 職职 場场 業业 績绩 優优 劣劣 強强 弱弱 競竞 聘聘 錄录 取取 資资 歷历 歷历 經经 驗验 專专 業业 態态 願愿 意意 決决 定定 選选 擇择 繼继 續续 準准 備备 開开 始始 結结 束束 離离 開开 回回 來来 去去 這这 那那 哪哪 誰谁 什什 麼么 怎怎 樣样 為为 什什 麼么 因因 為为 所所 以以 但但 是是 可可 是是 不不 過过 卻却 還还 沒没 有有 已已 經经 曾曾 經经 正正 在在 剛剛 才才 就就 要要 會会 能能 可可以 ').split()
EXTRA_T2S = ('廢废 揮挥 還还 麼么 說说 這这 個个 們们 嗎吗 來来 時时 會会 後后 進进 給给 讓让 從从 問问 題题 關关 於于 點点 無无 愛爱 見见 現现 際际 萬万 億亿 塊块 張张 號号 碼码 掃扫 單单 買买 賣卖 帳账 記记 據据 證证 頭头 親亲 質质 長长 門门 陰阴 陽阳 響响 應应 該该 東东 車车 馬马 鳥鸟 魚鱼 龍龙 鳳凤 醫医 藥药 學学 國国 權权 義义 務务 華华 麗丽 廠厂 樓楼 電电 視视 話话 機机 網网 絡络 線线 總总 結结 論论 語语 讀读 寫写 書书 畫画 圖图 樣样 種种 著着 隻只 雙双 邊边 遠远 運运 動动 勝胜 負负 擊击 殺杀 傷伤 護护 衛卫 隊队 軍军 戰战 爭争 氣气 勢势 聲声 樂乐 歡欢 淚泪 濕湿 燈灯 煙烟 霧雾 雲云 風风 閃闪 驚惊 嚇吓 騙骗 謊谎 認认 錯错 罰罚 獎奖 勵励 賺赚 虧亏 賠赔 償偿 債债 銀银 價价 錢钱 貴贵 賤贱 貧贫 窮穷 稱称 種种 擋挡 攔拦 撐撑 撿捡 拋抛 摟搂 撲扑 摁摁 擰拧 掙挣').split()
_ALL_T2S = [p for p in (list(T2S_PAIRS) + EXTRA_T2S) if len(p) >= 2]
_T2S_FROM = "".join(p[0] for p in _ALL_T2S)
_T2S_TO = "".join(p[1] for p in _ALL_T2S)


def norm_text(s):
    s = (s or "").translate(str.maketrans(_T2S_FROM, _T2S_TO)).lower()
    return re.sub(r"[^\w\u4e00-\u9fff]", "", s)


def rms_db(x):
    if len(x) == 0:
        return -100.0
    x = x.astype(np.float32)
    r = float(np.sqrt(np.mean(x * x)))
    if r < 1e-9:
        return -100.0
    return round(20.0 * math.log10(r), 2)


def rms_db_i16(x):
    if len(x) == 0:
        return -100.0
    return rms_db(x.astype(np.float32) / 32768.0)


def parse_ass(path):
    ev = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.startswith("Dialogue:"):
                continue
            p = line.rstrip("\n").split(",", 9)
            if len(p) < 10:
                continue
            ev.append({"start": parse_tc(p[1]), "end": parse_tc(p[2]), "text": p[9]})
    return ev


def parse_tc(s):
    h, m, rest = s.split(":")
    return int(h) * 3600 + int(m) * 60 + float(rest)


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise RuntimeError("ffprobe fail: " + (r.stderr or "")[:300])
    return json.loads(r.stdout)


def load_config(drama_dir):
    """返回 (合并后的 qc 配置, 该剧配置文件里显式给出的键集合)。"""
    qcfg = dict(QC_DEFAULTS)
    provided = set()
    p = os.path.join(drama_dir, "分析", "质检配置.json")
    if os.path.isfile(p):
        try:
            j = json.load(open(p, encoding="utf-8"))
            for k, v in (j.get("qc") or {}).items():
                if not str(k).startswith("_"):
                    qcfg[k] = v
                    provided.add(k)
        except (OSError, ValueError) as e:
            raise SystemExit("[机检] 质检配置读取失败 %s: %s" % (p, e))
    return qcfg, provided


def load_o_expected(drama_dir, edl, qcfg=None):
    """复用 剧配置.load_o_expected（O台词原文.json 优先；无文件时按 expect_text/EDL 文本语义回退）。"""
    return _jc_load_o_expected(drama_dir, edl, (qcfg or {}).get("o_expected_file") or None)


def find_font(drama_dir):
    p = os.path.join(drama_dir, "字体", "msyhbd.ttc")
    if os.path.isfile(p):
        return p
    for c in FONT_CANDIDATES:
        if os.path.isfile(c):
            return c
    raise SystemExit("[机检] 找不到字体（字体\\msyhbd.ttc 或系统候选）")


def decode_output_frames(video, nb, join_frames, SW, SH):
    win_map = {}
    for j, f in enumerate(join_frames):
        for k in range(max(0, f - 12), min(nb, f + 13)):
            win_map.setdefault(k, []).append(j)
    join_buf = [dict() for _ in join_frames]
    lumas = np.zeros(nb, dtype=np.float32)
    cmd = ["ffmpeg", "-v", "error", "-i", video, "-vf", "scale=%d:%d" % (SW, SH), "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    fsz = SW * SH * 3
    i = 0
    while i < nb:
        buf = proc.stdout.read(fsz)
        if len(buf) < fsz:
            break
        arr = np.frombuffer(buf, dtype=np.uint8).reshape(SH, SW, 3)
        lumas[i] = float((0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]).mean())
        if i in win_map:
            for j in win_map[i]:
                join_buf[j][i] = arr.copy()
        i += 1
    proc.stdout.close()
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError("decode output frames failed rc=%s" % rc)
    return lumas, join_buf, i


def save_join_tiles(join_frames, join_buf, join_info, tiles_dir, font_path, SW, SH, FPS):
    os.makedirs(tiles_dir, exist_ok=True)
    font = ImageFont.truetype(font_path, 18)
    cols, rows = 5, 5
    paths = []
    for j, f in enumerate(join_frames):
        frames = join_buf[j]
        idxs = sorted(frames.keys())
        sheet = Image.new("RGB", (cols * SW, rows * (SH + 24)), (235, 232, 228))
        d = ImageDraw.Draw(sheet)
        for pos, idx in enumerate(idxs):
            im = Image.fromarray(frames[idx])
            x, y = (pos % cols) * SW, (pos // cols) * (SH + 24)
            sheet.paste(im, (x, y))
            label = "f%05d %.2fs%s" % (idx, idx / FPS, " JOIN" if idx == f else "")
            d.text((x + 4, y + SH + 2), label, font=font, fill=(200, 0, 0) if idx == f else (10, 10, 10))
        path = os.path.join(tiles_dir, "join_%02d_%s_f%05d.jpg" % (j + 1, join_info[j].replace("/", "_"), f))
        sheet.save(path, quality=82)
        paths.append(path)
    return paths


def transcribe(model, audio):
    segs, _ = model.transcribe(audio.astype(np.float32), language="zh", beam_size=5,
                               condition_on_previous_text=False, vad_filter=False)
    return "".join(s.text for s in segs).strip()


def decode_wav16(path):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                       capture_output=True)
    if r.returncode != 0:
        raise RuntimeError("decode wav16 fail: " + path)
    return np.frombuffer(r.stdout, dtype=np.int16).copy()


def decode_src16(profile, ep, s_frame, e_frame, FPS):
    src = profile["sources"].get(ep) or resolve_source_path(
        os.path.join(profile["drama_dir"], "原片"), profile["source_pattern"], ep)
    cmd = ["ffmpeg", "-v", "error", "-ss", "%.4f" % (s_frame / FPS), "-t", "%.4f" % ((e_frame - s_frame) / FPS),
           "-i", src, "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        raise RuntimeError("decode src audio fail ep%d" % ep)
    return np.frombuffer(r.stdout, dtype=np.int16).copy()


def _rel(p, base):
    try:
        return os.path.relpath(p, base)
    except ValueError:
        return os.path.abspath(p)


def _first_val(d, keys, default=None):
    for k in keys:
        if isinstance(d, dict) and d.get(k) is not None:
            return d[k]
    return default


def main(argv=None):
    ap = argparse.ArgumentParser(description="阶段7 全帧机检关卡（通用：EDL+剧规格+质检配置）")
    ap.add_argument("--drama-dir", default=None, help="剧工作区（默认 DRAMA_DIR / 当前剧）")
    ap.add_argument("--video", default=None,
                    help="成片 mp4（默认在 成片\\审核片_V*.mp4 / 看片版_V*.mp4 里按 EDL 帧数匹配取版本最大者；"
                         "没有帧数一致的候选就报错，不自动拿旧片）")
    ap.add_argument("--edl", default=None)
    ap.add_argument("--ver", default=None, help="版本标签（默认从被检成片文件名 _V<N> 推断，再退回最新 tts 版本）")
    ap.add_argument("--tts-ver", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--tiles", default=None)
    ap.add_argument("--whisper-model", default=None)
    args = ap.parse_args(argv)
    drama_dir = resolve_drama_dir(args.drama_dir, script_file=__file__, repo_root=REPO_ROOT)
    profile = load_profile(drama_dir)
    qcfg, qc_provided = load_config(drama_dir)
    # 字幕字号以本剧 ASS样式.json review 段为准确认（避免 qc.font_px 与样式配置漂移）
    style_review = {}
    asp = os.path.join(drama_dir, "分析", "ASS样式.json")
    if os.path.isfile(asp):
        try:
            style_review = json.load(open(asp, encoding="utf-8")).get("review") or {}
        except (OSError, ValueError):
            style_review = {}
    if style_review.get("font_px"):
        qcfg["font_px"] = int(style_review["font_px"])
    # 字幕宽度门：以该剧 质检配置 qc.max_width 为准；只有 qc 没显式给时才回退 ASS样式 review.max_w
    max_width_source = "QC_DEFAULTS"
    if "max_width" in qc_provided:
        max_width_source = "分析\\质检配置.json qc.max_width"
    elif style_review.get("max_w"):
        qcfg["max_width"] = float(style_review["max_w"])
        max_width_source = "分析\\ASS样式.json review.max_w（qc 未显式给 max_width）"
    # TTS 版本候选（--ver 显式时优先）
    tts_versions = []
    vdir = os.path.join(drama_dir, "解说配音")
    if os.path.isdir(vdir):
        for n in os.listdir(vdir):
            m = re.match(r"^tts_裁剪_V(\d+)\.json$", n)
            if m:
                tts_versions.append((int(m.group(1)), "V%s" % m.group(1)))
    latest_tts_ver = max(tts_versions)[1] if tts_versions else "V1"
    tmp_dir = os.path.join(tempfile.gettempdir(), "drama_qc", profile["drama"])
    os.makedirs(tmp_dir, exist_ok=True)
    edl_path = resolve_drama_path(drama_dir, args.edl) if args.edl else os.path.join(drama_dir, "中间产物", "EDL_决策.json")
    if not os.path.isfile(edl_path):
        raise SystemExit("[机检] EDL 不存在: %s" % edl_path)
    edl = json.load(open(edl_path, encoding="utf-8"))
    segs = edl["segments"]
    total_frames = int(edl["total_frames"])
    FPS = resolve_fps(edl=edl, profile=profile)
    W, H = int(profile["width"] or 0), int(profile["height"] or 0)
    if W <= 0 or H <= 0:
        raise SystemExit("[机检] 剧规格宽高未知（%dx%d）：补 分析\\素材清单.json 或确认原片可 ffprobe" % (W, H))
    SW = 270
    SH = max(1, int(round(SW * H / float(W))))
    # 选片：--video 显式优先；否则在 成片\ 审核片_V*.mp4 / 看片版_V*.mp4 里按 EDL 帧数匹配取版本最大者
    # （不再无条件取版本号最大者——那会检到与当前 EDL 不同版的旧片）
    cdir = os.path.join(drama_dir, "成片")
    cands = []
    if os.path.isdir(cdir):
        for n in os.listdir(cdir):
            m = re.match(r"^(审核片|看片版)_V(\d+)\.mp4$", n)
            if m:
                cands.append((int(m.group(2)), "V%s" % m.group(2), os.path.join(cdir, n)))
    if args.video:
        video = resolve_drama_path(drama_dir, args.video)
        if not os.path.isfile(video):
            raise SystemExit("[机检] 成片不存在: %s" % video)
        m_v = re.search(r"_V(\d+)\.mp4$", os.path.basename(video))
        ver = args.ver or ("V%s" % m_v.group(1) if m_v else None) or latest_tts_ver
    else:
        if not cands:
            raise SystemExit("[机检] 未找到成片（成片\\审核片_V*.mp4 或 看片版_V*.mp4），请 --video 指定")
        probed = []
        for vnum, vlabel, p in cands:
            try:
                nb_c = probe_video(p)["nb_frames"]
            except Exception as e:
                nb_c = -1
                print("[机检] 探测失败 %s: %s" % (p, e), flush=True)
            probed.append((vnum, vlabel, p, nb_c))
        match = [x for x in probed if x[3] == total_frames]
        if not match:
            raise SystemExit(
                "[机检] 没有与 EDL total_frames=%d 帧数一致的成片，拒绝自动选片（避免检到旧版片）。\n"
                "  候选：%s\n  请 --video 显式指定，或重跑 阶段5_合成.py。"
                % (total_frames, ["%s=%s帧" % (os.path.basename(p), nb_c) for _, _, p, nb_c in probed]))
        chosen = max(match)
        video = chosen[2]
        ver = args.ver or chosen[1]
        if len(match) > 1:
            print("[机检] 注意：%d 个成片帧数都与 EDL 一致，取版本最大者 %s"
                  % (len(match), os.path.basename(video)), flush=True)
        print("[机检] 自动选片：%s（%d 帧，与 EDL 一致）" % (os.path.basename(video), total_frames), flush=True)
    FLASH_LUMA = float(qcfg["flash_luma"])
    FONT_PATH = None
    style_font = style_review.get("font_file")
    if style_font:
        cand_font = style_font if os.path.isabs(style_font) else os.path.join(drama_dir, style_font)
        if os.path.isfile(cand_font):
            FONT_PATH = cand_font
    if FONT_PATH is None:
        FONT_PATH = find_font(drama_dir)
    if args.out:
        out_json = resolve_cli_out(drama_dir, args.out, os.path.join(drama_dir, "审核"))
    else:
        out_json = os.path.abspath(os.path.join(drama_dir, "审核", "机检_%s.json" % ver))
    if args.tiles:
        tiles_dir = resolve_cli_out(drama_dir, args.tiles, os.path.join(drama_dir, "中间产物"))
    else:
        tiles_dir = os.path.abspath(os.path.join(drama_dir, "中间产物", "机检%s" % ver))
    os.makedirs(os.path.dirname(out_json), exist_ok=True)
    os.makedirs(tiles_dir, exist_ok=True)
    t_start = time.time()
    if args.tts_ver:
        tts_ver = args.tts_ver
    else:
        tts_ver = ver if os.path.isfile(os.path.join(drama_dir, "解说配音", "tts_裁剪_%s.json" % ver)) else latest_tts_ver
    tts_path = os.path.join(drama_dir, "解说配音", "tts_裁剪_%s.json" % tts_ver)
    if not os.path.isfile(tts_path):
        raise SystemExit("[机检] 找不到 TTS 裁剪 JSON: %s（用 --tts-ver 指定；现有版本 %s）"
                         % (tts_path, sorted(set(v for _, v in tts_versions))))
    tts = json.load(open(tts_path, encoding="utf-8"))
    tts_by_text = {norm_text(x["text"]): x for x in tts["sentences"]}
    tts_by_id = {x["id"]: x for x in tts["sentences"]}
    # ASS：优先与本版成片对应的 sub_view_<ver>.ass，回退固定名 sub_view.ass（最近一次合成）
    ass_path = os.path.join(drama_dir, "中间产物", "sub_view_%s.ass" % ver)
    if not os.path.isfile(ass_path):
        ass_path = os.path.join(drama_dir, "中间产物", "sub_view.ass")
    if not os.path.isfile(ass_path):
        raise SystemExit("[机检] 找不到 ASS：%s（先跑 阶段5_合成.py）" % ass_path)
    ass_events = parse_ass(ass_path)
    # 侧车文件（ASS/成片音轨）可能属于另一次合成：合成自检.output 与被检成片不一致时明确告警
    sidecar_mismatch = None
    sc_path = os.path.join(drama_dir, "中间产物", "合成自检.json")
    if os.path.isfile(sc_path):
        try:
            sc_out = (json.load(open(sc_path, encoding="utf-8")) or {}).get("output")
            if sc_out and os.path.abspath(sc_out) != os.path.abspath(video):
                sidecar_mismatch = {"合成自检.output": sc_out, "被检成片": video}
        except (OSError, ValueError):
            pass
    shot_tables = json.load(open(os.path.join(drama_dir, "索引", "镜头表.json"), encoding="utf-8"))
    shot_by_ep = {}
    for k, v in shot_tables.items():
        m = re.match(r"^ep0*(\d+)$", str(k), re.I)
        if m and isinstance(v, dict):
            shot_by_ep[int(m.group(1))] = v

    def ep_total_frames(ep):
        d = shot_by_ep.get(int(ep))
        if not d or not d.get("total_frames"):
            raise SystemExit("[机检] 索引\\镜头表.json 里没有 ep%s 的 total_frames" % ep)
        return int(d["total_frames"])

    O_TEXT = load_o_expected(drama_dir, edl, qcfg)
    o_expected_explicit = bool((qcfg.get("o_expected_file") or "").strip()) or \
        os.path.isfile(os.path.join(drama_dir, "中间产物", "O台词原文.json"))
    errors, warnings, checks = [], [], {}
    if sidecar_mismatch:
        warnings.append("侧车文件可能不同版：合成自检.output ≠ 被检成片")
        print("WARN 侧车文件可能不同版：%s" % sidecar_mismatch, flush=True)
    if not o_expected_explicit:
        warnings.append("O 段期望台词来自 EDL 文本启发式（无 O台词原文.json / qc.o_expected_file）")
        print("WARN O 段期望台词来自 EDL 文本启发式，建议补 中间产物\\O台词原文.json", flush=True)

    def check(name, passed, details, warn=False):
        checks[name] = {"passed": bool(passed), "details": details}
        if not passed:
            (warnings if warn else errors).append(name)
        print(("PASS " if passed else ("WARN " if warn else "FAIL ")) + name, flush=True)

    # 1. probe/spec
    info = probe(video)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = next(s for s in info["streams"] if s["codec_type"] == "audio")
    nb = int(v.get("nb_frames", 0))
    spec = {"codec": v["codec_name"], "w": v["width"], "h": v["height"], "fps": v["r_frame_rate"],
            "pix_fmt": v.get("pix_fmt"), "v_dur": v.get("duration"), "nb_frames": nb,
            "acodec": a["codec_name"], "sr": a["sample_rate"], "ch": a["channels"],
            "container_dur": info["format"]["duration"]}
    vfps = 0.0
    try:
        num, den = str(v.get("r_frame_rate", "0/1")).split("/")
        vfps = float(num) / float(den) if float(den) else 0.0
    except Exception:
        pass
    spec_ok = (v["codec_name"] == "h264" and int(v["width"]) == W and int(v["height"]) == H
               and abs(vfps - FPS) < 0.02 and a["codec_name"] == "aac"
               and int(a["sample_rate"]) == 48000 and int(a["channels"]) == 2)
    check("1_规格帧率", spec_ok, spec)

    # 2. 帧账 + EDL 结构 + N 长
    issues = []
    if len(segs) != int(edl.get("segment_count", -1)):
        issues.append("segment_count mismatch")
    acc = 0
    n_len_bad, tts_bad, src_bad = [], [], []
    extra_s = float(qcfg["n_tts_min_extra_s"])
    for s in segs:
        if int(s["out_start_frame"]) != acc:
            issues.append("%s out_start %s != %s" % (s["id"], s["out_start_frame"], acc))
        f = int(s["frames"])
        if int(s["source"]["end_frame_excl"]) - int(s["source"]["start_frame"]) != f:
            src_bad.append(s["id"])
        epn = int(s["source"]["ep"])
        ep_total = ep_total_frames(epn)
        if s["source"]["start_frame"] < 0 or s["source"]["end_frame_excl"] > ep_total:
            src_bad.append(s["id"])
        if s["type"] == "N":
            need_f = int(math.ceil((float(s["trim_s"]) + extra_s) * FPS - 1e-9))
            if f < need_f:
                n_len_bad.append({"id": s["id"], "frames": f, "need": need_f})
            tx = tts_by_text.get(norm_text(s["text"]))
            if tx is None or abs(float(tx["trim_s"]) - float(s["trim_s"])) > 0.011:
                tts_bad.append({"id": s["id"], "tts_found": bool(tx), "edl_trim": s["trim_s"],
                                "tts_trim": tx["trim_s"] if tx else None})
        acc += f
    if acc != total_frames:
        issues.append("sum frames %s != total %s" % (acc, total_frames))
    if nb != total_frames:
        issues.append("output nb_frames %s != edl total %s" % (nb, total_frames))
    check("2_帧账与EDL结构", len(issues) == 0 and not src_bad,
          {"issues": issues, "src_bad": src_bad, "sum_frames": acc, "total_frames": total_frames,
           "output_nb_frames": nb})
    check("2b_N段长≥TTS+%gs" % extra_s, not n_len_bad and not tts_bad,
          {"bad_len": n_len_bad, "tts_mismatch": tts_bad,
           "count_N": sum(1 for s in segs if s["type"] == "N")})

    # 3. 字幕宽度实测 + 覆盖/无侵入 O
    font = ImageFont.truetype(FONT_PATH, int(qcfg["font_px"]))
    maxw_allowed = float(qcfg["max_width"])
    widths = []
    for e in ass_events:
        widths.append({"text": e["text"], "w": round(font.getlength(e["text"]), 1),
                       "start": e["start"], "end": e["end"]})
    maxw = max(widths, key=lambda x: x["w"]) if widths else {"w": 0, "text": ""}
    wide_bad = [x for x in widths if x["w"] > maxw_allowed]
    cov_bad, overlap_o = [], []
    for s in segs:
        t0 = s["out_start_frame"] / FPS
        t1 = (s["out_start_frame"] + s["frames"]) / FPS
        if s["type"] == "N":
            evs = [e for e in ass_events if e["start"] >= t0 - 0.011 and e["start"] < t1 - 0.001]
            got = "".join(e["text"].replace(" ", "") for e in evs)
            exp = s["text"].replace(" ", "")
            if got != exp:
                cov_bad.append({"id": s["id"], "expected": exp[:40], "got": got[:40], "n_events": len(evs)})
        else:
            ov = [e for e in ass_events if e["start"] < t1 - 0.001 and e["end"] > t0 + 0.001]
            if ov:
                overlap_o.append({"id": s["id"], "events": [x["text"] for x in ov[:3]]})
    check("3_字幕宽度与文本覆盖", len(wide_bad) == 0 and len(cov_bad) == 0 and len(overlap_o) == 0,
          {"events": len(ass_events), "max_width": maxw, "over_%g" % maxw_allowed: wide_bad[:10],
           "coverage_bad": cov_bad[:10], "ass_in_O": overlap_o[:5], "safe_margin_width": 960,
           "max_width_allowed": maxw_allowed, "max_width_source": max_width_source,
           "ass_file": _rel(ass_path, drama_dir)})

    # 4. O 段三证/余量（兼容新旧 audit 字段名）
    o_issues, o_warns, o_rows = [], [], []
    prep_min = int(qcfg["o_prep_min_frames"])
    prep_warn = int(qcfg["o_prep_warn_frames"])
    margin_min = int(qcfg["o_margin_min_frames"])
    for s in segs:
        if s["type"] != "O":
            continue
        ea, xa = s.get("entry_audit", {}) or {}, s.get("exit_audit", {}) or {}
        prep_to_speech = _first_val(ea, ["pre_roll_to_speech_frames", "prep_frames", "pre_roll_frames"], -1)
        margin_val = _first_val(xa, ["clean_margin_frames_after_subtitle", "margin_frames"], -1)
        sub_last = _first_val(xa, ["subtitle_last_frame", "subtitle_off_frame"])
        restriction = xa.get("restriction", "") or xa.get("note", "")
        row = {"id": s["id"], "ep": s["source"]["ep"], "src": [s["source"]["start_frame"], s["source"]["end_frame_excl"]],
               "out_s": round(s["out_start_frame"] / FPS, 2), "subtitle_frame": ea.get("subtitle_frame"),
               "entry_frame": _first_val(ea, ["entry_frame"], s["source"]["start_frame"]),
               "prep_frames_to_subtitle": _first_val(ea, ["pre_roll_frames", "prep_frames"]),
               "prep_frames_to_speech": prep_to_speech,
               "subtitle_off_frame": sub_last, "exit_frame_excl": _first_val(xa, ["exit_frame_excl"]),
               "margin_frames": margin_val, "restriction": str(restriction)[:160]}
        o_rows.append(row)
        if not ea or not xa:
            o_issues.append({"id": s["id"], "what": "missing audit"})
            continue
        entry_f = _first_val(ea, ["entry_frame"], s["source"]["start_frame"])
        if int(entry_f) != int(s["source"]["start_frame"]):
            o_issues.append({"id": s["id"], "what": "entry_audit.entry_frame != source.start_frame"})
        exit_f = _first_val(xa, ["exit_frame_excl"])
        if exit_f is not None and int(exit_f) != int(s["source"]["end_frame_excl"]):
            o_issues.append({"id": s["id"], "what": "exit_audit.exit_frame_excl != source.end_frame_excl"})
        if not ea.get("entry_le_subtitle", False) or int(entry_f) > int(ea.get("subtitle_frame", 0)):
            o_issues.append({"id": s["id"], "what": "entry > subtitle_frame"})
        if int(prep_to_speech) < prep_min:
            o_issues.append({"id": s["id"], "what": "prep_frames_to_speech<%d" % prep_min, "prep": prep_to_speech})
        elif int(prep_to_speech) < prep_warn:
            o_warns.append({"id": s["id"], "what": "prep boundary-limited(%s)" % prep_to_speech})
        if int(margin_val) < margin_min:
            if str(restriction).strip():
                o_warns.append({"id": s["id"], "what": "margin<%d documented: %s" % (margin_min, str(restriction)[:160]),
                                "margin": margin_val})
            else:
                o_issues.append({"id": s["id"], "what": "margin<%d undocumented" % margin_min, "margin": margin_val})
    check("4_O段入出三证与余量", len(o_issues) == 0,
          {"issues": o_issues, "warnings": o_warns, "O_rows": o_rows})

    # 5. 全片缩帧解码 + 接点±12 tile + 接点闪白扫描
    join_frames = [int(s["out_start_frame"]) for s in segs[1:]]
    join_info = ["%s-%s" % (segs[i - 1]["id"], segs[i]["id"]) for i in range(1, len(segs))]
    lumas, join_buf, decoded = decode_output_frames(video, nb, join_frames, SW, SH)
    tile_paths = save_join_tiles(join_frames, join_buf, join_info, tiles_dir, FONT_PATH, SW, SH, FPS)
    join_scan, join_flash_fail = [], []
    for j, f in enumerate(join_frames):
        lo, hi = max(0, f - 12), min(nb, f + 13)
        seg = lumas[lo:hi]
        pk = int(lo + np.argmax(seg))
        peak = round(float(lumas[pk]), 1)
        b0, b1 = round(float(lumas[max(0, f - 1)]), 1), round(float(lumas[min(nb - 1, f)]), 1)
        status = "ok"
        if peak >= FLASH_LUMA:
            if pk in (f - 1, f) or max(b0, b1) >= FLASH_LUMA:
                status = "flash_at_join"
                join_flash_fail.append({"join": join_info[j], "frame": f, "peak": peak, "peak_frame": pk,
                                        "boundary": [b0, b1]})
            else:
                status = "tail_peak_in_window"
        join_scan.append({"join": join_info[j], "frame": f, "time_s": round(f / FPS, 2), "peak_luma": peak,
                          "peak_frame": pk, "peak_offset": pk - f, "boundary_luma": [b0, b1], "status": status,
                          "tile": _rel(tile_paths[j], drama_dir)})
    whites, in_w, ws = [], False, 0
    for i, val in enumerate(lumas):
        if val >= FLASH_LUMA and not in_w:
            in_w, ws = True, i
        elif val < FLASH_LUMA and in_w:
            in_w = False
            whites.append([ws, i - 1])
    if in_w:
        whites.append([ws, len(lumas) - 1])
    check("5_接点±12帧tile与闪白扫描", len(join_flash_fail) == 0 and decoded == nb,
          {"decoded_frames": decoded, "joins": len(join_frames), "tiles_dir": _rel(tiles_dir, drama_dir),
           "tiles_count": len(tile_paths), "flash_at_join": join_flash_fail,
           "tail_peak_windows": [x for x in join_scan if x["status"] == "tail_peak_in_window"],
           "white_intervals_ge%d" % int(FLASH_LUMA): whites, "join_scan": join_scan})

    # 6. 头尾像素比对（成片段首/尾帧 vs 源 intended 与邻帧；只比 compare_top_frac 区域，避开解说字幕带）
    top_frac = float(qcfg["compare_top_frac"])
    TOP = max(1, min(SH, int(round(SH * top_frac))))
    out_small = {}
    frame_wanted = set()
    for s in segs:
        frame_wanted.add(s["out_start_frame"])
        frame_wanted.add(s["out_start_frame"] + s["frames"] - 1)
    cmd = ["ffmpeg", "-v", "error", "-i", video, "-vf", "scale=%d:%d" % (SW, SH), "-pix_fmt", "rgb24",
           "-f", "rawvideo", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    fsz = SW * SH * 3
    i = 0
    while i < nb:
        buf = proc.stdout.read(fsz)
        if len(buf) < fsz:
            break
        if i in frame_wanted:
            out_small[i] = np.frombuffer(buf, dtype=np.uint8).reshape(SH, SW, 3).copy()
        i += 1
    proc.stdout.close()
    proc.wait()
    need_ranges = {}
    for s in segs:
        ep = int(s["source"]["ep"])
        S, E = int(s["source"]["start_frame"]), int(s["source"]["end_frame_excl"])
        ep_total = ep_total_frames(ep)
        ws = (max(0, S - 2), min(ep_total - 1, S + 2))
        wt_r = (max(0, E - 3), min(ep_total - 1, E + 1))
        need_ranges.setdefault(ep, []).extend([ws, wt_r])
    src_cache = {}
    for ep, rngs in need_ranges.items():
        rngs.sort()
        merged = []
        for a0, b0 in rngs:
            if merged and a0 <= merged[-1][1] + 1:
                merged[-1][1] = max(merged[-1][1], b0)
            else:
                merged.append([a0, b0])
        want = [f for a0, b0 in merged for f in range(a0, b0 + 1)]
        src = profile["sources"].get(ep) or resolve_source_path(
            os.path.join(drama_dir, "原片"), profile["source_pattern"], ep)
        expr = "+".join("between(n\\,%d\\,%d)" % (a0, b0) for a0, b0 in merged)
        cmd = ["ffmpeg", "-v", "error", "-an", "-i", src,
               "-vf", "select='%s',scale=%d:%d" % (expr, SW, SH), "-vsync", "0", "-pix_fmt", "rgb24",
               "-f", "rawvideo", "-"]
        r = subprocess.run(cmd, capture_output=True)
        if r.returncode != 0:
            raise RuntimeError("src decode fail ep%d: %s" % (ep, r.stderr[-200:]))
        n = len(r.stdout) // fsz
        arr = np.frombuffer(r.stdout[:n * fsz], dtype=np.uint8).reshape(n, SH, SW, 3)
        for k in range(min(n, len(want))):
            src_cache[(ep, want[k])] = arr[k].copy()

    def diff(a0, b0):
        if a0 is None or b0 is None:
            return 99.0
        return round(float(np.abs(a0[:TOP].astype(np.int16) - b0[:TOP].astype(np.int16)).mean()), 2)

    px_rows, px_fail = [], []
    for s in segs:
        ep = int(s["source"]["ep"])
        S, E = int(s["source"]["start_frame"]), int(s["source"]["end_frame_excl"])
        ep_total = ep_total_frames(ep)
        o_first = out_small.get(s["out_start_frame"])
        o_last = out_small.get(s["out_start_frame"] + s["frames"] - 1)
        src_first, src_last = src_cache.get((ep, S)), src_cache.get((ep, E - 1))
        nb_prev = S - 1 if S > 0 else S + 1
        nb_next = E if E < ep_total else E - 2
        d_h, d_h_nb = diff(o_first, src_first), diff(o_first, src_cache.get((ep, nb_prev)))
        d_t, d_t_nb = diff(o_last, src_last), diff(o_last, src_cache.get((ep, nb_next)))
        wh = [(idx, diff(o_first, src_cache.get((ep, idx)))) for idx in range(max(0, S - 2), min(ep_total, S + 3))]
        wt = [(idx, diff(o_last, src_cache.get((ep, idx)))) for idx in range(max(0, E - 3), min(ep_total, E + 2))]
        best_h, best_t = min(wh, key=lambda x: x[1]), min(wt, key=lambda x: x[1])
        ok_h = d_h < 3.5 and d_h <= best_h[1] + 0.45
        ok_t = d_t < 3.5 and d_t <= best_t[1] + 0.45
        row = {"id": s["id"], "ep": ep,
               "head": {"out": s["out_start_frame"], "src": S, "intended_diff": d_h,
                        "neighbor_diff": d_h_nb, "ok": ok_h},
               "tail": {"out": s["out_start_frame"] + s["frames"] - 1, "src": E - 1,
                        "intended_diff": d_t, "neighbor_diff": d_t_nb, "ok": ok_t}}
        px_rows.append(row)
        if not (ok_h and ok_t):
            px_fail.append(row)
    check("6_头尾像素比对", len(px_fail) == 0,
          {"failed": px_fail, "compare_region": "rows 0:%d of %d (top_frac=%.3f，避开字幕带)" % (TOP, SH, top_frac),
           "summary": {"segments": len(px_rows),
                       "max_head_intended": max(r["head"]["intended_diff"] for r in px_rows),
                       "max_tail_intended": max(r["tail"]["intended_diff"] for r in px_rows)}})

    # 7. 连切/短镜/闪切真门（通用检查器：EDL+镜头表+视频）
    if qcfg.get("enable_cut_short_check", True):
        check7_rep_path = os.path.join(tiles_dir, "check7_连切短镜.json")
        cut_cmd = [sys.executable, os.path.join(_TOOLS, "工具_连切与短镜检查.py"),
                   "--edl", edl_path, "--shot-table", os.path.join(drama_dir, "索引", "镜头表.json"),
                   "--out", check7_rep_path, "--tiles-dir", os.path.join(tiles_dir, "short"),
                   "--fps", str(FPS), "--video", video]
        cr = subprocess.run(cut_cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
        if not os.path.exists(check7_rep_path):
            check("7_连切/短镜/闪切(EDL+镜头表+视频)", False,
                  {"error": "通用检查器未产出报告", "returncode": cr.returncode,
                   "stderr": (cr.stderr or "")[-600:]})
        else:
            cut_rep = json.load(open(check7_rep_path, encoding="utf-8"))
            short_cut_fail = cut_rep.get("fail_items", [])
            passed7 = cr.returncode == 0 and len(short_cut_fail) == 0
            check("7_连切/短镜/闪切(EDL+镜头表+视频)", passed7, {
                "checker_report": _rel(check7_rep_path, drama_dir),
                "checker_exit": cr.returncode,
                "short_cut_fail": short_cut_fail,
                "warn_items": cut_rep.get("warn_items", []),
                "warn_short_run_count": cut_rep.get("summary", {}).get("warn_short_run_count"),
                "n_cross_shot_segments": cut_rep.get("n_cross_shot_segments", []),
                "allowed_items": cut_rep.get("allowed_items", []),
                "note": "真门=EDL+镜头表+视频通用检查器（短残片<8帧/连切<12帧/N跨镜短残片/O首尾短残片/视频未声明强闪切）",
            })
    else:
        # 开关关闭也要留痕：不写 checks 会让下游按 key 取值落空、也看不出「这项没跑」
        checks["7_连切/短镜/闪切(EDL+镜头表+视频)"] = {
            "passed": True, "skipped": True,
            "details": {"skipped": True, "reason": "qc.enable_cut_short_check=false（按该剧 分析\\质检配置.json 关闭）"}}
        warnings.append("7_连切/短镜/闪切 按配置关闭未执行")
        print("SKIP 7_连切/短镜/闪切（qc.enable_cut_short_check=false）", flush=True)
    # 已知覆盖缺口：通用版未实现「成片逐帧 vs 源片映射帧」比对，段中间帧被替换/漏帧不在 6/7 项覆盖内
    checks["7b_逐帧回源比对(通用版未实现)"] = {
        "passed": True, "skipped": True,
        "details": {"skipped": True,
                    "reason": "通用版未实现成片逐帧 vs 源片映射帧比对（旧按剧脚本有）；6 项只比段首尾帧、7 项只查切点"}}
    warnings.append("7b_逐帧回源比对 通用版未实现（已知覆盖缺口）")

    # 8. 音频：N静音窗RMS、响度差、语速与停顿硬判（可配开关）、分段转写（GPU）
    wav16_path = os.path.join(tmp_dir, "out_%s_16k.wav" % ver)
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-vn", "-ac", "1", "-ar", "16000",
                        "-c:a", "pcm_s16le", wav16_path], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError("decode output audio fail")
    w = wave.open(wav16_path, "rb")
    audio16 = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).copy()
    w.close()
    n_gap, n_active, o_active = [], [], []
    q_lead = int(round(float(qcfg["tts_lead_s"]) * 16000))
    q_head = int(round(float(qcfg["silence_head_guard_s"]) * 16000))
    q_tail = float(qcfg["silence_tail_guard_s"])
    for s in segs:
        i0 = int(round(s["out_start_frame"] / FPS * 16000))
        i1 = int(round((s["out_start_frame"] + s["frames"]) / FPS * 16000))
        x = audio16[i0:i1]
        if s["type"] == "N":
            lead = q_lead
            trim = float(s["trim_s"])
            g1 = x[:q_head]
            g2_start = int((float(qcfg["tts_lead_s"]) + trim + q_tail) * 16000)
            g2 = x[g2_start:] if len(x) > g2_start else np.zeros(0, dtype=np.int16)
            gap_vals = []
            for g in (g1, g2):
                if len(g) >= 800:
                    for k in range(0, len(g) - 800 + 1, 800):
                        gap_vals.append(rms_db_i16(g[k:k + 800]))
            worst = max(gap_vals) if gap_vals else -100.0
            n_gap.append({"id": s["id"], "worst_gap_50ms_db": worst, "gap_windows": len(gap_vals)})
            seg_active = x[lead:lead + int(round(trim * 16000))]
            n_active.append(rms_db_i16(seg_active))
        else:
            o_active.append(rms_db_i16(x))
    gap_bad = [g for g in n_gap if g["worst_gap_50ms_db"] > -45.0]
    n_med = round(float(np.median(n_active)), 2) if n_active else None
    o_med = round(float(np.median(o_active)), 2) if o_active else None
    loud_diff = round(abs(n_med - o_med), 2) if (n_med is not None and o_med is not None) else None
    check("8a_N段解说静音窗RMS", len(gap_bad) == 0,
          {"bad_over_-45": gap_bad, "worst_overall_db": max(x["worst_gap_50ms_db"] for x in n_gap),
           "count": len(n_gap)})
    check("8b_响度差≤12dB", loud_diff is not None and loud_diff <= 12.0,
          {"N_median_active_db": n_med, "O_median_db": o_med, "diff_db": loud_diff,
           "N_min_max": [min(n_active), max(n_active)] if n_active else None,
           "O_min_max": [min(o_active), max(o_active)] if o_active else None})

    n_segs_sorted = [s for s in segs if s["type"] == "N"]
    if qcfg.get("enable_speech_speed_check", True):
        n_tts_total = sum(float(s["trim_s"]) for s in n_segs_sorted)
        # 计数口径＝送读音节数（数字按中文读法、<字|PINYIN> 计 1、空格/标点不计），与 阶段5_TTS裁剪.py 同一函数
        syl_pairs = [count_syllables(s["text"]) for s in n_segs_sorted]
        n_chars_total = sum(p[0] for p in syl_pairs)
        syl_notes = sorted({n for p in syl_pairs for n in p[1]})
        nn_rows, extra_total = [], 0.0
        for i, s in enumerate(segs):
            if s["type"] != "N":
                continue
            nxt = segs[i + 1] if i + 1 < len(segs) else None
            if nxt and nxt["type"] == "N":
                gap_frames = int(nxt["out_start_frame"]) - (int(s["out_start_frame"]) + int(s["frames"]))
                extra = round(int(s["frames"]) / FPS - float(s["trim_s"]), 3)
                voice_gap = round(gap_frames / FPS + extra + 0.04 + 0.07, 3)
                nn_rows.append({"id": s["id"], "next": nxt["id"], "gap_frames": gap_frames, "extra_s": extra,
                                "voice_to_voice_s": voice_gap, "ok": gap_frames >= 0 and extra <= 0.18 + 1e-6})
                extra_total += extra + gap_frames / FPS
        nn_bad = [r for r in nn_rows if not r["ok"]]
        sp_rows, sp_denom_total = [], 0.0
        for s in n_segs_sorted:
            tx = tts_by_id.get(s["id"]) if s["id"] in tts_by_id else tts_by_text.get(norm_text(s["text"]))
            if tx is None:
                errors.append("8d_missing_tts_%s" % s["id"])
                continue
            ch = count_syllables(s["text"])[0]
            tr = float(tx["trim_s"])
            ip = float(tx.get("inner_pause_s", 0.0))
            den = max(tr - ip, 0.01)
            sp_denom_total += den
            sp_rows.append({"id": s["id"], "syllables": ch, "trim_s": round(tr, 3), "inner_pause_s": round(ip, 3),
                            "speak_s": round(den, 3), "speak_cps": round(ch / den, 2)})
        voice_speed = round(n_chars_total / max(sp_denom_total, 0.01), 3)
        sp_list = sorted(x["speak_cps"] for x in sp_rows)

        def _pct_ceil(arr, q):
            if not arr:
                return None
            k = min(len(arr) - 1, int(math.ceil(q * len(arr))) - 1)
            return arr[max(0, k)]
        sp_median, sp_p90 = _pct_ceil(sp_list, 0.5), _pct_ceil(sp_list, 0.9)
        sp_max = max(sp_list) if sp_list else None
        tts_pause_04 = tts.get("long_pause_ge_0_4_count_total")
        tts_pause_03 = tts.get("long_pause_ge_0_3_count_total")
        overall_with_pauses = round(n_chars_total / max(n_tts_total + extra_total, 0.01), 3)
        speed_trim_only = round(n_chars_total / max(n_tts_total, 0.01), 3)
        pause_share = round(sum(x["inner_pause_s"] for x in sp_rows) / max(n_tts_total, 0.01), 4)
        voice_ok = (VOICED_MIN_CPS <= voice_speed <= VOICED_MAX_CPS and sp_median is not None
                    and sp_median <= SENTENCE_MEDIAN_MAX and sp_p90 is not None and sp_p90 <= SENTENCE_P90_MAX)
        # 含停顿整体语速：2026-12-19 用户定版只记录，不判 FAIL（不对创作设量化硬门）
        overall_in_ref = OVERALL_MIN_CPS <= speed_trim_only <= OVERALL_MAX_CPS
        check("8d_语速与停顿硬判", voice_ok and len(nn_bad) == 0 and (tts_pause_04 == 0),
              {"N_syllables": n_chars_total, "count_rule": "送读音节数（数字按中文读法、标音计1、空格标点不计）",
               "syllable_notes": syl_notes,
               "N_tts_trim_total_s": round(n_tts_total, 2),
               "N_speak_total_s": round(sp_denom_total, 2), "voice_speed_cps": voice_speed,
               "voice_target": "%.1f-%.1f 字/秒（硬上限%.1f）" % (VOICED_MIN_CPS, VOICED_MAX_CPS, VOICED_MAX_CPS),
               "voice_ok": voice_ok,
               "overall_with_inner_pauses_cps": speed_trim_only,
               "overall_ref_range": "%.1f-%.1f 字/秒（参考片 5 部实测，仅记录）" % (OVERALL_MIN_CPS, OVERALL_MAX_CPS),
               "overall_in_ref_range": overall_in_ref,
               "overall_hard_gate": OVERALL_HARD_GATE,
               "inner_pause_share": pause_share,
               "inner_pause_share_warn": pause_share > INNER_PAUSE_SHARE_WARN,
               "per_sentence_speak_cps_median": sp_median, "per_sentence_speak_cps_p90": sp_p90,
               "per_sentence_speak_cps_max": sp_max,
               "per_sentence_target": "中位<=%.1f、p90<=%.1f" % (SENTENCE_MEDIAN_MAX, SENTENCE_P90_MAX),
               "per_sentence_over_voice_max": [x for x in sp_rows if x["speak_cps"] > VOICED_MAX_CPS],
               "speed_overall_with_pauses_cps_record": overall_with_pauses,
               "N_to_N_count": len(nn_rows), "N_to_N_bad_extra_gt_0.18": nn_bad,
               "N_to_N_max_extra_s": max([r["extra_s"] for r in nn_rows]) if nn_rows else None,
               "N_to_N_voice_to_voice_max_s": max([r["voice_to_voice_s"] for r in nn_rows]) if nn_rows else None,
               "inner_pause_ge_0_4_total": tts_pause_04, "inner_pause_ge_0_3_total": tts_pause_03,
               "note": "硬门只有发声速度（分母=Σ(trim_s−句内≥0.08s停顿)）＋逐句中位/p90＋N→N静音＋句内≥0.4s停顿0处；"
                       "含停顿整体语速与句内停顿占比只记录、不判FAIL（不对创作设量化硬门）"})
    else:
        checks["8d_语速与停顿硬判"] = {
            "passed": True, "skipped": True,
            "details": {"skipped": True, "reason": "qc.enable_speech_speed_check=false（按该剧 分析\\质检配置.json 关闭）"}}
        warnings.append("8d_语速与停顿硬判 按配置关闭未执行")
        print("SKIP 8d_语速与停顿硬判（qc.enable_speech_speed_check=false）", flush=True)

    # 分段转写（GPU 强制）
    model_path = args.whisper_model or WHISPER_MODEL
    model = load_whisper_gpu(model_path)
    asr_rows, asr_fail = [], []
    for s in segs:
        i0 = int(round(s["out_start_frame"] / FPS * 16000))
        i1 = int(round((s["out_start_frame"] + s["frames"]) / FPS * 16000))
        seg_audio = audio16[i0:i1].astype(np.float32) / 32768.0
        hyp = transcribe(model, seg_audio)
        hyp_n = norm_text(hyp)
        if s["type"] == "O" and s["id"] not in O_TEXT:
            warnings.append("O 段 %s 无期望台词（O台词原文.json/EDL 都没有），已退回 EDL.text 判定" % s["id"])
        exp_text = O_TEXT.get(s["id"], s["text"]) if s["type"] == "O" else s["text"]
        exp_n = norm_text(exp_text)
        ratio = round(SequenceMatcher(None, exp_n, hyp_n).ratio(), 3)
        if s["type"] == "N":
            ln = len(exp_n)
            only_n = len(hyp_n) <= int(ln * 1.8) + 8
            passed = ratio >= 0.55 and only_n
            row = {"id": s["id"], "type": "N", "ratio": ratio, "only_n_ratio_ok": only_n, "hyp": hyp,
                   "expected": s["text"], "passed": passed, "judgement": "direct"}
            if not passed:
                tx = tts_by_text.get(exp_n) or tts_by_id.get(s["id"])
                if tx:
                    ctrl_wav = os.path.join(drama_dir, "解说配音", tx["trim_wav"])
                    ctrl16 = decode_wav16(ctrl_wav)
                    ctrl_hyp = transcribe(model, ctrl16.astype(np.float32) / 32768.0)
                    sim_ctrl = round(SequenceMatcher(None, norm_text(ctrl_hyp), hyp_n).ratio(), 3)
                    same = sim_ctrl >= 0.80
                    row.update({"control_hyp": ctrl_hyp, "control_sim": sim_ctrl,
                                "control_same_as_output": same, "passed": bool(same),
                                "judgement": "whisper_mishear_control_same" if same else "failed_vs_tts_control"})
                    passed = bool(same)
                if not passed:
                    fl_ok = len(exp_n) >= 4 and exp_n[:2] in hyp_n and exp_n[-2:] in hyp_n and abs(len(hyp_n) - len(exp_n)) <= 2
                    if fl_ok and ratio >= 0.45:
                        passed = True
                        row.update({"first_last_ok": True, "passed": True,
                                    "judgement": "whisper_homophone_mishear_first_last_ok"})
            if not passed:
                asr_fail.append(row)
        else:
            if len(exp_n) >= 4:
                cover = (exp_n[:2] in hyp_n) and (exp_n[-2:] in hyp_n)
            else:
                cover = ratio >= 0.5
            passed = ratio >= 0.5 and cover
            row = {"id": s["id"], "type": "O", "ratio": ratio, "first_last_cover": bool(cover), "hyp": hyp,
                   "expected": exp_text, "passed": passed, "judgement": "direct"}
            if not passed:
                src16 = decode_src16(profile, int(s["source"]["ep"]), int(s["source"]["start_frame"]),
                                     int(s["source"]["end_frame_excl"]), FPS)
                ctrl_hyp = transcribe(model, src16.astype(np.float32) / 32768.0)
                sim_ctrl = round(SequenceMatcher(None, norm_text(ctrl_hyp), hyp_n).ratio(), 3)
                same = sim_ctrl >= 0.80
                row.update({"control_hyp": ctrl_hyp, "control_sim": sim_ctrl,
                            "control_same_as_output": same, "passed": bool(same),
                            "judgement": "whisper_mishear_control_same" if same else "failed_vs_source_control"})
                passed = bool(same)
            if not passed:
                asr_fail.append(row)
        asr_rows.append(row)
    check("8c_分段转写(N解说/O原声首末词)", len(asr_fail) == 0,
          {"model": model_path, "fail_count": len(asr_fail), "failed": asr_fail, "rows": asr_rows})

    # 9. 节奏/占比提示（只记录不判 FAIL）
    ep_frames = {}
    o_runs_frames, cur, max_o = [], 0, 0
    for s in segs:
        ep_frames[s["source"]["ep"]] = ep_frames.get(s["source"]["ep"], 0) + s["frames"]
        if s["type"] == "O":
            cur += s["frames"]
            max_o = max(max_o, cur)
        else:
            if cur:
                o_runs_frames.append(cur)
            cur = 0
    if cur:
        o_runs_frames.append(cur)
    n_runs, cur = [], 0
    for s in segs:
        if s["type"] == "N":
            cur += s["frames"]
        else:
            if cur:
                n_runs.append(cur)
            cur = 0
    if cur:
        n_runs.append(cur)
    ep_share = sorted([{"ep": ep, "frames": fr, "share": round(fr / total_frames, 3)}
                       for ep, fr in ep_frames.items()], key=lambda x: -x["frames"])[:5]
    line_durs = sorted(round(e["end"] - e["start"], 2) for e in ass_events)

    def _pct(arr, q):
        if not arr:
            return None
        k = min(len(arr) - 1, int(math.ceil(q * len(arr))) - 1)
        return arr[max(0, k)]
    rhythm = {"ass_line_count": len(line_durs), "ass_line_dur_median_s": _pct(line_durs, 0.5),
              "ass_line_dur_p90_s": _pct(line_durs, 0.9),
              "ass_line_dur_max_s": max(line_durs) if line_durs else None,
              "O_count": sum(1 for s in segs if s["type"] == "O"),
              "N_count": sum(1 for s in segs if s["type"] == "N"),
              "O_frames": sum(s["frames"] for s in segs if s["type"] == "O"),
              "O_share": round(sum(s["frames"] for s in segs if s["type"] == "O") / total_frames, 3),
              "longest_single_O_s": round(max_o / FPS, 2), "O_runs_frames": o_runs_frames,
              "longest_continuous_N_s": round(max(n_runs) / FPS, 2) if n_runs else 0,
              "top_episode_share": ep_share,
              "over_40pct_episode": [x for x in ep_share if x["share"] > 0.4]}
    checks["9_节奏与占比提示(不判FAIL)"] = {"passed": True, "note": "只记录提示，不判 FAIL", "details": rhythm}

    result = {"target": video, "edl": edl_path, "ver": ver, "time": time.strftime("%Y-%m-%d %H:%M:%S"),
              "elapsed_s": round(time.time() - t_start, 1), "passed": len(errors) == 0,
              "exit_code": 0 if len(errors) == 0 else 1, "errors": errors, "warnings": warnings, "checks": checks,
              "ass": _rel(ass_path, drama_dir), "sidecar_mismatch": sidecar_mismatch,
              "o_expected_source": "explicit" if o_expected_explicit else "edl_heuristic",
              "max_width_source": max_width_source}
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print("QC %s exit=%d out=%s elapsed=%.1fs" % ("PASS" if result["passed"] else "FAIL", result["exit_code"],
                                                out_json, result["elapsed_s"]), flush=True)
    return result["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
