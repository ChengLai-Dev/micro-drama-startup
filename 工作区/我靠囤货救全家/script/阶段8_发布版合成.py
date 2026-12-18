# -*- coding: utf-8 -*-
# 阶段8 发布版合成《我靠囤货救全家》V4：STTN 去原字幕母带 + 单轨 ASS（N 解说 + O 原声台词，底位对齐原字幕带）
#   + BGM（剪映缓存 Time Back，目标 RMS -28dBFS，全片开启/无停乐段）+ x264 crf17 封装
# 用法: python script\阶段8_发布版合成.py --clean 中间产物\发布版_去字幕_视频_V1.mp4 --out 中间产物\发布版_无字幕_成品_V4.mp4
# 口径：2026-12-18 —— 字幕单轨无空格；N 解说与 O 台词同字体 FS100/粗体白字黑边/MarginV589（白芯 y1249–1320 对齐原字幕带）；
#   O 段台词按原片烧录字幕显示区间重烧；BGM 铺满全片不关（无同时满足“高潮+原片自带BGM”的停乐段）。
import argparse
import json
import math
import os
import re
import subprocess
import sys
import wave

import numpy as np
from PIL import ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FPS = 24
SR = 48000
SAMP_FRAME = SR // FPS  # 2000
FONT_PATH = os.path.join(ROOT, "字体", "msyhbd.ttc")
FONT = ImageFont.truetype(FONT_PATH, 75)  # PIL 75px ≈ libass FS100 白芯宽
MAX_W = 952.0
ASS_FS = 100
ASS_MV = 589  # 白芯 y≈1249–1320，对齐原字幕带（实测原字幕白芯 y1250–1320，高 71px）
ASS_HEAD = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Microsoft YaHei,%d,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,0,2,60,60,%d,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" % (ASS_FS, ASS_MV)


