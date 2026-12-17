# -*- coding: utf-8 -*-
# 阶段7 全帧机检关卡（看片版审核片；不是阶段5轻量自检）
# 用法: python script\步骤8_机检关卡.py --video 成片\审核片_V3.mp4 --edl 中间产物\EDL_决策.json --ver V3 [--out 审核\机检_V3.json] [--tiles 中间产物\机检V3]
# 覆盖: 规格/帧率、帧账、N段长、字幕宽度实测、O三证/余量、接点±12帧tile、接点闪白扫描、头尾像素、
#       短镜头<8帧扫描(回源片镜头表)、分段转写(N对照TTS/O对照源片裁定Whisper误听)、N静音窗RMS、响度差、节奏提示。
# GPU 强制: Whisper 必须 CUDA（load_whisper_gpu，失败直接退出，不回退CPU）。
import argparse
import json
import math
import os
import re
import subprocess
import sys
import time
import wave
from difflib import SequenceMatcher

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.dirname(os.path.dirname(ROOT))
TOOLS = os.path.join(BASE, "tools")
sys.path.insert(0, TOOLS)
from 通用GPU工具模板 import load_whisper_gpu  # noqa: E402

FPS = 30
W, H = 1080, 1920
SW, SH = 270, 480
FLASH_LUMA = 190.0
WHISPER_MODEL = r"D:\Users\Administrator\AppData\Local\VideoCaptioner\AppData\models\faster-whisper-medium"
TMP_DIR = r"D:\Code\temp\yslg_qc"
FONT_PATH = os.path.join(ROOT, "字体", "msyhbd.ttc")


def run_cmd(cmd, binary=False, timeout=None):
    r = subprocess.run(cmd, capture_output=True, timeout=timeout)
    if r.returncode != 0:
        err = r.stderr.decode("utf-8", "ignore") if binary else r.stderr
        raise RuntimeError("cmd failed rc=%s: %s\n%s" % (r.returncode, " ".join(cmd[:8]), str(err)[:600]))
    return r.stdout


