# -*- coding: utf-8 -*-
# 阶段1-B 镜头表 + 音频特征（确定性程序）
# 用法: python script\阶段1_镜头表与音频特征.py [--ep 1,2,...] [--force]
# 输入: 原片\第N集.mp4、字幕\epNN.json（ASR）
# 输出:
#   索引\镜头表\epNN.json    PySceneDetect ContentDetector(threshold=27) 源集镜头边界（帧号）
#   索引\音画特征\epNN.json  50ms RMS 序列 + 每句 RMS/峰值/语速/句前停顿 + 台词空隙>1.2s 事件
#   索引\镜头表.json / 索引\音画特征总表.json  合并总表
# 缓存: 已存在且非 --force 则跳过
# 注: 本剧 30fps（从原片 ffprobe 实测），非旧剧 24/25fps
import json
import math
import os
import subprocess
import sys
import wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT, "原片")
SUB_DIR = os.path.join(ROOT, "字幕")
IDX_DIR = os.path.join(ROOT, "索引")
SHOT_DIR = os.path.join(IDX_DIR, "镜头表")
FEAT_DIR = os.path.join(IDX_DIR, "音画特征")
WAV_TMP = r"D:\Code\temp\hh_audio"
THRESHOLD = 27
SR = 16000
WIN = 800  # 50ms


def list_episodes():
    eps = []
    for name in os.listdir(SRC_DIR):
        if name.lower().endswith(".mp4") and name.startswith("第") and name.endswith("集.mp4"):
            eps.append(int(name[1:name.index("集")]))
    return sorted(eps)


def probe_fps(src):
    cmd = ["ffprobe", "-v", "error", "-select_streams", "v:0",
           "-show_entries", "stream=r_frame_rate", "-of", "csv=p=0", src]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffprobe fps failed: %s" % r.stderr)
    s = r.stdout.strip().split("\n")[0]
    if "/" in s:
        a, b = s.split("/")
        return float(a) / float(b) if float(b) else 0.0
    return float(s)


def dbfs(x):
    return 20 * math.log10(x + 1e-9)


def decode_wav(src, wav_path):
    os.makedirs(os.path.dirname(wav_path), exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-i", src, "-vn", "-ar", str(SR), "-ac", "1",
                    "-c:a", "pcm_s16le", "-y", wav_path], check=True)
    with wave.open(wav_path, "rb") as wf:
        frames = wf.readframes(wf.getnframes())
    import numpy as np
    return np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0


