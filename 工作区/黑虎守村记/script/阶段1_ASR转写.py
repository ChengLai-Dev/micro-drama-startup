# -*- coding: utf-8 -*-
# 阶段1-A GPU ASR 逐集转写（faster-whisper-medium / device=cuda 强制）
# 用法: python script\阶段1_ASR转写.py [--ep 1,2,...] [--force]
# 输入: 原片\第N集.mp4
# 输出: 字幕\epNN.json（含 segments 句级时间戳与文本）、字幕\epNN.txt、字幕\_进度_asr.json
# 缓存: 字幕\epNN.json 已存在且非 --force 则跳过
import json
import os
import subprocess
import sys
import time
import wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.dirname(os.path.dirname(ROOT))
sys.path.insert(0, os.path.join(TOOLS, "tools"))
from 通用GPU工具模板 import load_whisper_gpu, ProgressWriter  # noqa: E402
from GPU队列 import gpu_slot  # noqa: E402

SRC_DIR = os.path.join(ROOT, "原片")
SUB_DIR = os.path.join(ROOT, "字幕")
MODEL_PATH = r"D:\Users\Administrator\AppData\Local\VideoCaptioner\AppData\models\faster-whisper-medium"
WAV_TMP = r"D:\Code\temp\hh_audio"
PROGRESS = os.path.join(SUB_DIR, "_进度_asr.json")


def list_episodes():
    eps = []
    for name in os.listdir(SRC_DIR):
        if name.lower().endswith(".mp4") and name.startswith("第") and name.endswith("集.mp4"):
            eps.append(int(name[1:name.index("集")]))
    return sorted(eps)


def decode_wav(src, wav_path):
    os.makedirs(os.path.dirname(wav_path), exist_ok=True)
    cmd = ["ffmpeg", "-v", "error", "-i", src, "-vn", "-ar", "16000", "-ac", "1",
           "-c:a", "pcm_s16le", "-y", wav_path]
    subprocess.run(cmd, check=True)
    with wave.open(wav_path, "rb") as wf:
        frames = wf.readframes(wf.getnframes())
    import numpy as np
    return np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0


def transcribe_ep(model, ep, pw):
    src = os.path.join(SRC_DIR, "第%d集.mp4" % ep)
    out_json = os.path.join(SUB_DIR, "ep%02d.json" % ep)
    wav_path = os.path.join(WAV_TMP, "ep%02d.wav" % ep)
    t0 = time.time()
    pw.step("decode_ep%02d" % ep, src)
    audio = decode_wav(src, wav_path)
    dur = len(audio) / 16000.0
    pw.step("asr_ep%02d" % ep, "audio=%.1fs" % dur)
    segments, info = model.transcribe(
        audio,
        language="zh",
        beam_size=5,
        vad_filter=False,
        word_timestamps=True,
        condition_on_previous_text=True,
        initial_prompt="以下是一段中文短剧对白，可能包含口语、争吵、家庭称呼。",
    )
    segs = []
    for s in segments:
        words = [{"start": round(w.start, 2) if w.start is not None else None,
                  "end": round(w.end, 2) if w.end is not None else None,
                  "word": w.word} for w in (s.words or [])]
        segs.append({
            "id": len(segs),
            "start": round(s.start, 2),
            "end": round(s.end, 2),
            "text": s.text.strip(),
            "avg_logprob": round(s.avg_logprob, 3) if s.avg_logprob is not None else None,
            "no_speech_prob": round(s.no_speech_prob, 3) if s.no_speech_prob is not None else None,
            "words": words,
        })
    data = {
        "ep": ep,
        "source": "第%d集.mp4" % ep,
        "duration": round(dur, 3),
        "language": info.language,
        "language_probability": round(info.language_probability, 3),
        "model": "faster-whisper-medium",
        "device": "cuda",
        "segments": segs,
    }
    os.makedirs(SUB_DIR, exist_ok=True)
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    with open(os.path.join(SUB_DIR, "ep%02d.txt" % ep), "w", encoding="utf-8") as f:
        for s in segs:
            f.write("[%6.2f-%6.2f] %s\n" % (s["start"], s["end"], s["text"]))
    try:
        os.remove(wav_path)
    except OSError:
        pass
    print("ep%02d done segs=%d dur=%.1fs elapsed=%.1fs" % (ep, len(segs), dur, time.time() - t0), flush=True)
    return data


def main():
    args = sys.argv[1:]
    force = "--force" in args
    if "--ep" in args:
        eps = [int(x) for x in args[args.index("--ep") + 1].split(",")]
    else:
        eps = list_episodes()
    os.makedirs(SUB_DIR, exist_ok=True)
    os.makedirs(WAV_TMP, exist_ok=True)
    pw = ProgressWriter(PROGRESS, "阶段1_ASR转写")
    with gpu_slot("阶段1_ASR %s" % os.path.basename(ROOT), "eps=%s" % eps):
        model = load_whisper_gpu(MODEL_PATH)
        pw.step("model_loaded", "device=cuda")
        for ep in eps:
            out_json = os.path.join(SUB_DIR, "ep%02d.json" % ep)
            if os.path.exists(out_json) and not force:
                print("ep%02d cached, skip" % ep, flush=True)
                continue
            transcribe_ep(model, ep, pw)
        pw.step("done", "")
    print("ALL DONE", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
