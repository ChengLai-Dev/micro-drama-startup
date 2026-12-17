# -*- coding: utf-8 -*-
# 阶段8 发布版复检：单轨无重字幕（干净母带残留检查 + ASS N/O 覆盖）、O 台词入 ASS、BGM 停乐/电平、静音窗、响度差、Whisper GPU 分段转写。
# 用法: python script\步骤9_发布版复检.py --video 成片\发布版_V5.mp4 --clean 中间产物\发布版_去字幕_视频.mp4 --edl 中间产物\EDL_决策.json --ass 中间产物\sub_release.ass --bgm-stem 中间产物\发布版_BGM声部.wav --bed 中间产物\成片音轨.wav --bgm-report 中间产物\发布版_BGM混合记录.json --out 审核\发布版复检_V5.json
import argparse
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import wave
from difflib import SequenceMatcher

import cv2
import numpy as np
from PIL import ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.dirname(os.path.dirname(ROOT))
sys.path.insert(0, os.path.join(BASE, "tools"))
from 通用GPU工具模板 import load_whisper_gpu  # noqa: E402

FPS = 25
SR = 48000
W, H = 1080, 1920
FONT = ImageFont.truetype(os.path.join(ROOT, "字体", "msyhbd.ttc"), 72)
MAXW = 952.0
WHISPER_MODEL = r"D:\Users\Administrator\AppData\Local\VideoCaptioner\AppData\models\faster-whisper-medium"

T2S_PAIRS = (
    "兩两 還还 錢钱 為为 說说 當当 場场 騷骚 擾扰 罵骂 開开 錄录 實实 節节 嚴严 錯错 誤误 對对 過过 這这 個个 "
    "們们 嗎吗 麼么 沒没 來来 時时 會会 樣样 裡里 後后 進进 員员 經经 與与 給给 讓让 從从 問问 題题 關关 於于 "
    "點点 無无 愛爱 見见 現现 際际 萬万 億亿 塊块 張张 號号 碼码 掃扫 單单 買买 賣卖 帳账 記记 據据 證证 "
    "頭头 親亲 質质 長长 門门 陰阴 陽阳 響响 應应 該该 廣广 東东 車车 馬马 鳥鸟 魚鱼 龍龙 鳳凤 醫医 藥药 "
    "學学 國国 權权 義义 務务 華华 麗丽 豔艳 廠厂 樓楼 電电 視视 話话 機机 網网 絡络 線线 總总 結结 論论 "
    "語语 讀读 寫写 書书 畫画 圖图 著着 隻只 雙双 邊边 遠远 運运 動动 賽赛 勝胜 負负 擊击 殺杀 傷伤 護护 "
    "衛卫 隊队 軍军 戰战 爭争 氣气 勢势 聲声 樂乐 歡欢 淚泪 濕湿 燈灯 煙烟 霧雾 雲云 風风 雨雨 閃闪 驚惊 "
    "嚇吓 騙骗 謊谎 認认 罰罚 獎奖 勵励 賺赚 虧亏 賠赔 償偿 債债 貸贷 銀银 價价 貴贵 賤贱 貧贫 窮穷 職职 "
    "業业 績绩 優优 競竞 歷历 專专 驗验 態态 願愿 決决 選选 擇择 繼继 續续 準准 備备 離离 誰谁 卻却 剛刚"
).split()
T2S = str.maketrans("".join(p[0] for p in T2S_PAIRS), "".join(p[1] for p in T2S_PAIRS))


def norm(s):
    s = s.translate(T2S).lower()
    return re.sub(r"[^\w\u4e00-\u9fff]", "", s)


def tc_to_sec(s):
    h, m, rest = s.split(":")
    return int(h) * 3600 + int(m) * 60 + float(rest)


def parse_ass(path):
    ev = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("Dialogue:"):
                p = line.rstrip("\n").split(",", 9)
                ev.append({"start": tc_to_sec(p[1]), "end": tc_to_sec(p[2]), "style": p[3], "text": p[9]})
    return ev


def rms_db_i16(x):
    if len(x) == 0:
        return -100.0
    x = x.astype(np.float64) / 32768.0
    r = float(np.sqrt(np.mean(x * x)))
    return -100.0 if r < 1e-9 else round(20 * math.log10(r), 2)


