# -*- coding: utf-8 -*-
# 阶段3.6 试听预混：按定稿 V3 顺序，把 TTS trim wav 与 O 原声片段拼成一条试听音轨（非成片母带）
import json, math, os, re, subprocess, wave
import numpy as np
ROOT = r"工作区\翼蛇拦棺，宝斗生粮渡荒年"
VER = "V3"
FPS = 30; SR = 48000; SRC_SR = 44100
md = os.path.join(ROOT, "解说词", "解说词定稿_%s.md" % VER)
tts = {x["id"]: x for x in json.load(open(os.path.join(ROOT, "解说配音", "tts_裁剪_%s.json" % VER), encoding="utf-8"))["sentences"]}
rows = []
in3 = False
for line in open(md, encoding="utf-8"):
    s = line.strip()
    if s.startswith("## 3."): in3 = True; continue
    if in3 and s.startswith("## "): break
    if not in3 or not s.startswith("|"): continue
    cells = [c.strip() for c in s.strip("|").split("|")]
    if len(cells) < 2: continue
    if re.fullmatch(r"\d{1,3}", cells[0]):
        rows.append(("N", int(cells[0]), cells[1]))
    elif cells[0] in ("—", "-") and "[O]" in cells[1]:
        m = re.search(r"ep(\d+)\s*f(\d+)[–-](\d+)", cells[1])
        rows.append(("O", None, cells[1], int(m.group(1)), int(m.group(2)), int(m.group(3))))
N = {}
for k in tts:
    pass
# timeline
track_parts = []
detail = []
out_frame = 0
tmp_wav = r"D:\Code\temp\yslg_o_preview"
os.makedirs(tmp_wav, exist_ok=True)
for row in rows:
    if row[0] == "N":
        tid = "N%03d" % row[1]
        t = tts[tid]
        frames = int(math.ceil((t["trim_s"] + 0.12) * FPS - 1e-9))
        w = wave.open(os.path.join(ROOT, "解说配音", t["trim_wav"]), "rb")
        sr = w.getframerate(); ch = w.getnchannels()
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).reshape(-1, ch); w.close()
        assert sr == SR and ch == 2
        seg = np.zeros((frames * (SR // FPS), 2), dtype=np.int16)
        off = int(0.05 * SR)
        seg[off:off + len(a)] = a
        track_parts.append(seg)
        detail.append({"type": "N", "id": tid, "text": t["text"], "trim_s": t["trim_s"], "frames": frames, "dur_s": round(frames / FPS, 3), "out_start": out_frame})
        out_frame += frames
    else:
        _, _, text, ep, f0, f1 = row
        frames = f1 - f0
        dur = frames / FPS
        out = os.path.join(tmp_wav, "o_%d_%d.wav" % (ep, f0))
        af = "atrim=start_sample=%d:end_sample=%d,asetpts=PTS-STARTPTS" % (f0 * 1470, f1 * 1470)
        subprocess.run(["ffmpeg", "-v", "error", "-i", os.path.join(ROOT, "原片", "第%d集.mp4" % ep), "-af", af, "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", "-y", out], check=True)
        w = wave.open(out, "rb"); a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).reshape(-1, 2); w.close()
        seg = np.zeros((frames * (SR // FPS), 2), dtype=np.int16)
        n = min(len(a), len(seg)); seg[:n] = a[:n]
        track_parts.append(seg)
        detail.append({"type": "O", "ep": ep, "start_frame": f0, "end_frame_excl": f1, "frames": frames, "dur_s": round(dur, 3), "text": text, "out_start": out_frame})
        out_frame += frames
track = np.concatenate(track_parts, axis=0)
# tail fade 0.3s
fade = int(0.3 * SR)
ramp = np.linspace(1.0, 0.0, fade).astype(np.float32)
track[-fade:] = (track[-fade:].astype(np.float32) * ramp[:, None]).astype(np.int16)
out_wav = os.path.join(ROOT, "解说配音", "试听_%s.wav" % VER)
w = wave.open(out_wav, "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(track.tobytes()); w.close()
out_mp3 = os.path.join(ROOT, "解说配音", "试听_%s.mp3" % VER)
subprocess.run(["ffmpeg", "-v", "error", "-i", out_wav, "-c:a", "libmp3lame", "-b:a", "192k", "-y", out_mp3], check=True)
n_frames = sum(d["frames"] for d in detail if d["type"] == "N")
o_frames = sum(d["frames"] for d in detail if d["type"] == "O")
n_chars = sum(tts["N%03d" % d["id"] if False else d["id"]]["chars"] for d in detail if d["type"] == "N")
res = {"ver": VER, "fps": FPS, "N_count": sum(1 for d in detail if d["type"] == "N"), "O_count": sum(1 for d in detail if d["type"] == "O"),
       "N_frames": n_frames, "O_frames": o_frames, "total_frames": out_frame, "total_s": round(out_frame / FPS, 2),
       "N_s": round(n_frames / FPS, 2), "O_s": round(o_frames / FPS, 2), "O_share": round(o_frames / out_frame, 4),
       "N_chars": n_chars, "narration_overall_cps": round(n_chars / (n_frames / FPS), 3),
       "tts_trim_total_s": round(sum(d["trim_s"] for d in detail if d["type"] == "N"), 2),
       "detail": detail}
json.dump(res, open(os.path.join(ROOT, "解说配音", "阶段36_实测_%s.json" % VER), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print("total_frames=%d total_s=%.2f (%.2f min) N=%d O=%d N_s=%.2f O_s=%.2f O_share=%.1f%% narration_cps=%.2f chars=%d" % (
    out_frame, out_frame / FPS, out_frame / FPS / 60, res["N_count"], res["O_count"], res["N_s"], res["O_s"], res["O_share"] * 100, res["narration_overall_cps"], n_chars))
print("preview:", out_mp3)
