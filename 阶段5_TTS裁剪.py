# -*- coding: utf-8 -*-
# TTS 裁剪：去掉 TTS 自带首尾静音（IndexTTS/edge-tts 通用；通用：--drama-dir/DRAMA_DIR 定位剧工作区），输出有效语音 wav + 实测时长 + 句内停顿实测
# 2026-12-17 对标参考片语速节奏：句内 ≥0.08s 停顿计数/总时长、≥0.3s/≥0.4s 长停顿单列，写入 json 供阶段 7 机检
# 2026-12-19 语速口径（阈值与计数口径统一由 tools\剧配置.py 提供）：
#   ① 唯一语速硬门：发声速度 6.9–7.2 字/秒（=音节数 ÷ Σ(trim_s − 句内 ≥0.08s 停顿)；硬上限 7.2，超即 FAIL）
#   ② 沿用 2026-12-18：逐句发声速度中位 ≤7.4、p90 ≤7.8；句内 ≥0.4s 人为长停顿 0 处
#   ③ 含停顿整体语速、句内停顿占比**只记录**（写进审核说明供用户判断），不判 FAIL、不回改、
#      不用于调 duration_factor——2026-12-19 用户定版：用户本人是「跟不跟得上」的第一道关，
#      不对创作内容设量化硬门（这些数会反向约束 `/` 停顿标记数量与句长）
#   计数口径＝送读音节数（数字按中文读法、<字|PINYIN> 计 1、空格/标点不计），不再用 len(text)
# 用法: python 阶段5_TTS裁剪.py --drama-dir 工作区\<剧名> --ver V2
# 输入: <剧>\解说配音\tts_实测_<ver>.json + Nxxx_norm.wav
# 输出: 解说配音\Nxxx_trim.wav（48k stereo）、解说配音\tts_裁剪_<ver>.json（含 voiced/overall 双门判定）
import argparse
import json
import os
import re
import sys
import wave

import numpy as np

REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
if os.path.join(REPO_ROOT, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(REPO_ROOT, "tools"))
from 剧配置 import (resolve_drama_dir, find_repo_root, count_syllables,  # noqa: E402
                    VOICED_MIN_CPS, VOICED_MAX_CPS, OVERALL_MIN_CPS, OVERALL_MAX_CPS,
                    OVERALL_HARD_GATE, SENTENCE_MEDIAN_MAX, SENTENCE_P90_MAX,
                    INNER_PAUSE_SHARE_WARN)

try:
    REPO_ROOT = find_repo_root()
except SystemExit:
    pass

THR_DB = -40.0
WIN_S = 0.01
KEEP_HEAD_S = 0.04
KEEP_TAIL_S = 0.07
EDGE_IGNORE_S = 0.09


def percentile(values, p):
    vals = sorted(values)
    if not vals:
        return 0.0
    k = (len(vals) - 1) * p
    f = int(k)
    c = min(f + 1, len(vals) - 1)
    return vals[f] + (vals[c] - vals[f]) * (k - f)


def measure_inner_pauses(db, head_s, tail_s, min_s=0.08):
    """统计裁剪后语音内部（去掉首尾 EDGE_IGNORE_S）连续静音段：返回按 min_s 阈值过滤的时长列表（秒）。"""
    quiet = db < THR_DB
    runs = []
    i = 0
    n = len(quiet)
    while i < n:
        if quiet[i]:
            j = i
            while j < n and quiet[j]:
                j += 1
            a = i * WIN_S
            b = j * WIN_S
            if a > head_s + EDGE_IGNORE_S and b < tail_s - EDGE_IGNORE_S and (b - a) >= min_s:
                runs.append(round(b - a, 3))
            i = j
        else:
            i += 1
    return runs


