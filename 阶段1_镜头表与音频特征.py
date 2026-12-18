# -*- coding: utf-8 -*-
# 阶段1-B 镜头表 + 音频特征（确定性程序；通用：fps 按每集实测，集数/源命名自动扫描）
# 用法: python 阶段1_镜头表与音频特征.py [--drama-dir 工作区\<剧名>] [--ep 1,2,...] [--force]
# 输入: <剧>\原片\<源文件>、<剧>\字幕\epNN.json（ASR）
# 输出:
#   索引\镜头表\epNN.json    PySceneDetect ContentDetector(threshold=27) 源集镜头边界（帧号 + 本集 fps）
#   索引\音画特征\epNN.json  50ms RMS 序列 + 每句 RMS/峰值/语速/句前停顿 + 台词空隙>1.2s 事件
#   索引\镜头表.json / 索引\音画特征总表.json  合并总表
# 缓存: 已存在且非 --force 则跳过
import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
import wave

REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
if os.path.join(REPO_ROOT, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(REPO_ROOT, "tools"))
from 剧配置 import resolve_drama_dir, discover_sources, drama_name, probe_video, find_repo_root  # noqa: E402

try:
    REPO_ROOT = find_repo_root()
except SystemExit:
    pass

THRESHOLD = 27
SR = 16000
WIN = 800  # 50ms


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


def shot_table(ep, src, fps, shot_dir, force=False):
    out_path = os.path.join(shot_dir, "ep%02d.json" % ep)
    if os.path.exists(out_path) and not force:
        with open(out_path, encoding="utf-8") as f:
            return json.load(f)
    from scenedetect import open_video, SceneManager
    from scenedetect.detectors import ContentDetector
    video = open_video(src)
    sm = SceneManager()
    sm.add_detector(ContentDetector(threshold=THRESHOLD))
    sm.detect_scenes(video, show_progress=False)
    sl = sm.get_scene_list()
    # scene_list 若首镜不始于 0 则补 0 起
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
    try:
        total_frames = int(video.duration.frame_num)
    except Exception:
        total_frames = pos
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
    os.makedirs(shot_dir, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return data


def audio_features(ep, src, sub_dir, feat_dir, wav_tmp, force=False):
    out_path = os.path.join(feat_dir, "ep%02d.json" % ep)
    if os.path.exists(out_path) and not force:
        with open(out_path, encoding="utf-8") as f:
            return json.load(f)
    import numpy as np
    asr_path = os.path.join(sub_dir, "ep%02d.json" % ep)
    if not os.path.exists(asr_path):
        raise SystemExit("[阶段1] 缺 ASR 结果 %s（先跑 阶段1_ASR转写.py）" % asr_path)
    wav_path = os.path.join(wav_tmp, "feat_ep%02d.wav" % ep)
    os.makedirs(wav_tmp, exist_ok=True)
    audio = decode_wav(src, wav_path)
    try:
        os.remove(wav_path)
    except OSError:
        pass
    total_samples = len(audio)
    duration = total_samples / SR
    # 50ms 窗 RMS 序列
    nwin = int(math.ceil(total_samples / WIN))
    rms50 = []
    for i in range(nwin):
        a = audio[i * WIN:(i + 1) * WIN]
        if len(a) == 0:
            rms50.append(-99.0)
        else:
            rms50.append(round(dbfs(float(np.sqrt(np.mean(a ** 2)))), 1))

    with open(asr_path, encoding="utf-8") as f:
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

    # 台词空隙 >1.2s（按 ASR 段界，risky：ASR 可能漏行，仅作定位线索）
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
    os.makedirs(feat_dir, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    return data


def main(argv=None):
    ap = argparse.ArgumentParser(description="阶段1-B 镜头表+音频特征（fps 按集实测；集数自动发现）")
    ap.add_argument("--drama-dir", default=None, help="剧工作区目录（默认 DRAMA_DIR / 当前剧）")
    ap.add_argument("--ep", default=None, help="集号逗号列表（默认该剧全部集）")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args(argv)
    drama_dir = resolve_drama_dir(args.drama_dir, script_file=__file__, repo_root=REPO_ROOT)
    disc = discover_sources(drama_dir)
    all_eps = disc["episodes"]
    eps = [int(x) for x in args.ep.split(",") if x.strip()] if args.ep else all_eps
    missing = [e for e in eps if e not in disc["sources"]]
    if missing:
        raise SystemExit("[阶段1] 原片里没有这些集: %s（已有 %s）" % (missing, all_eps))
    src_dir = os.path.join(drama_dir, "原片")
    sub_dir = os.path.join(drama_dir, "字幕")
    idx_dir = os.path.join(drama_dir, "索引")
    shot_dir = os.path.join(idx_dir, "镜头表")
    feat_dir = os.path.join(idx_dir, "音画特征")
    wav_tmp = os.path.join(tempfile.gettempdir(), "drama_feat_audio", drama_name(drama_dir))
    os.makedirs(idx_dir, exist_ok=True)
    for ep in eps:
        src = disc["sources"][ep]
        fps = probe_video(src)["fps"]
        sh = shot_table(ep, src, fps, shot_dir, args.force)
        ft = audio_features(ep, src, sub_dir, feat_dir, wav_tmp, args.force)
        print("ep%02d fps=%.3f shots=%d(min_len=%d, short<8=%d) segs=%d gaps=%d dur=%.1f" % (
            ep, fps, sh["shot_count"], min(s["len_frames"] for s in sh["shots"]),
            len(sh["short_shots_lt8"]), len(ft["segments"]), len(ft["gaps_gt_1.2s"]), ft["duration"]),
            flush=True)
    # 合并总表：按实际存在的 epNN.json 生成（不写死集数范围）
    def ep_files(d):
        out = []
        if os.path.isdir(d):
            for n in os.listdir(d):
                if n.startswith("ep") and n.endswith(".json") and n[2:-5].isdigit():
                    out.append(int(n[2:-5]))
        return sorted(out)

    all_shots, all_gaps = {}, {}
    for ep in ep_files(shot_dir):
        with open(os.path.join(shot_dir, "ep%02d.json" % ep), encoding="utf-8") as f:
            all_shots["ep%02d" % ep] = json.load(f)
    for ep in ep_files(feat_dir):
        with open(os.path.join(feat_dir, "ep%02d.json" % ep), encoding="utf-8") as f:
            d = json.load(f)
        all_gaps["ep%02d" % ep] = {
            "duration": d["duration"],
            "gaps_gt_1.2s": d["gaps_gt_1.2s"],
        }
    with open(os.path.join(idx_dir, "镜头表.json"), "w", encoding="utf-8") as f:
        json.dump(all_shots, f, ensure_ascii=False, indent=2)
    with open(os.path.join(idx_dir, "音画特征总表.json"), "w", encoding="utf-8") as f:
        json.dump(all_gaps, f, ensure_ascii=False, indent=2)
    print("DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
