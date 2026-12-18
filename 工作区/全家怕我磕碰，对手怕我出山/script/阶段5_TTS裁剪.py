# -*- coding: utf-8 -*-
# TTS 裁剪：去掉 TTS 自带首尾静音（IndexTTS/edge-tts 通用），输出有效语音 wav + 实测时长 + 句内停顿实测
# 2026-12-17 对标参考片语速节奏：句内 ≥0.08s 停顿计数/总时长、≥0.3s/≥0.4s 长停顿单列，写入 json 供阶段 7 机检
# 2026-12-18 语速口径修正：唯一语速硬指标＝成品发声速度 6.8–7.2 字/秒（硬上限 7.2，超即 FAIL）
#   发声速度 = 解说总字数 ÷ Σ(每句 trim_s − 句内 ≥0.08s 停顿总时长)；逐句发声速度中位 ≤7.4、p90 ≤7.8
#   含停顿整体语速（avg_chars_per_s）只记录、不判 FAIL、不用于调 duration_factor
# 用法: python script\阶段5_TTS裁剪.py --ver V2
# 输入: 解说配音\tts_实测_<ver>.json + Nxxx_norm.wav
# 输出: 解说配音\Nxxx_trim.wav（48k stereo）、解说配音\tts_裁剪_<ver>.json（含 voiced_chars_per_s / 中位 / p90 / voiced_verdict）
import json
import os
import sys
import wave

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VOICE_DIR = os.path.join(ROOT, "解说配音")
THR_DB = -40.0
WIN_S = 0.01
KEEP_HEAD_S = 0.04
KEEP_TAIL_S = 0.07
EDGE_IGNORE_S = 0.09
VOICED_MIN_CPS = 6.8
VOICED_MAX_CPS = 7.2
SENTENCE_MEDIAN_MAX = 7.4
SENTENCE_P90_MAX = 7.8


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


def main():
    args = sys.argv[1:]
    ver = args[args.index("--ver") + 1] if "--ver" in args else "V2"
    with open(os.path.join(VOICE_DIR, "tts_实测_%s.json" % ver), encoding="utf-8") as f:
        d = json.load(f)
    out = []
    total_trim = 0.0
    total_raw = 0.0
    for s in d["sentences"]:
        src = os.path.join(VOICE_DIR, s["norm_wav"])
        w = wave.open(src, "rb")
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
        ww = wave.open(os.path.join(VOICE_DIR, out_wav), "wb")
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
        out.append({
            "id": s["id"], "num": s["num"], "text": s["text"], "chars": s["chars"],
            "raw_dur_s": s["dur_s"],
            "lead_cut_s": round(head_s, 3),
            "tail_cut_s": round(len(mono) / sr - tail_s, 3),
            "trim_s": trim_s,
            "trim_wav": out_wav,
            "chars_per_s": round(s["chars"] / max(trim_s, 0.01), 2),
            "inner_pause_count": len(pauses_08),
            "inner_pause_s": inner_s,
            "voiced_s": voiced_s,
            "voiced_chars_per_s": round(s["chars"] / voiced_s, 2),
            "long_pause_ge_0_3_count": len(pauses_03),
            "long_pause_ge_0_3_s": round(sum(pauses_03), 3),
            "long_pause_ge_0_4_count": len(pauses_04),
            "long_pause_ge_0_4_s": round(sum(pauses_04), 3),
        })
        print("%s raw=%.2f trim=%.2f cps=%.2f voiced=%.2f pauses=%d/%.2fs long>=0.4=%d %s" % (
            s["id"], s["dur_s"], trim_s, out[-1]["chars_per_s"], out[-1]["voiced_chars_per_s"],
            len(pauses_08), sum(pauses_08), len(pauses_04), s["text"]), flush=True)
    chars_total = sum(x["chars"] for x in out)
    voiced_total = sum(x["voiced_s"] for x in out)
    voiced_rate = chars_total / max(voiced_total, 0.01)
    vrates = [x["voiced_chars_per_s"] for x in out]
    voiced_median = percentile(vrates, 0.5)
    voiced_p90 = percentile(vrates, 0.9)
    voiced_pass = (VOICED_MIN_CPS <= voiced_rate <= VOICED_MAX_CPS
                   and voiced_median <= SENTENCE_MEDIAN_MAX and voiced_p90 <= SENTENCE_P90_MAX)
    res = {
        "ver": ver, "count": len(out),
        "raw_total_s": round(total_raw, 2),
        "trim_total_s": round(total_trim, 2),
        "chars_total": chars_total,
        "inner_pause_count_total": sum(x["inner_pause_count"] for x in out),
        "inner_pause_s_total": round(sum(x["inner_pause_s"] for x in out), 3),
        "voiced_total_s": round(voiced_total, 3),
        "voiced_chars_per_s_total": round(voiced_rate, 2),
        "voiced_chars_per_s_sentence_median": round(voiced_median, 2),
        "voiced_chars_per_s_sentence_p90": round(voiced_p90, 2),
        "voiced_limits": {"total_min": VOICED_MIN_CPS, "total_max": VOICED_MAX_CPS,
                          "sentence_median_max": SENTENCE_MEDIAN_MAX, "sentence_p90_max": SENTENCE_P90_MAX},
        "voiced_verdict": "PASS" if voiced_pass else "FAIL",
        "long_pause_ge_0_3_count_total": sum(x["long_pause_ge_0_3_count"] for x in out),
        "long_pause_ge_0_3_s_total": round(sum(x["long_pause_ge_0_3_s"] for x in out), 3),
        "long_pause_ge_0_4_count_total": sum(x["long_pause_ge_0_4_count"] for x in out),
        "long_pause_ge_0_4_s_total": round(sum(x["long_pause_ge_0_4_s"] for x in out), 3),
        # 含停顿整体语速只记录、不判 FAIL、不用于调 duration_factor（旧口径兼容字段 avg_chars_per_s 保留）
        "avg_chars_per_s": round(chars_total / max(total_trim, 0.01), 2),
        "overall_chars_per_s_record_only": round(chars_total / max(total_trim, 0.01), 2),
        "sentences": out,
    }
    with open(os.path.join(VOICE_DIR, "tts_裁剪_%s.json" % ver), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print("TOTAL raw=%.1fs trim=%.1fs count=%d | VOICED %.2f c/s (median %.2f, p90 %.2f) => %s | overall(record only) %.2f c/s | long>=0.4s %d" % (
        total_raw, total_trim, len(out), voiced_rate, voiced_median, voiced_p90,
        res["voiced_verdict"], res["avg_chars_per_s"], res["long_pause_ge_0_4_count_total"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
