# -*- coding: utf-8 -*-
# 阶段3.6 试听拼接：把逐句裁剪后的 TTS 按顺序拼成全篇试听音频（句间 0.15s）
# 用法: python script\阶段3.6_试听拼接.py --ver V2
# 输入: 解说配音\tts_裁剪_<ver>.json + Nxxx_trim.wav
# 输出: 解说配音\试听_<ver>.wav / .mp3
import json
import os
import subprocess
import sys
import wave

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VOICE_DIR = os.path.join(ROOT, "解说配音")
SR = 48000
GAP_S = 0.15


def main():
    args = sys.argv[1:]
    ver = args[args.index("--ver") + 1] if "--ver" in args else "V2"
    with open(os.path.join(VOICE_DIR, "tts_裁剪_%s.json" % ver), encoding="utf-8") as f:
        d = json.load(f)
    gap = np.zeros((int(GAP_S * SR), 2), dtype=np.int16)
    parts = []
    for i, s in enumerate(d["sentences"]):
        w = wave.open(os.path.join(VOICE_DIR, s["trim_wav"]), "rb")
        ch = w.getnchannels()
        sr = w.getframerate()
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        w.close()
        if sr != SR or ch != 2:
            raise RuntimeError("unexpected wav format %s sr=%d ch=%d" % (s["trim_wav"], sr, ch))
        if i:
            parts.append(gap)
        parts.append(a.reshape(-1, 2))
    track = np.concatenate(parts, axis=0)
    wav_path = os.path.join(VOICE_DIR, "试听_%s.wav" % ver)
    w = wave.open(wav_path, "wb")
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(track.tobytes())
    w.close()
    mp3_path = os.path.join(VOICE_DIR, "试听_%s.mp3" % ver)
    subprocess.run(["ffmpeg", "-v", "error", "-i", wav_path, "-c:a", "libmp3lame", "-b:a", "128k",
                    "-y", mp3_path], check=True)
    total = len(track) / SR
    print("sentences=%d total=%.2fs -> %s" % (len(d["sentences"]), total, mp3_path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