def resolve_ver(voice_dir, arg):
    """--ver 显式给定时原样用；否则取 tts_实测_V<N>.json 里 N 最大者。"""
    if arg:
        return arg
    cands = []
    if os.path.isdir(voice_dir):
        for n in os.listdir(voice_dir):
            m = re.match(r"^tts_实测_V(\d+)\.json$", n)
            if m:
                cands.append((int(m.group(1)), "V%s" % m.group(1)))
    if not cands:
        raise SystemExit("[TTS裁剪] %s 里没有 tts_实测_V<N>.json（先跑 阶段5_TTS生成.py，或用 --ver 指定）" % voice_dir)
    ver = max(cands)[1]
    print("未指定 --ver，自动选用最新实测：%s" % ver, flush=True)
    return ver


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--drama-dir", default=None, help="剧工作区（默认 DRAMA_DIR / 当前剧）")
    ap.add_argument("--ver", default=None, help="TTS 实测版本（默认取 tts_实测_V<N>.json 里 N 最大者）")
    args = ap.parse_args(argv)
    drama_dir = resolve_drama_dir(args.drama_dir, script_file=__file__, repo_root=REPO_ROOT)
    voice_dir = os.path.join(drama_dir, "解说配音")
    ver = resolve_ver(voice_dir, args.ver)
    in_path = os.path.join(voice_dir, "tts_实测_%s.json" % ver)
    if not os.path.isfile(in_path):
        raise SystemExit("找不到 TTS 实测结果: %s（先跑 阶段5_TTS生成.py）" % in_path)
    with open(in_path, encoding="utf-8") as f:
        d = json.load(f)
    sentences = d.get("sentences") or []
    if not sentences:
        raise SystemExit(
            "[TTS裁剪] %s 的 sentences 为空（上游 阶段5_TTS生成.py 没解析到逐句表），拒绝产出 count=0 的裁剪结果。"
            % in_path)
    out = []
    total_trim = 0.0
    total_raw = 0.0
    for s in sentences:
        src = os.path.join(voice_dir, s["norm_wav"])
        if not os.path.isfile(src):
            raise SystemExit("[TTS裁剪] 缺归一化音频 %s（%s 句 %s）" % (src, os.path.basename(in_path), s.get("id")))
        w = wave.open(src, "rb")
        if w.getsampwidth() != 2:
            raise SystemExit("[TTS裁剪] %s 不是 16bit PCM（sampwidth=%d）" % (src, w.getsampwidth()))
        sr = w.getframerate()
        ch = w.getnchannels()
        raw = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        raw = raw.reshape(-1, ch)
        w.close()
        mono = raw.astype(np.float32).mean(axis=1) / 32768.0
        n = int(sr * WIN_S)
        nwin = len(mono) // n
        rms = np.sqrt(np.mean(mono[:nwin * n].reshape(nwin, n) ** 2, axis=1))
        db = 20 * np.log10(rms + 1e-9)
        idx = np.where(db > THR_DB)[0]
        if len(idx) == 0:
            raise RuntimeError("no voice detected: %s" % s["id"])
        head_s = max(0.0, idx[0] * WIN_S - KEEP_HEAD_S)
        tail_s = min(len(mono) / sr, (idx[-1] + 1) * WIN_S + KEEP_TAIL_S)
        i0 = int(round(head_s * sr))
        i1 = int(round(tail_s * sr))
        seg = raw[i0:i1]
        out_wav = "%s_trim.wav" % s["id"]
        ww = wave.open(os.path.join(voice_dir, out_wav), "wb")
        ww.setnchannels(ch)
        ww.setsampwidth(2)
        ww.setframerate(sr)
        ww.writeframes(seg.tobytes())
        ww.close()
        trim_s = round(len(seg) / sr, 3)
        total_trim += trim_s
        total_raw += s["dur_s"]
        pauses_08 = measure_inner_pauses(db, head_s, tail_s, 0.08)
        pauses_03 = [p for p in pauses_08 if p >= 0.3]
        pauses_04 = [p for p in pauses_08 if p >= 0.4]
        inner_s = round(sum(pauses_08), 3)
        voiced_s = max(0.01, round(trim_s - inner_s, 3))
        syl = s.get("syllables")
        syl_notes = []
        if syl is None:
            syl, syl_notes = count_syllables(s["text"])
        out.append({
            "id": s["id"], "num": s["num"], "text": s["text"],
            "chars": s["chars"], "syllables": syl,
            "raw_dur_s": s["dur_s"],
            "lead_cut_s": round(head_s, 3),
            "tail_cut_s": round(len(mono) / sr - tail_s, 3),
            "trim_s": trim_s,
            "trim_wav": out_wav,
            "chars_per_s": round(syl / max(trim_s, 0.01), 2),
            "inner_pause_count": len(pauses_08),
            "inner_pause_s": inner_s,
            "voiced_s": voiced_s,
            "voiced_chars_per_s": round(syl / voiced_s, 2),
            "long_pause_ge_0_3_count": len(pauses_03),
            "long_pause_ge_0_3_s": round(sum(pauses_03), 3),
            "long_pause_ge_0_4_count": len(pauses_04),
            "long_pause_ge_0_4_s": round(sum(pauses_04), 3),
        })
        if syl_notes:
            out[-1]["syllable_notes"] = sorted(set(syl_notes))
        print("%s raw=%.2f trim=%.2f overall=%.2f voiced=%.2f pauses=%d/%.2fs long>=0.4=%d %s" % (
            s["id"], s["dur_s"], trim_s, out[-1]["chars_per_s"], out[-1]["voiced_chars_per_s"],
            len(pauses_08), sum(pauses_08), len(pauses_04), s["text"]), flush=True)
    chars_total = sum(x["chars"] for x in out)
    syl_total = sum(x["syllables"] for x in out)
    voiced_total = sum(x["voiced_s"] for x in out)
    voiced_rate = syl_total / max(voiced_total, 0.01)
    overall_rate = syl_total / max(total_trim, 0.01)
    vrates = [x["voiced_chars_per_s"] for x in out]
    voiced_median = percentile(vrates, 0.5)
    voiced_p90 = percentile(vrates, 0.9)
    inner_pause_total = sum(x["inner_pause_s"] for x in out)
    pause_share = inner_pause_total / max(total_trim, 0.01)
    pause_04_total = sum(x["long_pause_ge_0_4_count"] for x in out)
    voiced_pass = (VOICED_MIN_CPS <= voiced_rate <= VOICED_MAX_CPS
                   and voiced_median <= SENTENCE_MEDIAN_MAX and voiced_p90 <= SENTENCE_P90_MAX)
    overall_in_ref = OVERALL_MIN_CPS <= overall_rate <= OVERALL_MAX_CPS   # 仅记录，不判 FAIL
    pause_pass = pause_04_total == 0
    res = {
        "ver": ver, "count": len(out),
        "raw_total_s": round(total_raw, 2),
        "trim_total_s": round(total_trim, 2),
        "chars_total": chars_total,
        "syllables_total": syl_total,
        "count_rule": "送读音节数（数字按中文读法、<字|PINYIN> 计 1、空格/标点不计）",
        "inner_pause_count_total": sum(x["inner_pause_count"] for x in out),
        "inner_pause_s_total": round(inner_pause_total, 3),
        "inner_pause_share": round(pause_share, 4),
        "inner_pause_share_warn": pause_share > INNER_PAUSE_SHARE_WARN,
        "voiced_total_s": round(voiced_total, 3),
        "voiced_chars_per_s_total": round(voiced_rate, 2),
        "voiced_chars_per_s_sentence_median": round(voiced_median, 2),
        "voiced_chars_per_s_sentence_p90": round(voiced_p90, 2),
        "voiced_limits": {"total_min": VOICED_MIN_CPS, "total_max": VOICED_MAX_CPS,
                          "sentence_median_max": SENTENCE_MEDIAN_MAX, "sentence_p90_max": SENTENCE_P90_MAX},
        "voiced_verdict": "PASS" if voiced_pass else "FAIL",
        # 含停顿整体语速：只记录（写进审核说明供用户判断），不判 FAIL、不回改、不用于调 duration_factor
        "overall_chars_per_s": round(overall_rate, 2),
        "overall_ref_range": {"min": OVERALL_MIN_CPS, "max": OVERALL_MAX_CPS,
                              "hard_gate": OVERALL_HARD_GATE,
                              "note": "参考片 5 部实测 6.45–7.07；仅记录，不判 FAIL"},
        "overall_in_ref_range": overall_in_ref,
        "long_pause_ge_0_3_count_total": sum(x["long_pause_ge_0_3_count"] for x in out),
        "long_pause_ge_0_3_s_total": round(sum(x["long_pause_ge_0_3_s"] for x in out), 3),
        "long_pause_ge_0_4_count_total": pause_04_total,
        "long_pause_ge_0_4_s_total": round(sum(x["long_pause_ge_0_4_s"] for x in out), 3),
        "verdict": "PASS" if (voiced_pass and pause_pass) else "FAIL",
        # 旧字段保留
        "avg_chars_per_s": round(overall_rate, 2),
        "sentences": out,
    }
    with open(os.path.join(voice_dir, "tts_裁剪_%s.json" % ver), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print("TOTAL raw=%.1fs trim=%.1fs count=%d | VOICED %.2f c/s (median %.2f, p90 %.2f) => %s | 含停顿整体 %.2f c/s（只记录，参考片 6.45–7.07，%s）| 句内停顿占比 %.1f%% | long>=0.4s %d | 总判定 %s" % (
        total_raw, total_trim, len(out), voiced_rate, voiced_median, voiced_p90,
        res["voiced_verdict"], overall_rate, "在参考区间内" if overall_in_ref else "偏离参考区间，仅提示",
        pause_share * 100, pause_04_total, res["verdict"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
