# -*- coding: utf-8 -*-
# TTS 裁剪 + 发声速度实测（2026-12-18 口径）：
#   去掉 IndexTTS 自带首尾静音（10ms 窗 RMS -40dB，留头 0.04s / 尾 0.07s），输出有效语音 wav；
#   实测句内停顿（10ms 窗 RMS<=-40dB 连续段 >=0.08s 计入），
#   发声速度 = 总字数 / Σ(trim_s - 句内>=0.08s 停顿总时长)；硬上限 7.2 字/秒，目标 6.8–7.2。
# 用法: python script\阶段5_TTS裁剪.py --ver V1
# 输入: 解说配音\tts_实测_<ver>.json + Nxxx_norm.wav
# 输出: 解说配音\Nxxx_trim.wav（48k stereo）、解说配音\tts_裁剪_<ver>.json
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


def percentile(vals, p):
    if not vals:
        return 0.0
    s = sorted(vals)
    k = (len(s) - 1) * p / 100.0
    lo = int(k)
    hi = min(lo + 1, len(s) - 1)
    return round(s[lo] + (s[hi] - s[lo]) * (k - lo), 2)


def main():
    args = sys.argv[1:]
    ver = args[args.index("--ver") + 1] if "--ver" in args else "V1"
    with open(os.path.join(VOICE_DIR, "tts_实测_%s.json" % ver), encoding="utf-8") as f:
        d = json.load(f)
    out = []
    total_trim = 0.0
    total_raw = 0.0
    total_chars = 0
    total_speak_s = 0.0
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
        # 句内停顿：在 [idx[0], idx[-1]+1) 内找 <= THR_DB 的连续窗
        pauses = []
        run_start = None
        for k in range(idx[0], idx[-1] + 1):
            silent = db[k] <= THR_DB
            if silent and run_start is None:
                run_start = k
            elif not silent and run_start is not None:
                pauses.append((run_start, k))
                run_start = None
        if run_start is not None:
            pauses.append((run_start, idx[-1] + 1))
        pause_durs = [round((b - a) * WIN_S, 3) for a, b in pauses]
        inner_ge_008 = round(sum(p for p in pause_durs if p >= 0.08), 3)
        inner_ge_030 = sum(1 for p in pause_durs if p >= 0.30)
        inner_ge_040 = sum(1 for p in pause_durs if p >= 0.40)
        seg = raw[i0:i1]
        out_wav = "%s_trim.wav" % s["id"]
        ww = wave.open(os.path.join(VOICE_DIR, out_wav), "wb")
        ww.setnchannels(ch)
        ww.setsampwidth(2)
        ww.setframerate(sr)
        ww.writeframes(seg.tobytes())
        ww.close()
        trim_s = round(len(seg) / sr, 3)
        speak_s = round(max(trim_s - inner_ge_008, 0.01), 3)
        chars = s["chars"]
        rate = round(chars / speak_s, 2)
        total_trim += trim_s
        total_raw += s["dur_s"]
        total_chars += chars
        total_speak_s += speak_s
        out.append({
            "id": s["id"], "num": s["num"], "text": s["text"], "chars": chars,
            "raw_dur_s": s["dur_s"],
            "lead_cut_s": round(head_s, 3),
            "tail_cut_s": round(len(mono) / sr - tail_s, 3),
            "trim_s": trim_s,
            "inner_pause_s": inner_ge_008,
            "inner_pause_ge0.3_count": inner_ge_030,
            "inner_pause_ge0.4_count": inner_ge_040,
            "pauses_s": pause_durs,
            "speak_s": speak_s,
            "speak_rate_cps": rate,
            "trim_wav": out_wav,
            "chars_per_s": round(chars / max(trim_s, 0.01), 2),
        })
        print("%s raw=%.2f trim=%.2f pause=%.2f speak=%.2f rate=%.2f %s" % (
            s["id"], s["dur_s"], trim_s, inner_ge_008, speak_s, rate, s["text"]), flush=True)
    rates = [x["speak_rate_cps"] for x in out]
    global_rate = round(total_chars / max(total_speak_s, 0.01), 2)
    median_rate = percentile(rates, 50)
    p90_rate = percentile(rates, 90)
    res = {
        "ver": ver, "count": len(out),
        "raw_total_s": round(total_raw, 2),
        "trim_total_s": round(total_trim, 2),
        "total_chars": total_chars,
        "total_speak_s": round(total_speak_s, 2),
        "global_speak_rate_cps": global_rate,
        "median_speak_rate_cps": median_rate,
        "p90_speak_rate_cps": p90_rate,
        "rate_ok_6.8_7.2": 6.8 <= global_rate <= 7.2,
        "rate_over_hard_7.2": global_rate > 7.2,
        "median_ok_le7.4": median_rate <= 7.4,
        "p90_ok_le7.8": p90_rate <= 7.8,
        "overall_incl_pause_cps": round(total_chars / max(total_trim, 0.01), 2),
        "inner_pause_ge0.3_total": sum(x["inner_pause_ge0.3_count"] for x in out),
        "inner_pause_ge0.4_total": sum(x["inner_pause_ge0.4_count"] for x in out),
        "sentences": out,
    }
    with open(os.path.join(VOICE_DIR, "tts_裁剪_%s.json" % ver), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print("TOTAL raw=%.1fs trim=%.1fs speak=%.1fs chars=%d global_speak_rate=%.2f median=%.2f p90=%.2f ok_6.8_7.2=%s over7.2=%s" % (
        total_raw, total_trim, total_speak_s, total_chars, global_rate, median_rate, p90_rate,
        res["rate_ok_6.8_7.2"], res["rate_over_hard_7.2"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
