# -*- coding: utf-8 -*-
# 阶段1-A GPU ASR 逐集转写（faster-whisper-medium / device=cuda 强制；通用：集数/源命名/临时目录不写死）
# 用法: python 阶段1_ASR转写.py [--drama-dir 工作区\<剧名>] [--ep 1,2,...] [--force] [--model 路径]
# 输入: <剧>\原片\<源文件>（自动扫描 第N集.mp4 / epNN.mp4 等）
# 输出: <剧>\字幕\epNN.json（segments 句级时间戳与文本）、字幕\epNN.txt、字幕\_进度_asr.json
# 缓存: 字幕\epNN.json 已存在且非 --force 则跳过
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
import wave

REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
if os.path.join(REPO_ROOT, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(REPO_ROOT, "tools"))
from 通用GPU工具模板 import load_whisper_gpu, ProgressWriter  # noqa: E402
from GPU队列 import gpu_slot  # noqa: E402
from 剧配置 import resolve_drama_dir, discover_sources, drama_name, find_repo_root, probe_video  # noqa: E402

try:
    REPO_ROOT = find_repo_root()
except SystemExit:
    pass

# 模型路径：--model > 环境变量 > 本机默认候选
MODEL_CANDIDATES = [
    os.environ.get("WHISPER_MODEL_PATH") or "",
    os.environ.get("WHISPER_MODEL") or "",
    r"D:\Users\Administrator\AppData\Local\VideoCaptioner\AppData\models\faster-whisper-medium",
]


def resolve_model_path(arg=None):
    cands = [arg] if arg else []
    cands += MODEL_CANDIDATES
    for p in cands:
        if p and os.path.exists(p):
            return p
    raise SystemExit("[阶段1-ASR] 找不到 Whisper 模型：请传 --model 或设 WHISPER_MODEL_PATH。候选=%s"
                     % [p for p in cands if p])


def decode_wav(src, wav_path):
    os.makedirs(os.path.dirname(wav_path), exist_ok=True)
    cmd = ["ffmpeg", "-v", "error", "-i", src, "-vn", "-ar", "16000", "-ac", "1",
           "-c:a", "pcm_s16le", "-y", wav_path]
    subprocess.run(cmd, check=True)
    with wave.open(wav_path, "rb") as wf:
        frames = wf.readframes(wf.getnframes())
    import numpy as np
    return np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0


def transcribe_ep(model, ep, src, sub_dir, wav_tmp, pw):
    out_json = os.path.join(sub_dir, "ep%02d.json" % ep)
    wav_path = os.path.join(wav_tmp, "ep%02d.wav" % ep)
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
        "source": os.path.basename(src),
        "duration": round(dur, 3),
        "language": info.language,
        "language_probability": round(info.language_probability, 3),
        "model": "faster-whisper-medium",
        "device": "cuda",
        "segments": segs,
    }
    os.makedirs(sub_dir, exist_ok=True)
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    with open(os.path.join(sub_dir, "ep%02d.txt" % ep), "w", encoding="utf-8") as f:
        for s in segs:
            f.write("[%6.2f-%6.2f] %s\n" % (s["start"], s["end"], s["text"]))
    try:
        os.remove(wav_path)
    except OSError:
        pass
    print("ep%02d done segs=%d dur=%.1fs elapsed=%.1fs" % (ep, len(segs), dur, time.time() - t0), flush=True)
    return data


def main(argv=None):
    ap = argparse.ArgumentParser(description="阶段1-A ASR 逐集转写（GPU 强制；集数/源文件名自动扫描）")
    ap.add_argument("--drama-dir", default=None, help="剧工作区目录（默认 DRAMA_DIR / 当前剧）")
    ap.add_argument("--ep", default=None, help="集号逗号列表（默认该剧全部集）")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--model", default=None, help="Whisper 模型目录（默认 WHISPER_MODEL_PATH 或本机默认）")
    args = ap.parse_args(argv)
    drama_dir = resolve_drama_dir(args.drama_dir, script_file=__file__, repo_root=REPO_ROOT)
    disc = discover_sources(drama_dir)
    all_eps = disc["episodes"]
    eps = [int(x) for x in args.ep.split(",") if x.strip()] if args.ep else all_eps
    missing = [e for e in eps if e not in disc["sources"]]
    if missing:
        raise SystemExit("[阶段1-ASR] 原片里没有这些集: %s（已有 %s）" % (missing, all_eps))
    sub_dir = os.path.join(drama_dir, "字幕")
    wav_tmp = os.path.join(tempfile.gettempdir(), "drama_asr_audio", drama_name(drama_dir))
    progress_path = os.path.join(sub_dir, "_进度_asr.json")
    os.makedirs(sub_dir, exist_ok=True)
    os.makedirs(wav_tmp, exist_ok=True)
    model_path = resolve_model_path(args.model)
    pw = ProgressWriter(progress_path, "阶段1_ASR转写")
    pending = [ep for ep in eps
               if args.force or not os.path.exists(os.path.join(sub_dir, "ep%02d.json" % ep))]
    for ep in eps:
        if ep not in pending:
            print("ep%02d cached, skip" % ep, flush=True)
    if pending:
        with gpu_slot("阶段1_ASR %s" % drama_name(drama_dir), "eps=%s" % pending):
            model = load_whisper_gpu(model_path)
            pw.step("model_loaded", "device=cuda")
            for ep in pending:
                transcribe_ep(model, ep, disc["sources"][ep], sub_dir, wav_tmp, pw)
            pw.step("done", "")
    print("ALL DONE", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