def shot_table(ep, force=False):
    out_path = os.path.join(SHOT_DIR, "ep%02d.json" % ep)
    if os.path.exists(out_path) and not force:
        with open(out_path, encoding="utf-8") as f:
            return json.load(f)
    from scenedetect import open_video, SceneManager
    from scenedetect.detectors import ContentDetector
    src = os.path.join(SRC_DIR, "第%d集.mp4" % ep)
    fps = probe_fps(src)
    video = open_video(src)
    sm = SceneManager()
    sm.add_detector(ContentDetector(threshold=THRESHOLD))
    sm.detect_scenes(video, show_progress=False)
    sl = sm.get_scene_list()
    shots = []
    pos = 0
    for a, b in sl:
        s = a.frame_num
        e = b.frame_num  # end exclusive
        if s > pos:
            shots.append({"index": len(shots), "start_frame": pos, "end_frame_excl": s,
                          "start_s": round(pos / fps, 3), "end_s": round(s / fps, 3),
                          "len_frames": s - pos})
        shots.append({"index": len(shots), "start_frame": s, "end_frame_excl": e,
                      "start_s": round(s / fps, 3), "end_s": round(e / fps, 3),
                      "len_frames": e - s})
        pos = e
    total_frames = int(video.duration.frame_num) if hasattr(video, "duration") else pos
    if pos < total_frames:
        shots.append({"index": len(shots), "start_frame": pos, "end_frame_excl": total_frames,
                      "start_s": round(pos / fps, 3), "end_s": round(total_frames / fps, 3),
                      "len_frames": total_frames - pos})
    data = {
        "ep": ep,
        "fps": fps,
        "threshold": THRESHOLD,
        "total_frames": total_frames,
        "shot_count": len(shots),
        "short_shots_lt8": [s["index"] for s in shots if s["len_frames"] < 8],
        "shots": shots,
    }
    os.makedirs(SHOT_DIR, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return data


def audio_features(ep, force=False):
    out_path = os.path.join(FEAT_DIR, "ep%02d.json" % ep)
    if os.path.exists(out_path) and not force:
        with open(out_path, encoding="utf-8") as f:
            return json.load(f)
    import numpy as np
    src = os.path.join(SRC_DIR, "第%d集.mp4" % ep)
    wav_path = os.path.join(WAV_TMP, "feat_ep%02d.wav" % ep)
    audio = decode_wav(src, wav_path)
    try:
        os.remove(wav_path)
    except OSError:
        pass
    total_samples = len(audio)
    duration = total_samples / SR
    nwin = int(math.ceil(total_samples / WIN))
    rms50 = []
    for i in range(nwin):
        a = audio[i * WIN:(i + 1) * WIN]
        if len(a) == 0:
            rms50.append(-99.0)
        else:
            rms50.append(round(dbfs(float(np.sqrt(np.mean(a ** 2)))), 1))

    with open(os.path.join(SUB_DIR, "ep%02d.json" % ep), encoding="utf-8") as f:
        asr = json.load(f)
    segs_src = asr["segments"]
    segs = []
    prev_end = 0.0
    for s in segs_src:
        st, en = float(s["start"]), float(s["end"])
        a = audio[int(st * SR):int(en * SR)]
        if len(a):
            rms = float(np.sqrt(np.mean(a ** 2)))
            peak = float(np.max(np.abs(a)))
        else:
            rms = peak = 0.0
        dur = max(en - st, 0.01)
        text = s["text"]
        nchars = len([c for c in text if c.strip()])
        segs.append({
            "id": s["id"], "start": st, "end": en, "text": text,
            "dur": round(dur, 2),
            "rms_db": round(dbfs(rms), 1),
            "peak_db": round(dbfs(peak), 1),
            "cps": round(nchars / dur, 1),
            "pause_before": round(max(0.0, st - prev_end), 2),
        })
        prev_end = max(prev_end, en)

    gaps = []
    cursor = 0.0
    bounds = [(s["start"], s["end"]) for s in segs] + [(duration, duration)]
    for gs, ge in bounds:
        if gs - cursor > 1.2:
            best = None
            t = cursor
            while t < min(ge, duration):
                idx0 = int(t / 0.05)
                idx1 = min(len(rms50), int((t + 0.5) / 0.05))
                if idx1 > idx0:
                    seg_rms = rms50[idx0:idx1]
                    v = max(seg_rms)
                    if best is None or v > best[1]:
                        k = idx0 + seg_rms.index(v)
                        best = (round(k * 0.05, 2), v)
                t += 0.5
            gaps.append({
                "gap_start": round(cursor, 2), "gap_end": round(gs, 2),
                "gap_len": round(gs - cursor, 2),
                "loudest_at": best[0] if best else None,
                "loudest_rms_db": best[1] if best else None,
            })
        cursor = max(cursor, ge)

    data = {
        "ep": ep,
        "duration": round(duration, 3),
        "sample_rate": SR,
        "rms_window_ms": 50,
        "rms50_db": rms50,
        "segments": segs,
        "gaps_gt_1.2s": gaps,
    }
    os.makedirs(FEAT_DIR, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return data


def main():
    args = sys.argv[1:]
    force = "--force" in args
    eps = [int(x) for x in args[args.index("--ep") + 1].split(",")] if "--ep" in args else list_episodes()
    os.makedirs(IDX_DIR, exist_ok=True)
    for ep in eps:
        sh = shot_table(ep, force)
        ft = audio_features(ep, force)
        print("ep%02d shots=%d(min_len=%d, short<8=%d) segs=%d gaps=%d dur=%.1f" % (
            ep, sh["shot_count"], min(s["len_frames"] for s in sh["shots"]),
            len(sh["short_shots_lt8"]), len(ft["segments"]), len(ft["gaps_gt_1.2s"]), ft["duration"]),
            flush=True)
    all_shots = {}
    all_gaps = {}
    for ep in list_episodes():
        p = os.path.join(SHOT_DIR, "ep%02d.json" % ep)
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                all_shots["ep%02d" % ep] = json.load(f)
        p = os.path.join(FEAT_DIR, "ep%02d.json" % ep)
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
            all_gaps["ep%02d" % ep] = {
                "duration": d["duration"],
                "gaps_gt_1.2s": d["gaps_gt_1.2s"],
            }
    with open(os.path.join(IDX_DIR, "镜头表.json"), "w", encoding="utf-8") as f:
        json.dump(all_shots, f, ensure_ascii=False, indent=2)
    with open(os.path.join(IDX_DIR, "音画特征总表.json"), "w", encoding="utf-8") as f:
        json.dump(all_gaps, f, ensure_ascii=False, indent=2)
    print("DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