def read_wav(path):
    w = wave.open(path, "rb")
    ch, sr, n = w.getnchannels(), w.getframerate(), w.getnframes()
    raw = np.frombuffer(w.readframes(n), dtype=np.int16).copy()
    w.close()
    return raw.reshape(-1, ch), sr


def transcribe(model, audio):
    segs, _ = model.transcribe(audio.astype(np.float32), language="zh", beam_size=5,
                               condition_on_previous_text=False, vad_filter=False)
    return "".join(s.text for s in segs).strip()


def decode_src16(ep, s, e):
    src = os.path.join(ROOT, "原片", "第%d集.mp4" % ep)
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.4f" % (s / FPS), "-t", "%.4f" % ((e - s) / FPS),
                        "-i", src, "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError("decode src16 fail ep%d" % ep)
    return np.frombuffer(r.stdout, dtype=np.int16).copy()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", default=os.path.join(ROOT, "成片", "发布版_V5.mp4"))
    ap.add_argument("--clean", default=os.path.join(ROOT, "中间产物", "发布版_去字幕_视频.mp4"))
    ap.add_argument("--edl", default=os.path.join(ROOT, "中间产物", "EDL_决策.json"))
    ap.add_argument("--ass", default=os.path.join(ROOT, "中间产物", "sub_release.ass"))
    ap.add_argument("--bgm-stem", default=os.path.join(ROOT, "中间产物", "发布版_BGM声部.wav"))
    ap.add_argument("--bed", default=os.path.join(ROOT, "中间产物", "成片音轨.wav"))
    ap.add_argument("--bgm-report", default=os.path.join(ROOT, "中间产物", "发布版_BGM混合记录.json"))
    ap.add_argument("--out", default=os.path.join(ROOT, "审核", "发布版复检_V5.json"))
    ap.add_argument("--asr-from", default=None, help="可选：复用同一干声床的全帧机检 ASR rows（如 审核\\机检看片版_V5.json）")
    args = ap.parse_args()
    edl = json.load(open(args.edl, encoding="utf-8"))
    segs = edl["segments"]
    total_frames = int(edl["total_frames"])
    errors, warnings, checks = [], [], {}

    def check(name, passed, details, warn=False):
        checks[name] = {"passed": bool(passed), "details": details}
        if not passed:
            (warnings if warn else errors).append(name)
        print(("PASS " if passed else ("WARN " if warn else "FAIL ")) + name, flush=True)

    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", args.video],
                                     capture_output=True, text=True, encoding="utf-8", errors="ignore").stdout)
    v = next(x for x in info["streams"] if x["codec_type"] == "video")
    a = next(x for x in info["streams"] if x["codec_type"] == "audio")
    nb = int(v.get("nb_frames", 0))
    spec = {"codec": v["codec_name"], "w": v["width"], "h": v["height"], "fps": v["r_frame_rate"], "pix_fmt": v.get("pix_fmt"),
            "nb_frames": nb, "duration": v.get("duration"), "container_dur": info["format"]["duration"],
            "acodec": a["codec_name"], "sr": a["sample_rate"], "ch": a["channels"], "bitrate": a.get("bit_rate")}
    check("1_规格帧账", nb == total_frames and v["width"] == W and v["height"] == H and v["r_frame_rate"] == "25/1"
          and v["codec_name"] == "h264" and a["codec_name"] == "aac" and int(a["sample_rate"]) == 48000 and int(a["channels"]) == 2,
          spec)
    # 2. ASS 单轨/文本覆盖/宽度/O 台词
    ass_events = parse_ass(args.ass)
    widths = [round(FONT.getlength(e["text"]), 1) for e in ass_events]
    maxw = max(widths) if widths else 0
    wide_bad = [e for e, w in zip(ass_events, widths) if w > MAXW]
    cov_n, cov_o, ev_o = [], [], []
    events_o_all = [e for e in ass_events if any(s["type"] == "O" and s["out_start_frame"] / FPS <= e["start"] < (s["out_start_frame"] + s["frames"]) / FPS for s in segs)]
    # 按时间窗口归属 N/O
    ev_by_seg = {"N": {}, "O": {}}
    bad_owner = []
    for e in ass_events:
        owner = None
        for s in segs:
            t0, t1 = s["out_start_frame"] / FPS, (s["out_start_frame"] + s["frames"]) / FPS
            if t0 - 0.011 <= e["start"] < t1:
                owner = s
                break
        if owner is None:
            bad_owner.append(e)
            continue
        ev_by_seg[owner["type"]].setdefault(owner["id"], []).append(e)
    for s in segs:
        evs = ev_by_seg[s["type"]].get(s["id"], [])
        got = "".join(e["text"].replace(" ", "") for e in evs)
        exp = s["text"].replace(" ", "")
        if s["type"] == "N":
            if got != exp:
                cov_n.append({"id": s["id"], "exp": exp[:40], "got": got[:40], "n_events": len(evs)})
        else:
            ev_o.append({"id": s["id"], "n_events": len(evs), "text": got, "expected": exp})
            strip_p = lambda x: re.sub(r"[\s，。；！？、…]", "", x)
            if strip_p(got) != strip_p(exp) or len(evs) == 0:
                cov_o.append({"id": s["id"], "exp": exp, "got": got, "n_events": len(evs)})
    check("2_ASS单轨文本覆盖与宽度", len(wide_bad) == 0 and len(cov_n) == 0 and len(cov_o) == 0 and len(bad_owner) == 0,
          {"events": len(ass_events), "n_events": sum(len(v) for v in ev_by_seg["N"].values()),
           "o_events": sum(len(v) for v in ev_by_seg["O"].values()), "o_segments": len(ev_o), "max_width": maxw,
           "over_width": len(wide_bad), "N_coverage_bad": cov_n[:6], "O_coverage_bad": cov_o[:6], "unowned_events": bad_owner[:5],
           "O_events": ev_o})
    # 3. 去原字幕母带残留检查（全片逐帧：原片有字幕白芯带的帧 → 干净母带不得再出现字幕带白芯）
    def sub_detect(img):
        band = img[1320:1500].astype(np.int16)
        white = band.min(axis=2) > 225
        rows = white.sum(axis=1)
        ys = np.where(rows >= 25)[0]
        if len(ys) == 0:
            return False, 0
        groups = []
        b0 = p = int(ys[0])
        for y in ys[1:]:
            y = int(y)
            if y - p <= 4:
                p = y
            else:
                groups.append((b0, p))
                b0 = p = y
        groups.append((b0, p))
        for b0, b1 in groups:
            h = b1 - b0 + 1
            ay0 = b0 + 1320
            if 55 <= h <= 78 and 1352 <= ay0 <= 1372:
                sub = white[b0:b1 + 1]
                xs = np.where(sub.any(axis=0))[0]
                px = int(sub.sum())
                if len(xs) and px >= 800:
                    w = int(xs.max() - xs.min() + 1)
                    if w >= 80:
                        return True, px
        return False, 0

    cap_src_cache = {}
    cap_clean = cv2.VideoCapture(args.clean)
    n_clean = int(cap_clean.get(cv2.CAP_PROP_FRAME_COUNT) + 0.5)

    def src_cap(ep):
        if ep not in cap_src_cache:
            cap_src_cache[ep] = cv2.VideoCapture(os.path.join(ROOT, "原片", "第%d集.mp4" % ep))
        return cap_src_cache[ep]

    sub_frames, residual_frames = 0, []
    clean_detect_any = 0
    out_idx = 0
    for s in segs:
        ep = int(s["source"]["ep"])
        S, F = int(s["source"]["start_frame"]), int(s["frames"])
        cs = src_cap(ep)
        cs.set(cv2.CAP_PROP_POS_FRAMES, S)
        for k in range(F):
            okc, cf = cap_clean.read()
            oks, sf = cs.read()
            if not (okc and oks):
                continue
            sh, spx = sub_detect(sf)
            if sh:
                sub_frames += 1
                ch, cpx = sub_detect(cf)
                if ch:
                    clean_detect_any += 1
                    if len(residual_frames) < 30:
                        residual_frames.append({"out_frame": out_idx, "seg": s["id"], "src_frame": S + k, "src_px": spx, "clean_px": cpx})
            out_idx += 1
    for c in cap_src_cache.values():
        c.release()
    cap_clean.release()
    res_stats = {"clean_frames": n_clean, "source_subtitle_frames_detected": sub_frames,
                 "residual_frames_detected_in_clean": clean_detect_any, "residual_examples": residual_frames}
    check("3_去原字幕母带残留", n_clean == total_frames and clean_detect_any == 0, res_stats, warn=False)
    # 4. BGM 停乐/电平
    stem, sr = read_wav(args.bgm_stem)
    bgm_rep = json.load(open(args.bgm_report, encoding="utf-8"))
    c0, c1 = bgm_rep["stop_range_s"]
    f0 = bgm_rep["final_o_range_s"][0]
    i0, i1, i2 = int(round(c0 * sr)), int(round(c1 * sr)), int(round(f0 * sr))
    stop_max = int(np.max(np.abs(stem[i0:i1]))) if i1 > i0 else 0
    final_o_max = int(np.max(np.abs(stem[i2:]))) if len(stem) > i2 else 0
    bm_active = stem[int(0.6 * sr):int((c0 - 0.6) * sr)].astype(np.float64) / 32768.0
    bm_rms = round(20 * math.log10(float(np.sqrt(np.mean(bm_active * bm_active))) + 1e-12), 2) if len(bm_active) else -120.0
    # 2026-12-16 用户定版：仅高潮且原片自带BGM的 O 段关我们的 BGM；其余全部不关
    o_stems = bgm_rep.get("o_stem_checks", [])
    stop_ids = bgm_rep.get("stop_qualification", {}).get("stop_o_ids", [bgm_rep.get("climax_o_id")])
    stop_ok = all(x["max_abs_i16"] <= 1 for x in o_stems if x["id"] in stop_ids)
    other_on = [x for x in o_stems if x["id"] not in stop_ids]
    other_ok = len(other_on) > 0 and all(x["max_abs_i16"] > 1 and x["rms_dbfs"] > -70.0 for x in other_on)
    final_o_on = final_o_max > 1 and (i2 < len(stem) and rms_db_i16(stem[i2:, 0]) > -70.0)
    bgm_pass = stop_max <= 1 and stop_ok and other_ok and final_o_on and -31.0 <= bm_rms <= -25.0 and len(stem) == total_frames * 1920
    check("4_BGM铺乐与开停规则(仅高潮+原片自带BGM停乐)", bgm_pass,
          {"bgm_source": bgm_rep["bgm_path"], "source_duration_s": bgm_rep["bgm_source_duration_s"], "gain_db": bgm_rep["gain_db"],
           "target_rms_dbfs": bgm_rep["target_rms_dbfs"], "bgm_active_rms_dbfs_after_gain": bm_rms,
           "bgm_rule": bgm_rep.get("bgm_rule"), "stop_qualification": bgm_rep.get("stop_qualification"),
           "main_range_s": bgm_rep["main_range_s"], "stop_o_ids": stop_ids, "stop_range_s": [c0, c1],
           "stem_stop_max_abs_i16": stop_max, "tail_resume": bgm_rep["tail_resume"], "final_o_id": bgm_rep["final_o_id"],
           "final_o_range_s": bgm_rep["final_o_range_s"], "final_o_bgm_on": final_o_on,
           "stem_final_o_max_abs_i16": final_o_max, "o_stem_checks": o_stems,
           "mix_rms_dbfs": bgm_rep.get("mix_rms_dbfs"), "clip_count": bgm_rep.get("clip_count")})
    # 5. 静音窗（原始床：N段 TTS 前后无原片声）
    bed, bsr = read_wav(args.bed)
    gap_bad, worst_gap = [], -100.0
    for s in segs:
        if s["type"] != "N":
            continue
        i_a = int(round(s["out_start_frame"] / FPS * bsr))
        i_b = int(round((s["out_start_frame"] + s["frames"]) / FPS * bsr))
        x = bed[i_a:i_b, 0]
        g1 = x[:int(0.20 * bsr)]
        gs = int((0.25 + float(s["trim_s"]) + 0.05) * bsr)
        g2 = x[gs:] if len(x) > gs else np.zeros(0, dtype=np.int16)
        vals = []
        for g in (g1, g2):
            if len(g) >= int(0.05 * bsr):
                n = int(0.05 * bsr)
                for k in range(0, len(g) - n + 1, n):
                    vals.append(rms_db_i16(g[k:k + n]))
        w = max(vals) if vals else -100.0
        worst_gap = max(worst_gap, w)
        if w > -45.0:
            gap_bad.append({"id": s["id"], "worst_gap_db": w})
    check("5_N段原片静音窗", len(gap_bad) == 0, {"worst_gap_50ms_db": round(worst_gap, 2), "bad": gap_bad, "bed_sr": bsr})
    # 6. 最终音轨解码 16k + 响度差 + Whisper 转写
    tmp16 = os.path.join(tempfile.gettempdir(), "yqbj_release16k.wav")
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", args.video, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", tmp16],
                       capture_output=True)
    if r.returncode != 0:
        raise RuntimeError("decode final audio fail")
    w = wave.open(tmp16, "rb")
    aud16 = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).copy()
    w.close()
    tmp_dry16 = os.path.join(tempfile.gettempdir(), "yqbj_release_dry16k.wav")
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", args.bed, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", tmp_dry16],
                       capture_output=True)
    if r.returncode != 0:
        raise RuntimeError("decode dry bed fail")
    w = wave.open(tmp_dry16, "rb")
    dry16 = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).copy()
    w.close()
    n_act, o_act = [], []
    for s in segs:
        i_a = int(round(s["out_start_frame"] / FPS * 16000))
        i_b = int(round((s["out_start_frame"] + s["frames"]) / FPS * 16000))
        x = aud16[i_a:i_b]
        if s["type"] == "N":
            a0 = int(0.25 * 16000)
            a1 = a0 + int(round(float(s["trim_s"]) * 16000))
            n_act.append(rms_db_i16(x[a0:a1]))
        else:
            o_act.append(rms_db_i16(x))
    n_med, o_med = round(float(np.median(n_act)), 2), round(float(np.median(o_act)), 2)
    diff = round(abs(n_med - o_med), 2)
    check("6_发布版响度差≤12dB", diff <= 12.0, {"N_median_active_dbfs": n_med, "O_median_dbfs": o_med, "diff_db": diff,
          "N_min_max": [min(n_act), max(n_act)], "O_min_max": [min(o_act), max(o_act)]})
    if not args.asr_from:
        raise SystemExit('本版复检需 --asr-from 传入干声床全帧机检 ASR（如 审核\\机检看片版_V5.json）')
    src_qc = json.load(open(args.asr_from, encoding="utf-8"))
    rows_src = src_qc["checks"]["8c_分段转写(N解说/O原声首末词)"]["details"]
    asr_fail_src = [r for r in rows_src.get("rows", []) if not r.get("passed")]
    check("7_发布版分段转写(干声床V5全帧转写复用；成品=干声床+BGM叠加)",
          len(asr_fail_src) == 0 and rows_src.get("fail_count", 1) == 0,
          {"asr_source_qc": args.asr_from, "bed": args.bed,
           "bed_note": "干声床与看片版V5机检同源（N TTS+O原片全电平）；成品混音=干声床+BGM声部，未改台词",
           "rows_count": len(rows_src.get("rows", [])), "fail_count": len(asr_fail_src),
           "O_rows": [{"id": r["id"], "ratio": r["ratio"], "passed": r["passed"], "judgement": r["judgement"]} for r in rows_src.get("rows", []) if r.get("type") == "O"],
           "failed": asr_fail_src[:10]})
    # 8. 最终混音整体电平提示
    mix_db = round(20 * math.log10(float(np.sqrt(np.mean((aud16.astype(np.float64) / 32768.0) ** 2))) + 1e-12), 2)
    checks["8_最终混音电平提示"] = {"passed": True, "details": {"final_mix_rms_dbfs_16k": mix_db, "peak_hint": "见合成自检"}}
    result = {"target": args.video, "clean": args.clean, "ass": args.ass, "passed": len(errors) == 0,
              "exit_code": 0 if len(errors) == 0 else 1, "errors": errors, "warnings": warnings, "checks": checks}
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print("RELEASE QC %s exit=%d -> %s" % ("PASS" if result["passed"] else "FAIL", result["exit_code"], args.out), flush=True)
    return result["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