def tc(t):
    if t < 0:
        t = 0
    cs = int(round(t * 100))
    return "%d:%02d:%02d.%02d" % (cs // 360000, (cs // 6000) % 60, (cs // 100) % 60, cs % 100)


# O 段原片烧录字幕台词（源集帧号，显示区间 [s,e] 含端点）——逐帧字幕带 strip 实读
O_SUBS = {
    "O001": [("一天", 234, 249), ("这件事先瞒下来", 260, 285), ("不能让贝贝知道", 299, 320),
             ("贝贝从小最怕饿", 325, 348), ("要是让她知道", 368, 389), ("会承受不住的", 403, 421),
             ("我平时吃的少", 424, 448), ("把我那份匀出来", 450, 461), ("让给贝贝", 462, 474),
             ("不行", 480, 488), ("要省也该从", 498, 512), ("我这个当大哥的开始", 514, 536)],
    "O002": [("楚董事长", 536, 552), ("想要粮很简单", 566, 602), ("让你的宝贝女儿", 619, 643),
             ("楚曼妮陪老子玩几天", 644, 688)],
    "O003": [("好啊", 597, 607), ("楚董事长想当英雄", 617, 643), ("可以", 650, 659),
             ("现在立刻给老子跪下", 665, 699), ("当着所有人的面", 708, 728),
             ("跟我说爸爸我错了", 730, 766), ("我就考虑考虑放了你们", 772, 796), ("你", 802, 810)],
    "O004": [("好", 862, 876), ("我跪", 898, 911), ("爸你不能跪", 923, 964)],
    "O005": [("李耀祖", 1287, 1301), ("我看你是垃圾吃多了", 1307, 1334), ("连脑子都被腌坏了", 1336, 1360)],
    "O006": [("别以为我不知道", 909, 930), ("你楚家的存量最多只能撑4天", 943, 992),
             ("爸我那一万吨五常大米", 1012, 1051), ("50个海岛的大白菜", 1060, 1108),
             ("还有80个冷库的黑猪肉", 1113, 1155), ("还不够咱家吃一辈子", 1168, 1194)],
    "O007": [("谁说我家只有一个仓库啊", 245, 277)],
    "O008": [("好啊", 476, 494)],
    "O009": [("这这不可能", 1010, 1039)],
}


def split_no_space(text):
    """按空白分词，逐行贪心拼到 MAX_W；输出字幕行**无空格**（用户 2026-12-18 要求）。"""
    tokens = []
    for tok in text.split():
        if FONT.getlength(tok) <= MAX_W:
            tokens.append(tok)
        else:
            cur = ""
            for ch in tok:
                if cur and FONT.getlength(cur + ch) > MAX_W:
                    tokens.append(cur)
                    cur = ch
                else:
                    cur += ch
            if cur:
                tokens.append(cur)
    lines, cur = [], ""
    for tok in tokens:
        cand = tok if not cur else cur + tok
        if cur and FONT.getlength(cand) > MAX_W:
            lines.append(cur)
            cur = tok
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines


def split_o_line(text):
    """O 台词行：无空格、按 MAX_W 字符折行（不显示标点变化；本剧 O 台词原字幕本身无标点）。"""
    if FONT.getlength(text) <= MAX_W:
        return [text]
    parts, cur = [], ""
    for ch in text:
        if cur and FONT.getlength(cur + ch) > MAX_W:
            parts.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        parts.append(cur)
    return parts


def build_release_ass(edl, ass_path):
    events = []
    for s in edl["segments"]:
        t0 = s["out_start_frame"] / FPS
        seg_end = (s["out_start_frame"] + s["frames"]) / FPS
        if s["type"] == "N":
            start = t0 + 0.05
            end = min(seg_end - 0.02, t0 + 0.05 + s["trim_s"] + 0.05)
            parts = split_no_space(s["text"])
            weights = [max(1, len(p)) for p in parts]
            tot = sum(weights)
            acc = 0
            for part, w in zip(parts, weights):
                ps = start + (end - start) * acc / tot
                acc += w
                pe = start + (end - start) * acc / tot
                events.append({"id": s["id"], "kind": "N", "start": round(ps, 3), "end": round(pe, 3), "text": part})
        else:
            S = int(s["source"]["start_frame"])
            E = int(s["source"]["end_frame_excl"])
            lines = O_SUBS.get(s["id"], [])
            for text, a, b in lines:
                if a < S or b >= E:
                    raise SystemExit("%s subtitle frames [%d,%d] out of O range [%d,%d)" % (s["id"], a, b, S, E))
                parts = split_o_line(text)
                t_a = (s["out_start_frame"] + (a - S)) / FPS
                t_b = (s["out_start_frame"] + (b + 1 - S)) / FPS
                wsum = sum(max(1, len(p)) for p in parts)
                acc = 0
                for p in parts:
                    w = max(1, len(p))
                    ps = t_a + (t_b - t_a) * acc / wsum
                    acc += w
                    pe = t_a + (t_b - t_a) * acc / wsum
                    events.append({"id": s["id"], "kind": "O", "start": round(ps, 3), "end": round(pe, 3), "text": p})
    events.sort(key=lambda x: (x["start"], x["kind"]))
    overlaps = []
    for a, b in zip(events[:-1], events[1:]):
        if b["start"] < a["end"] - 0.011:
            overlaps.append([a, b])
    wide = [e for e in events if FONT.getlength(e["text"]) > MAX_W + 0.01]
    spaces = [e for e in events if " " in e["text"]]
    with open(ass_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(ASS_HEAD)
        for e in events:
            f.write("Dialogue: 0,%s,%s,Default,,0,0,0,,%s\n" % (tc(e["start"]), tc(e["end"]), e["text"]))
    return events, overlaps, wide, spaces


def read_wav(path):
    w = wave.open(path, "rb")
    ch, sr, n = w.getnchannels(), w.getframerate(), w.getnframes()
    raw = np.frombuffer(w.readframes(n), dtype=np.int16).copy()
    w.close()
    return raw.reshape(-1, ch), sr


def write_wav(path, x_i16, sr=48000):
    w = wave.open(path, "wb")
    w.setnchannels(x_i16.shape[1])
    w.setsampwidth(2)
    w.setframerate(sr)
    w.writeframes(x_i16.astype(np.int16).tobytes())
    w.close()


def decode_bgm(path):
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError("bgm decode fail: " + path)
    return np.frombuffer(r.stdout, dtype=np.float32).reshape(-1, 2).copy()


def rms_db(x):
    x = x.astype(np.float64).reshape(-1)
    if len(x) == 0:
        return -120.0
    return 20.0 * math.log10(float(np.sqrt(np.mean(x * x))) + 1e-12)


def mix_bgm(edl, bed_wav, bgm_path, mix_wav, stem_wav, report_json, target_rms=-28.0, bgm_start=12.0):
    bed, sr = read_wav(bed_wav)
    if sr != SR:
        raise RuntimeError("bed sr != 48000")
    total = int(edl["total_frames"]) * SAMP_FRAME
    if len(bed) != total:
        raise RuntimeError("bed samples %d != %d" % (len(bed), total))
    end_t = edl["total_frames"] / FPS
    src = decode_bgm(bgm_path)
    ms0 = int(round(bgm_start * SR))
    n_film = int(round(end_t * SR))
    if ms0 + n_film > len(src):
        raise RuntimeError("BGM too short: need %.1fs from %.1fs, src=%.1fs" % (end_t, bgm_start, len(src) / SR))
    main = src[ms0:ms0 + n_film]
    # active RMS (skip near-silence frames) for stable gain
    mono = main.mean(axis=1)
    frame = SR // 2
    nfr = len(mono) // frame
    fr_db = np.array([rms_db(mono[k * frame:(k + 1) * frame]) for k in range(nfr)])
    active_mask = fr_db > -45.0
    active_audio = np.concatenate([main[k * frame:(k + 1) * frame] for k in range(nfr) if active_mask[k]], axis=0) if active_mask.any() else main
    src_active_db = rms_db(active_audio)
    gain_db = target_rms - src_active_db
    gain = 10.0 ** (gain_db / 20.0)
    stem = main.astype(np.float64) * gain
    # fade in 0.5s at film start; fade out 0.3s at film end
    fi = int(0.5 * SR)
    stem[:fi] *= np.linspace(0, 1, fi)[:, None]
    fo = int(0.3 * SR)
    stem[-fo:] *= np.linspace(1, 0, fo)[:, None]
    stem_active_rms = round(rms_db(stem[int(0.6 * SR):int((end_t - 0.6) * SR)]), 2)
    # per-O stem check
    o_rows = []
    for s in edl["segments"]:
        if s["type"] != "O":
            continue
        a_i = int(round(s["out_start_frame"] / FPS * SR))
        b_i = int(round((s["out_start_frame"] + s["frames"]) / FPS * SR))
        o_rows.append({"id": s["id"], "out_s": [round(a_i / SR, 2), round(b_i / SR, 2)],
                       "bgm_rms_dbfs": round(rms_db(stem[a_i:b_i]), 2),
                       "bgm_on": True})
    mix_f = bed.astype(np.float64) + stem * 32768.0
    peak_raw = float(np.max(np.abs(mix_f)))
    clip_raw = int(np.sum(np.abs(mix_f) > 32767.0))
    if peak_raw > 32700.0:
        mix_f *= 32700.0 / peak_raw
    clip_count = int(np.sum(np.abs(mix_f) > 32767.0))
    mix_i16 = np.clip(np.round(mix_f), -32768, 32767).astype(np.int16)
    stem_i16 = np.clip(np.round(stem * 32768.0), -32768, 32767).astype(np.int16)
    write_wav(mix_wav, mix_i16)
    write_wav(stem_wav, stem_i16)
    report = {"bgm_path": bgm_path, "bgm_source_duration_s": round(len(src) / SR, 3),
              "bgm_start_offset_s": bgm_start, "bgm_start_note": "沿用历史剪映缓存口径：跳过前 12s 近无声前奏，从 12.0s 起播",
              "bed": bed_wav, "total_frames": edl["total_frames"], "film_duration_s": round(end_t, 3),
              "target_rms_dbfs": target_rms, "source_active_rms_db": round(src_active_db, 2),
              "gain_db": round(gain_db, 2), "bgm_active_rms_after_gain_db": stem_active_rms,
              "bgm_rule": "发布版默认全片 BGM 开启；仅当 O 段同时满足“高潮片段+该段原片原本已有 BGM”才关我们的 BGM",
              "stop_qualification": {"stop_o_ids": [], "note": "本版未对任何 O 段判定为“高潮且原片自带 BGM”双条件齐备，按规则全片 BGM 保持开启（O 段为原片全电平，BGM 仍在）"},
              "final_o_id": edl["segments"][-1]["id"], "final_o_bgm_on": True,
              "o_stem_checks": o_rows,
              "mix_peak_raw": round(peak_raw, 1), "clip_count_raw": clip_raw, "clip_count": clip_count,
              "mix_rms_dbfs": round(rms_db(mix_i16.astype(np.float64) / 32768.0), 2),
              "mix_stem_saved": stem_wav, "mix_saved": mix_wav}
    with open(report_json, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--edl", default=os.path.join(ROOT, "中间产物", "EDL_决策.json"))
    ap.add_argument("--clean", default=os.path.join(ROOT, "中间产物", "发布版_去字幕_视频_V1.mp4"))
    ap.add_argument("--bed", default=os.path.join(ROOT, "中间产物", "成片音轨.wav"))
    ap.add_argument("--bgm", default=os.path.join(ROOT, "BGM", "TimeBack_剪映缓存_54b1a82e.mp3"))
    ap.add_argument("--out", default=os.path.join(ROOT, "中间产物", "发布版_无字幕_成品_V4.mp4"))
    ap.add_argument("--skip-mux", action="store_true")
    args = ap.parse_args()
    args.out = os.path.abspath(args.out)
    args.clean = os.path.abspath(args.clean)
    args.edl = os.path.abspath(args.edl)
    args.bed = os.path.abspath(args.bed)
    args.bgm = os.path.abspath(args.bgm)
    edl = json.load(open(args.edl, encoding="utf-8"))
    if not os.path.exists(args.clean):
        raise SystemExit("clean video missing: " + args.clean)
    ass_path = os.path.join(ROOT, "中间产物", "sub_release.ass")
    events, overlaps, wide, spaces = build_release_ass(edl, ass_path)
    if overlaps or wide or spaces:
        raise SystemExit("ASS 检查失败 overlaps=%d wide=%d spaces=%d" % (len(overlaps), len(wide), len(spaces)))
    with open(os.path.join(ROOT, "中间产物", "发布版_ASS事件.json"), "w", encoding="utf-8") as f:
        json.dump({"ass": ass_path, "style": {"FS": ASS_FS, "MarginV": ASS_MV, "outline": 4, "max_w": MAX_W},
                   "n_events": sum(1 for e in events if e["kind"] == "N"),
                   "o_events": sum(1 for e in events if e["kind"] == "O"),
                   "total_events": len(events), "events": events}, f, ensure_ascii=False, indent=2)
    print("ASS events=%d (N=%d O=%d) overlaps=0 wide=0 spaces=0" % (
        len(events), sum(1 for e in events if e["kind"] == "N"), sum(1 for e in events if e["kind"] == "O")), flush=True)
    mix_wav = os.path.join(ROOT, "中间产物", "发布版_混音音轨.wav")
    stem_wav = os.path.join(ROOT, "中间产物", "发布版_BGM声部.wav")
    rep = mix_bgm(edl, args.bed, args.bgm, mix_wav, stem_wav, os.path.join(ROOT, "中间产物", "发布版_BGM混合记录.json"))
    print("BGM gain=%.2fdB active=%.2fdB clips=%d mix_rms=%.2fdB" % (
        rep["gain_db"], rep["bgm_active_rms_after_gain_db"], rep["clip_count"], rep["mix_rms_dbfs"]), flush=True)
    if args.skip_mux:
        return 0
    dur = edl["total_frames"] / FPS
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", args.clean, "-i", mix_wav,
           "-vf", "subtitles=sub_release.ass:fontsdir=../字体", "-map", "0:v:0", "-map", "1:a:0",
           "-c:v", "libx264", "-crf", "17", "-preset", "fast", "-threads", "6", "-pix_fmt", "yuv420p", "-r", str(FPS),
           "-c:a", "aac", "-b:a", "192k", "-ar", str(SR), "-movflags", "+faststart", "-t", "%.4f" % dur, args.out]
    r = subprocess.run(cmd, cwd=os.path.join(ROOT, "中间产物"), capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise SystemExit("mux fail: " + r.stderr[:800])
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", args.out],
                                     capture_output=True, text=True, encoding="utf-8", errors="ignore").stdout)
    v = next(x for x in info["streams"] if x["codec_type"] == "video")
    a = next(x for x in info["streams"] if x["codec_type"] == "audio")
    selfcheck = {"output": args.out, "video": {"codec": v["codec_name"], "w": v["width"], "h": v["height"], "fps": v["r_frame_rate"],
                 "nb_frames": int(v.get("nb_frames", 0)), "duration": v.get("duration")},
                 "audio": {"codec": a["codec_name"], "sr": a["sample_rate"], "ch": a["channels"], "bitrate": a.get("bit_rate")},
                 "duration": info["format"]["duration"], "expected_frames": edl["total_frames"],
                 "frames_match": int(v.get("nb_frames", 0)) == edl["total_frames"],
                 "ass_events": len(events), "o_events": sum(1 for e in events if e["kind"] == "O"),
                 "size": os.path.getsize(args.out)}
    with open(os.path.join(ROOT, "中间产物", "发布版_合成自检.json"), "w", encoding="utf-8") as f:
        json.dump(selfcheck, f, ensure_ascii=False, indent=2)
    print(json.dumps(selfcheck, ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