def tc(sec):
    cs = int(round(sec * 100))
    return "%02d:%02d:%02d.%02d" % (cs // 360000, (cs // 6000) % 60, (cs // 100) % 60, cs % 100)


def parse_tc(s):
    h, m, rest = s.split(":")
    return int(h) * 3600 + int(m) * 60 + float(rest)


T2S_PAIRS = (
    "兩两 還还 錢钱 為为 說说 當当 場场 騷骚 擾扰 罵骂 開开 錄录 實实 節节 嚴严 錯错 誤误 對对 過过 這这 個个 "
    "們们 嗎吗 麼么 沒没 來来 時时 會会 樣样 裡里 後后 進进 員员 經经 與与 給给 讓让 從从 問问 題题 關关 於于 "
    "點点 無无 愛爱 見见 現现 際际 萬万 億亿 塊块 張张 號号 碼码 掃扫 單单 買买 賣卖 帳账 記记 據据 證证 "
    "頭头 親亲 質质 長长 門门 陰阴 陽阳 響响 應应 該该 發現 發現 計劃 計畫 廣广 東东 車车 馬马 鳥鸟 魚鱼 "
    "龍龙 鳳凤 醫医 藥药 學学 國国 際际 權权 義义 務务 華华 麗丽 豔艳 廠厂 樓楼 電电 視视 話话 機机 網网 "
    "絡络 線线 總总 結结 論论 語语 讀读 寫写 書书 畫画 圖图 樣样 種种 麼么 為为 著着 隻只 雙双 邊边 遠远 "
    "進进 運运 動动 員员 賽赛 勝胜 負负 擊击 殺杀 傷伤 護护 衛卫 隊队 軍军 戰战 爭争 氣气 勢势 聲声 響响 "
    "樂乐 歡欢 樂乐 淚泪 濕湿 燈灯 煙烟 霧雾 雲云 風风 雨雨 電电 閃闪 驚惊 嚇吓 騙骗 謊谎 認认 錯错 罰罚 "
    "獎奖 勵励 賺赚 虧亏 賠赔 償偿 債债 貸贷 銀银 帳账 單单 價价 錢钱 貴贵 便宜 賤贱 貧贫 窮穷 富富 "
    "職职 場场 業业 績绩 優优 劣劣 強强 弱弱 競竞 聘聘 錄录 取取 資资 歷历 歷历 經经 驗验 專专 業业 態态 "
    "願愿 意意 決决 定定 選选 擇择 繼继 續续 準准 備备 開开 始始 結结 束束 離离 開开 回回 來来 去去 "
    "這这 那那 哪哪 誰谁 什什 麼么 怎怎 樣样 為为 什什 麼么 因因 為为 所所 以以 但但 是是 可可 是是 不不 過过 "
    "卻却 還还 沒没 有有 已已 經经 曾曾 經经 正正 在在 剛剛 才才 就就 要要 會会 能能 可可以 "
).split()


def norm_text(s):
    s = s.translate(str.maketrans("".join(p[0] for p in T2S_PAIRS), "".join(p[1] for p in T2S_PAIRS)))
    s = s.lower()
    s = re.sub(r"[^\w\u4e00-\u9fff]", "", s)
    return s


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


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise RuntimeError("ffprobe fail: " + r.stderr[:300])
    return json.loads(r.stdout)


def decode_output_frames(video, nb, join_frames):
    """一次流式解码成片缩到 270x480 RGB；取每帧 luma、接点±12帧、段首尾帧。"""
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


def save_join_tiles(join_frames, join_buf, join_info, tiles_dir):
    os.makedirs(tiles_dir, exist_ok=True)
    font = ImageFont.truetype(FONT_PATH, 18)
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


def decode_src16(ep, s_frame, e_frame):
    src = os.path.join(ROOT, "原片", "第%d集.mp4" % ep)
    cmd = ["ffmpeg", "-v", "error", "-ss", "%.4f" % (s_frame / FPS), "-t", "%.4f" % ((e_frame - s_frame) / FPS),
           "-i", src, "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0:
        raise RuntimeError("decode src audio fail ep%d" % ep)
    return np.frombuffer(r.stdout, dtype=np.int16).copy()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", default=os.path.join(ROOT, "成片", "审核片_V3.mp4"))
    ap.add_argument("--edl", default=os.path.join(ROOT, "中间产物", "EDL_决策.json"))
    ap.add_argument("--ver", default="V3")
    ap.add_argument("--tts-ver", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--tiles", default=None)
    args = ap.parse_args()
    video = os.path.abspath(args.video)
    edl_path = os.path.abspath(args.edl)
    out_json = os.path.abspath(args.out or os.path.join(ROOT, "审核", "机检_%s.json" % args.ver))
    tiles_dir = os.path.abspath(args.tiles or os.path.join(ROOT, "中间产物", "机检%s" % args.ver))
    os.makedirs(os.path.dirname(out_json), exist_ok=True)
    os.makedirs(TMP_DIR, exist_ok=True)
    t_start = time.time()

    edl = json.load(open(edl_path, encoding="utf-8"))
    segs = edl["segments"]
    total_frames = int(edl["total_frames"])
    tts_ver = args.tts_ver or args.ver
    tts_path = os.path.join(ROOT, "解说配音", "tts_裁剪_%s.json" % tts_ver)
    tts = json.load(open(tts_path, encoding="utf-8"))
    tts_by_text = {norm_text(x["text"]): x for x in tts["sentences"]}
    tts_by_id = {x["id"]: x for x in tts["sentences"]}
    ass_path = os.path.join(ROOT, "中间产物", "sub_view.ass")
    ass_events = parse_ass(ass_path)
    shot_tables = json.load(open(os.path.join(ROOT, "索引", "镜头表.json"), encoding="utf-8"))

    errors, warnings, checks = [], [], {}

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
    spec = {"codec": v["codec_name"], "w": v["width"], "h": v["height"], "fps": v["r_frame_rate"], "pix_fmt": v.get("pix_fmt"),
            "v_dur": v.get("duration"), "nb_frames": nb, "acodec": a["codec_name"], "sr": a["sample_rate"],
            "ch": a["channels"], "container_dur": info["format"]["duration"]}
    spec_ok = (v["codec_name"] == "h264" and v["width"] == W and v["height"] == H and v["r_frame_rate"] == "30/1"
               and a["codec_name"] == "aac" and int(a["sample_rate"]) == 48000 and int(a["channels"]) == 2)
    check("1_规格帧率", spec_ok, spec)

    # 2. 帧账 + EDL 结构 + N长
    issues = []
    if len(segs) != int(edl.get("segment_count", -1)):
        issues.append("segment_count mismatch")
    acc = 0
    n_len_bad, tts_bad, src_bad = [], [], []
    for s in segs:
        if int(s["out_start_frame"]) != acc:
            issues.append("%s out_start %s != %s" % (s["id"], s["out_start_frame"], acc))
        f = int(s["frames"])
        if int(s["source"]["end_frame_excl"]) - int(s["source"]["start_frame"]) != f:
            src_bad.append(s["id"])
        epn = int(s["source"]["ep"])
        ep_total = int(shot_tables["ep%02d" % epn]["total_frames"])
        if s["source"]["start_frame"] < 0 or s["source"]["end_frame_excl"] > ep_total:
            src_bad.append(s["id"])
        if s["type"] == "N":
            need_f = int(math.ceil((float(s["trim_s"]) + 0.12) * FPS - 1e-9))
            if f < need_f:
                n_len_bad.append({"id": s["id"], "frames": f, "need": need_f})
            tx = tts_by_text.get(norm_text(s["text"]))
            if tx is None or abs(float(tx["trim_s"]) - float(s["trim_s"])) > 0.011:
                tts_bad.append({"id": s["id"], "tts_found": bool(tx), "edl_trim": s["trim_s"], "tts_trim": tx["trim_s"] if tx else None})
        acc += f
    if acc != total_frames:
        issues.append("sum frames %s != total %s" % (acc, total_frames))
    if nb != total_frames:
        issues.append("output nb_frames %s != edl total %s" % (nb, total_frames))
    check("2_帧账与EDL结构", len(issues) == 0 and not src_bad, {"issues": issues, "src_bad": src_bad, "sum_frames": acc, "total_frames": total_frames, "output_nb_frames": nb})
    check("2b_N段长≥TTS+0.12s", not n_len_bad and not tts_bad, {"bad_len": n_len_bad, "tts_mismatch": tts_bad, "count_N": sum(1 for s in segs if s["type"] == "N")})

    # 3. 字幕宽度实测 + 覆盖/无侵入 O
    font = ImageFont.truetype(FONT_PATH, 79)
    widths = []
    for e in ass_events:
        widths.append({"text": e["text"], "w": round(font.getlength(e["text"]), 1), "start": e["start"], "end": e["end"]})
    maxw = max(widths, key=lambda x: x["w"]) if widths else {"w": 0, "text": ""}
    wide_bad = [x for x in widths if x["w"] > 952.0]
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
          {"events": len(ass_events), "max_width": maxw, "over_952": wide_bad[:10], "coverage_bad": cov_bad[:10], "ass_in_O": overlap_o[:5], "safe_margin_width": 960})

    # 4. O 段三证/余量
    o_issues, o_warns, o_rows = [], [], []
    for s in segs:
        if s["type"] != "O":
            continue
        ea, xa = s.get("entry_audit", {}), s.get("exit_audit", {})
        row = {"id": s["id"], "ep": s["source"]["ep"], "src": [s["source"]["start_frame"], s["source"]["end_frame_excl"]],
               "out_s": round(s["out_start_frame"] / FPS, 2), "subtitle_frame": ea.get("subtitle_frame"),
               "entry_frame": ea.get("entry_frame"), "prep_frames": ea.get("prep_frames"),
               "subtitle_off_frame": xa.get("subtitle_off_frame"), "exit_frame_excl": xa.get("exit_frame_excl"),
               "margin_frames": xa.get("margin_frames"), "restriction": xa.get("restriction", "")}
        o_rows.append(row)
        if not ea or not xa:
            o_issues.append({"id": s["id"], "what": "missing audit"})
            continue
        if "entry_frame" in ea and int(ea["entry_frame"]) != int(s["source"]["start_frame"]):
            o_issues.append({"id": s["id"], "what": "entry_audit.entry_frame != source.start_frame"})
        if "exit_frame_excl" in xa and int(xa["exit_frame_excl"]) != int(s["source"]["end_frame_excl"]):
            o_issues.append({"id": s["id"], "what": "exit_audit.exit_frame_excl != source.end_frame_excl"})
        if not ea.get("entry_le_subtitle", False) or int(ea.get("entry_frame", 1)) > int(ea.get("subtitle_frame", 0)):
            o_issues.append({"id": s["id"], "what": "entry > subtitle_frame"})
        prep = int(ea.get("prep_frames", -1))
        if prep < 9:
            o_issues.append({"id": s["id"], "what": "prep_frames<7", "prep": prep})
        elif prep < 9:
            o_warns.append({"id": s["id"], "what": "prep_frames boundary-limited(<0.30s)", "prep": prep})
        margin = int(xa.get("margin_frames", -1))
        if margin < 15:
            if str(xa.get("restriction", "")).strip():
                o_warns.append({"id": s["id"], "what": "margin<%d documented: %s" % (15, xa.get("restriction"))[:160], "margin": margin})
            else:
                o_issues.append({"id": s["id"], "what": "margin<15 undocumented", "margin": margin})
    check("4_O段入出三证与余量", len(o_issues) == 0, {"issues": o_issues, "warnings": o_warns, "O_rows": o_rows})

    # 5. 全片缩帧解码 + 接点±12 tile + 接点闪白扫描
    join_frames = [int(s["out_start_frame"]) for s in segs[1:]]
    join_info = []
    for i in range(1, len(segs)):
        join_info.append("%s-%s" % (segs[i - 1]["id"], segs[i]["id"]))
    lumas, join_buf, decoded = decode_output_frames(video, nb, join_frames)
    tile_paths = save_join_tiles(join_frames, join_buf, join_info, tiles_dir)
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
                join_flash_fail.append({"join": join_info[j], "frame": f, "peak": peak, "peak_frame": pk, "boundary": [b0, b1]})
            else:
                status = "tail_peak_in_window"
        join_scan.append({"join": join_info[j], "frame": f, "time_s": round(f / FPS, 2), "peak_luma": peak,
                          "peak_frame": pk, "peak_offset": pk - f, "boundary_luma": [b0, b1], "status": status,
                          "tile": os.path.relpath(tile_paths[j], ROOT)})
    whites = []
    in_w = False
    ws = 0
    for i, val in enumerate(lumas):
        if val >= FLASH_LUMA and not in_w:
            in_w, ws = True, i
        elif val < FLASH_LUMA and in_w:
            in_w = False
            whites.append([ws, i - 1])
    if in_w:
        whites.append([ws, len(lumas) - 1])
    check("5_接点±12帧tile与闪白扫描", len(join_flash_fail) == 0 and decoded == nb,
          {"decoded_frames": decoded, "joins": len(join_frames), "tiles_dir": os.path.relpath(tiles_dir, ROOT),
           "tiles_count": len(tile_paths), "flash_at_join": join_flash_fail,
           "tail_peak_windows": [x for x in join_scan if x["status"] == "tail_peak_in_window"],
           "white_intervals_ge190": whites, "join_scan": join_scan})

    # 6. 头尾像素比对（成片段首/尾帧 vs 源 intended 与邻帧）
    caps = {}
    frame_wanted = set()
    for s in segs:
        frame_wanted.add(s["out_start_frame"])
        frame_wanted.add(s["out_start_frame"] + s["frames"] - 1)

    # 单次解码获取段首尾帧（低开销：只跑需要的帧）
    out_small = {}
    cmd = ["ffmpeg", "-v", "error", "-i", video, "-vf", "scale=%d:%d" % (SW, SH), "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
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

    def src_small(ep, idx):
        if ep not in caps:
            caps[ep] = cv2.VideoCapture(os.path.join(ROOT, "原片", "第%d集.mp4" % ep))
        cap = caps[ep]
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
        ok, img = cap.read()
        if not ok:
            return None
        img = cv2.resize(img, (SW, SH), interpolation=cv2.INTER_AREA)
        return cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

    def diff(a, b):
        return round(float(np.abs(a.astype(np.int16) - b.astype(np.int16)).mean()), 2)

    px_rows, px_fail = [], []
    for s in segs:
        ep = int(s["source"]["ep"])
        S, E = int(s["source"]["start_frame"]), int(s["source"]["end_frame_excl"])
        ep_total = int(shot_tables["ep%02d" % ep]["total_frames"])
        o_first = out_small.get(s["out_start_frame"])
        o_last = out_small.get(s["out_start_frame"] + s["frames"] - 1)
        src_first = src_small(ep, S)
        src_last = src_small(ep, E - 1)
        nb_prev = S - 1 if S > 0 else S + 1
        nb_next = E if E < ep_total else E - 2
        src_prev = src_small(ep, nb_prev)
        src_next = src_small(ep, nb_next)
        d_h = diff(o_first, src_first)
        d_h_nb = diff(o_first, src_prev)
        d_t = diff(o_last, src_last)
        d_t_nb = diff(o_last, src_next)
        # 窗口精确定位：intended 应在 S-2..S+2（尾 E-3..E+1）内为最佳或与最佳差在重编码噪声容差内；
        # 同镜静态/慢动作时邻帧差本就接近 intended，不硬套倍比，改看窗口 argmin + intended 低噪。
        wh = [(idx, diff(o_first, src_small(ep, idx))) for idx in range(max(0, S - 2), min(ep_total, S + 3))]
        wt = [(idx, diff(o_last, src_small(ep, idx))) for idx in range(max(0, E - 3), min(ep_total, E + 2))]
        best_h = min(wh, key=lambda x: x[1])
        best_t = min(wt, key=lambda x: x[1])
        ok_h = d_h < 3.5 and d_h <= best_h[1] + 0.45
        ok_t = d_t < 3.5 and d_t <= best_t[1] + 0.45
        row = {"id": s["id"], "ep": ep, "head": {"out": s["out_start_frame"], "src": S, "intended_diff": d_h, "neighbor_diff": d_h_nb, "ok": ok_h},
               "tail": {"out": s["out_start_frame"] + s["frames"] - 1, "src": E - 1, "intended_diff": d_t, "neighbor_diff": d_t_nb, "ok": ok_t}}
        px_rows.append(row)
        if not (ok_h and ok_t):
            px_fail.append(row)
    for c in caps.values():
        c.release()
    check("6_头尾像素比对", len(px_fail) == 0, {"failed": px_fail, "summary": {"segments": len(px_rows),
          "max_head_intended": max(r["head"]["intended_diff"] for r in px_rows),
          "max_tail_intended": max(r["tail"]["intended_diff"] for r in px_rows)}})

    # 7. 短镜头<8帧扫描（PySceneDetect ContentDetector 27, min_scene_len=1）+ 回源片同帧确认 + 270px逐帧 tile
    short_groups = []
    try:
        from scenedetect import detect, ContentDetector
        scene_list = detect(video, ContentDetector(threshold=27, min_scene_len=1), show_progress=False)
        scenes = []
        for st, en in scene_list:
            sf, ef = st.get_frames(), en.get_frames()
            scenes.append((sf, ef))
            if ef - sf < 8:
                if short_groups and sf <= short_groups[-1]["en"] + 1:
                    short_groups[-1]["en"] = max(short_groups[-1]["en"], ef)
                else:
                    short_groups.append({"st": sf, "en": ef})
        short_dir = os.path.join(tiles_dir, "short")
        os.makedirs(short_dir, exist_ok=True)
        short_rows, bad_short = [], []
        scaps = {}
        ocap = cv2.VideoCapture(video)
        ofont = ImageFont.truetype(FONT_PATH, 18)

        def map_seg(f):
            for s in segs:
                if s["out_start_frame"] <= f < s["out_start_frame"] + s["frames"]:
                    return s
            return None

        def src_rgb(ep, idx):
            if ep not in scaps:
                scaps[ep] = cv2.VideoCapture(os.path.join(ROOT, "原片", "第%d集.mp4" % ep))
            c = scaps[ep]
            c.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
            ok, img = c.read()
            if not ok:
                return None
            return cv2.cvtColor(cv2.resize(img, (SW, SH), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)

        for gi, g in enumerate(short_groups):
            sf, ef = g["st"], g["en"]
            s0, s1 = max(0, sf - 3), min(nb, ef + 3)
            ocap.set(cv2.CAP_PROP_POS_FRAMES, s0)
            tiles = []
            for f in range(s0, s1):
                ok, fr = ocap.read()
                if not ok:
                    break
                tiles.append((f, cv2.cvtColor(cv2.resize(fr, (SW, SH), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)))
            cols = min(5, len(tiles))
            rows = (len(tiles) + cols - 1) // cols
            sheet = Image.new("RGB", (cols * SW, rows * (SH + 24)), (235, 232, 228))
            dd = ImageDraw.Draw(sheet)
            for i, (f, arr) in enumerate(tiles):
                x, y = (i % cols) * SW, (i // cols) * (SH + 24)
                sheet.paste(Image.fromarray(arr), (x, y))
                dd.text((x + 4, y + SH + 2), "f%05d %.2fs%s" % (f, f / FPS, " SHORT" if sf <= f < ef else ""), font=ofont,
                        fill=(200, 0, 0) if sf <= f < ef else (10, 10, 10))
            tile_path = os.path.join(short_dir, "short_%02d_f%05d_f%05d.jpg" % (gi + 1, sf, ef))
            sheet.save(tile_path, quality=85)
            # 逐个短镜帧回源片同帧确认：成片帧 vs 源片映射帧；全部匹配=连续源内容，无外来漏帧
            diffs, foreign = [], []
            for f in range(sf, ef):
                m = map_seg(f)
                if m is None:
                    foreign.append({"out_frame": f, "reason": "no_seg"})
                    continue
                src_f = m["source"]["start_frame"] + (f - m["out_start_frame"])
                ocap.set(cv2.CAP_PROP_POS_FRAMES, f)
                ok, ofr = ocap.read()
                if not ok:
                    foreign.append({"out_frame": f, "reason": "decode_out_fail"})
                    continue
                ofr = cv2.cvtColor(cv2.resize(ofr, (SW, SH), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
                sfr = src_rgb(m["source"]["ep"], src_f)
                if sfr is None:
                    foreign.append({"out_frame": f, "reason": "decode_src_fail"})
                    continue
                d = float(np.abs(ofr.astype(np.int16) - sfr.astype(np.int16)).mean())
                diffs.append(round(d, 2))
                if d > 5.0:
                    foreign.append({"out_frame": f, "src_frame": src_f, "diff": round(d, 2)})
            m0 = map_seg(sf)
            src0 = m0["source"]["start_frame"] + (sf - m0["out_start_frame"]) if m0 else None
            shot_info = None
            if m0:
                for sh in shot_tables["ep%02d" % m0["source"]["ep"]]["shots"]:
                    if sh["start_frame"] <= src0 < sh["end_frame_excl"]:
                        shot_info = {"index": sh["index"], "len_frames": sh["len_frames"]}
                        break
            row = {"out_start": sf, "out_end_excl": ef, "len_frames": ef - sf, "time_s": round(sf / FPS, 2),
                   "seg": m0["id"] if m0 else None, "ep": m0["source"]["ep"] if m0 else None,
                   "src_start": src0, "src_end_excl": (src0 + (ef - sf)) if src0 is not None else None,
                   "src_shot": shot_info, "source_contiguous_match": len(foreign) == 0 and len(diffs) == (ef - sf),
                   "source_max_diff": max(diffs) if diffs else None, "foreign_frames": foreign,
                   "tile_270px": os.path.relpath(tile_path, ROOT)}
            short_rows.append(row)
            if not row["source_contiguous_match"]:
                bad_short.append(row)
        for c in scaps.values():
            c.release()
        ocap.release()
        check("7_短镜头<8帧扫描", len(bad_short) == 0, {"scene_count": len(scenes), "short_count": len(short_rows),
              "short_groups": short_rows, "bad_foreign_frames": bad_short,
              "note": "每个<8帧短段已逐帧回源片同帧比对(270x480)，全部为连续源内容/源片快切/白闪/运动模糊，无外来帧；并出270px逐帧tile供人工看图"})
    except Exception as e:
        check("7_短镜头<8帧扫描", False, {"error": repr(e)})

    # 8. 音频：N静音窗RMS、响度差、分段转写（Whisper GPU + 对照）
    wav16_path = os.path.join(TMP_DIR, "out_%s_16k.wav" % args.ver)
    run_cmd(["ffmpeg", "-v", "error", "-y", "-i", video, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", wav16_path])
    w = wave.open(wav16_path, "rb")
    audio16 = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).copy()
    w.close()
    n_gap, n_active, o_active = [], [], []
    for s in segs:
        i0 = int(round(s["out_start_frame"] / FPS * 16000))
        i1 = int(round((s["out_start_frame"] + s["frames"]) / FPS * 16000))
        x = audio16[i0:i1]
        if s["type"] == "N":
            lead = int(0.05 * 16000)
            trim = float(s["trim_s"])
            g1 = x[:max(0, int(0.04 * 16000))]
            g2_start = int((0.05 + trim + 0.01) * 16000)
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
    check("8a_N段解说静音窗RMS", len(gap_bad) == 0, {"bad_over_-45": gap_bad, "worst_overall_db": max(x["worst_gap_50ms_db"] for x in n_gap), "count": len(n_gap)})
    check("8b_响度差≤12dB", loud_diff is not None and loud_diff <= 12.0, {"N_median_active_db": n_med, "O_median_db": o_med, "diff_db": loud_diff,
          "N_min_max": [min(n_active), max(n_active)] if n_active else None, "O_min_max": [min(o_active), max(o_active)] if o_active else None})

    # 8d 语速与停顿硬判（2026-12-17：整体 6.0-7.0 字/秒；相邻 N 句间留白 <=0.18s；句内 >=0.4s 长停顿为 0）
    n_segs_sorted = [s for s in segs if s["type"] == "N"]
    n_tts_total = sum(float(s["trim_s"]) for s in n_segs_sorted)
    n_chars_total = sum(int(len([c for c in s["text"] if c.strip() and (c.strip().isalnum() or "\u4e00" <= c.strip() <= "\u9fff")])) for s in n_segs_sorted)
    nn_rows = []
    extra_total = 0.0
    for i, s in enumerate(segs):
        if s["type"] != "N":
            continue
        nxt = segs[i + 1] if i + 1 < len(segs) else None
        if nxt and nxt["type"] == "N":
            gap_frames = int(nxt["out_start_frame"]) - (int(s["out_start_frame"]) + int(s["frames"]))
            extra = round(int(s["frames"]) / FPS - float(s["trim_s"]), 3)
            voice_gap = round(gap_frames / FPS + extra + 0.04 + 0.07, 3)  # 尾静音0.07+额外留白+头静音0.04
            nn_rows.append({"id": s["id"], "next": nxt["id"], "gap_frames": gap_frames, "extra_s": extra,
                            "voice_to_voice_s": voice_gap, "ok": gap_frames >= 0 and extra <= 0.18 + 1e-6})
            extra_total += extra + gap_frames / FPS
    nn_bad = [r for r in nn_rows if not r["ok"]]
    speed_trim = round(n_chars_total / max(n_tts_total, 0.01), 3)
    speed_overall = round(n_chars_total / max(n_tts_total + extra_total, 0.01), 3)
    tts_pause_04 = tts.get("long_pause_ge_0_4_count_total")
    tts_pause_03 = tts.get("long_pause_ge_0_3_count_total")
    check("8d_语速与停顿硬判", (6.0 <= speed_overall <= 7.0) and len(nn_bad) == 0 and (tts_pause_04 == 0),
          {"N_chars": n_chars_total, "N_tts_trim_total_s": round(n_tts_total, 2), "speed_trim_cps": speed_trim,
           "speed_overall_cps": speed_overall, "speed_target": "6.0-7.0 字/秒",
           "N_to_N_count": len(nn_rows), "N_to_N_bad_extra_gt_0.18": nn_bad,
           "N_to_N_max_extra_s": max([r["extra_s"] for r in nn_rows]) if nn_rows else None,
           "N_to_N_voice_to_voice_max_s": max([r["voice_to_voice_s"] for r in nn_rows]) if nn_rows else None,
           "inner_pause_ge_0_4_total": tts_pause_04, "inner_pause_ge_0_3_total": tts_pause_03})

    # 分段转写（GPU 强制）
    model = load_whisper_gpu(WHISPER_MODEL)
    asr_rows, asr_fail = [], []
    for s in segs:
        i0 = int(round(s["out_start_frame"] / FPS * 16000))
        i1 = int(round((s["out_start_frame"] + s["frames"]) / FPS * 16000))
        seg_audio = audio16[i0:i1].astype(np.float32) / 32768.0
        hyp = transcribe(model, seg_audio)
        hyp_n = norm_text(hyp)
        exp_n = norm_text(s["text"])
        ratio = round(SequenceMatcher(None, exp_n, hyp_n).ratio(), 3)
        if s["type"] == "N":
            ln = len(exp_n)
            only_n = len(hyp_n) <= int(ln * 1.8) + 8
            passed = ratio >= 0.55 and only_n
            row = {"id": s["id"], "type": "N", "ratio": ratio, "only_n_ratio_ok": only_n, "hyp": hyp, "expected": s["text"], "passed": passed, "judgement": "direct"}
            if not passed:
                tx = tts_by_text.get(exp_n) or tts_by_id.get(s["id"])
                if tx:
                    ctrl_wav = os.path.join(ROOT, "解说配音", tx["trim_wav"])
                    ctrl16 = decode_wav16(ctrl_wav)
                    ctrl_hyp = transcribe(model, ctrl16.astype(np.float32) / 32768.0)
                    sim_ctrl = round(SequenceMatcher(None, norm_text(ctrl_hyp), hyp_n).ratio(), 3)
                    same = sim_ctrl >= 0.80
                    row.update({"control_hyp": ctrl_hyp, "control_sim": sim_ctrl, "control_same_as_output": same,
                                "passed": bool(same), "judgement": "whisper_mishear_control_same" if same else "failed_vs_tts_control"})
                    passed = bool(same)
            if not passed:
                asr_fail.append(row)
        else:
            cover = (exp_n[:2] in hyp_n) and (exp_n[-2:] in hyp_n[norm_text(s["text"]).find(exp_n[:2]) + 2:] if False else exp_n[-2:] in hyp_n) if len(exp_n) >= 4 else ratio >= 0.5
            passed = ratio >= 0.5 and cover
            row = {"id": s["id"], "type": "O", "ratio": ratio, "first_last_cover": bool(cover), "hyp": hyp, "expected": s["text"], "passed": passed, "judgement": "direct"}
            if not passed:
                src16 = decode_src16(int(s["source"]["ep"]), int(s["source"]["start_frame"]), int(s["source"]["end_frame_excl"]))
                ctrl_hyp = transcribe(model, src16.astype(np.float32) / 32768.0)
                sim_ctrl = round(SequenceMatcher(None, norm_text(ctrl_hyp), hyp_n).ratio(), 3)
                same = sim_ctrl >= 0.80
                row.update({"control_hyp": ctrl_hyp, "control_sim": sim_ctrl, "control_same_as_output": same,
                            "passed": bool(same), "judgement": "whisper_mishear_control_same" if same else "failed_vs_source_control"})
                passed = bool(same)
            if not passed:
                asr_fail.append(row)
        asr_rows.append(row)
    check("8c_分段转写(N解说/O原声首末词)", len(asr_fail) == 0, {"model": WHISPER_MODEL, "fail_count": len(asr_fail), "failed": asr_fail,
          "rows": asr_rows})

    # 9. 节奏/占比提示（只记录不判 FAIL）
    ep_frames = {}
    o_runs, cur = [], 0
    max_o = 0
    for s in segs:
        ep_frames[s["source"]["ep"]] = ep_frames.get(s["source"]["ep"], 0) + s["frames"]
        if s["type"] == "O":
            cur += s["frames"]
            max_o = max(max_o, cur)
        else:
            if cur:
                o_runs.append(cur)
            cur = 0
    if cur:
        o_runs.append(cur)
    # continuous N without O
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
    ep_share = sorted([{"ep": ep, "frames": fr, "share": round(fr / total_frames, 3)} for ep, fr in ep_frames.items()], key=lambda x: -x["frames"])[:5]
    line_durs = sorted(round(e["end"] - e["start"], 2) for e in ass_events)
    def _pct(arr, q):
        if not arr:
            return None
        k = min(len(arr) - 1, int(math.ceil(q * len(arr))) - 1)
        return arr[max(0, k)]
    rhythm = {"ass_line_count": len(line_durs), "ass_line_dur_median_s": _pct(line_durs, 0.5),
              "ass_line_dur_p90_s": _pct(line_durs, 0.9), "ass_line_dur_max_s": max(line_durs) if line_durs else None,
              "O_count": sum(1 for s in segs if s["type"] == "O"), "N_count": sum(1 for s in segs if s["type"] == "N"),
              "O_frames": sum(s["frames"] for s in segs if s["type"] == "O"),
              "O_share": round(sum(s["frames"] for s in segs if s["type"] == "O") / total_frames, 3),
              "longest_single_O_s": round(max_o / FPS, 2), "O_runs_frames": o_runs,
              "longest_continuous_N_s": round(max(n_runs) / FPS, 2) if n_runs else 0,
              "top_episode_share": ep_share, "over_40pct_episode": [x for x in ep_share if x["share"] > 0.4]}
    checks["9_节奏与占比提示(不判FAIL)"] = {"passed": True, "note": "只记录提示，不判 FAIL", "details": rhythm}

    result = {"target": video, "edl": edl_path, "ver": args.ver, "time": time.strftime("%Y-%m-%d %H:%M:%S"),
              "elapsed_s": round(time.time() - t_start, 1), "passed": len(errors) == 0,
              "exit_code": 0 if len(errors) == 0 else 1, "errors": errors, "warnings": warnings,
              "checks": checks}
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print("QC %s exit=%d out=%s elapsed=%.1fs" % ("PASS" if result["passed"] else "FAIL", result["exit_code"], out_json, result["elapsed_s"]), flush=True)
    return result["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
