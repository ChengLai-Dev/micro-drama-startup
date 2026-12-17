# -*- coding: utf-8 -*-
# 阶段5 合成审核片（单 pass 帧精确）：EDL → ASS 字幕 + 音轨 + 单 pass concat + 烧录字幕 + 编码
# 编码默认 nvenc（p1 cq26，样本验收已过见 分析\流程优化_验收\NVENC样本验收.md）；发布母带/未验收用 --encoder x264
# 解码保持 CPU 软解：本机实测 -hwaccel cuda 解码比 20 核 CPU 软解慢（验收记录含解码探针），GPU 只用于 NVENC 编码
# 用法: python script\阶段5_合成.py [--encoder nvenc|x264] [--out 成片\审核片_V1.mp4]
# 口径：
#   N 段：原片音频完全静音(不取原片音轨) + TTS(trim wav, loudnorm I=-13) 延迟 0.05s 入场、尾部≥0.07s（N 段长 ceil((trim+0.12)*30)）
#   O 段：原片全电平（源 44.1k 采样点 atrim 精确切）+ 0.08s 淡入淡出（落在气口）
#   整片仅片尾淡出 0.3s；字幕单轨 ASS（看片版双字幕：解说字幕置于原字幕带上方 FS106/MarginV500，白芯 y1332-1409，原字幕白芯顶 1418，留 9px；原片烧录字幕保留原位）
#   单 pass：103 段输入 -ss 精准定位 → trim=end_frame=L → setpts → concat → subtitles → 一次编码
import json
import math
import os
import subprocess
import sys
import wave

import numpy as np
from PIL import ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EDL = os.path.join(ROOT, "中间产物", "EDL_决策.json")
SR = 48000
SRC_SR = 44100  # 1470 samples/frame @30fps
FPS = 30
SAMPLES_PER_FRAME = SR // FPS  # 1600
LEAD = int(0.05 * SR)
OUT_VIDEO_DIR = os.path.join(ROOT, "成片")
TMP = os.path.join(ROOT, "中间产物")
FONT_DIR = "../字体"
ASS_NAME = "sub_view.ass"

ASS_HEAD = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Microsoft YaHei,106,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,0,2,60,60,500,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def tc(t):
    if t < 0:
        t = 0
    cs = int(round(t * 100))
    h = cs // 360000
    cs %= 360000
    m = cs // 6000
    cs %= 6000
    s = cs // 100
    c = cs % 100
    return "%d:%02d:%02d.%02d" % (h, m, s, c)


ASS_FONT_SIZE = 79  # FS106 实测白芯高 78px（原字幕白芯 76-83px）；PIL 79px 宽≈libass FS106 白芯宽
ASS_MAX_TEXT_W = 944  # 安全宽 1080-2*60=960，留余量
_ASS_FONT = None


def display_lines(text):
    """按最终样式实测宽度拆单行字幕事件；只拆显示行，不改解说文本/发音。"""
    global _ASS_FONT
    if _ASS_FONT is None:
        _ASS_FONT = ImageFont.truetype(os.path.join(ROOT, "字体", "msyhbd.ttc"), ASS_FONT_SIZE)
    tokens = []
    for tok in text.split():
        if _ASS_FONT.getlength(tok) <= ASS_MAX_TEXT_W:
            tokens.append(tok)
        else:
            cur = ""
            for ch in tok:
                if cur and _ASS_FONT.getlength(cur + ch) > ASS_MAX_TEXT_W:
                    tokens.append(cur)
                    cur = ch
                else:
                    cur += ch
            if cur:
                tokens.append(cur)
    lines = []
    cur = ""
    for tok in tokens:
        cand = tok if not cur else cur + " " + tok
        if cur and _ASS_FONT.getlength(cand) > ASS_MAX_TEXT_W:
            lines.append(cur)
            cur = tok
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines


def build_ass(edl):
    lines = [ASS_HEAD]
    events = []
    for sg in edl["segments"]:
        if sg["type"] != "N":
            continue
        t0 = sg["out_start_frame"] / FPS
        start = t0 + 0.05
        seg_end = t0 + sg["frames"] / FPS
        end = min(t0 + 0.05 + sg["trim_s"], seg_end - 0.02)
        parts = display_lines(sg["text"])
        weights = [max(1, len(p.replace(" ", ""))) for p in parts]
        total_w = sum(weights)
        acc = 0
        for part, w in zip(parts, weights):
            ps = start + (end - start) * acc / total_w
            acc += w
            pe = start + (end - start) * acc / total_w
            lines.append("Dialogue: 0,%s,%s,Default,,0,0,0,,%s\n" % (tc(ps), tc(pe), part))
            events.append({"id": sg["id"], "text": part, "start": round(ps, 2), "end": round(pe, 2)})
    ass_path = os.path.join(TMP, ASS_NAME)
    with open(ass_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("".join(lines))
    return ass_path, events


def read_wav_i16(path):
    w = wave.open(path, "rb")
    ch = w.getnchannels()
    sr = w.getframerate()
    n = w.getnframes()
    a = np.frombuffer(w.readframes(n), dtype=np.int16)
    w.close()
    if ch == 1:
        a = np.repeat(a, 2)
    return a.reshape(-1, 2), sr


def build_o_audio(sg, o_dir):
    ep = sg["source"]["ep"]
    src = os.path.join(ROOT, "原片", "第%d集.mp4" % ep)
    i0 = sg["source"]["start_frame"] * 1470
    i1 = sg["source"]["end_frame_excl"] * 1470
    dur = (i1 - i0) / SRC_SR
    out = os.path.join(o_dir, "O_%s.wav" % sg["id"])
    af = ("atrim=start_sample=%d:end_sample=%d,asetpts=PTS-STARTPTS,"
          "afade=t=in:st=0:d=0.08,afade=t=out:st=%.4f:d=0.08" % (i0, i1, dur - 0.08))
    cmd = ["ffmpeg", "-v", "error", "-i", src, "-af", af, "-ar", str(SR), "-ac", "2",
           "-c:a", "pcm_s16le", "-y", out]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise RuntimeError("O audio decode fail %s: %s" % (sg["id"], r.stderr[:300]))
    return out


def build_audio(edl):
    o_dir = os.path.join(TMP, "O音频")
    os.makedirs(o_dir, exist_ok=True)
    total_samples = edl["total_frames"] * SAMPLES_PER_FRAME
    track = np.zeros((total_samples, 2), dtype=np.int16)
    # N 段 TTS
    for sg in edl["segments"]:
        if sg["type"] != "N":
            continue
        wav = os.path.join(ROOT, "解说配音", sg["trim_wav"])
        a, sr = read_wav_i16(wav)
        if sr != SR:
            raise RuntimeError("unexpected sr %s" % wav)
        off = sg["out_start_frame"] * SAMPLES_PER_FRAME + LEAD
        end = off + len(a)
        if end > total_samples:
            raise RuntimeError("TTS overflow %s" % sg["id"])
        track[off:end] = np.clip(track[off:end].astype(np.int32) + a.astype(np.int32), -32768, 32767).astype(np.int16)
    # O 段原声
    for sg in edl["segments"]:
        if sg["type"] != "O":
            continue
        wav = build_o_audio(sg, o_dir)
        a, sr = read_wav_i16(wav)
        exp = sg["frames"] * SAMPLES_PER_FRAME
        if len(a) != exp:
            # 以期望样本数为准：多退少补（重采样舍入差 <2ms）
            if len(a) > exp:
                a = a[:exp]
            else:
                pad = np.zeros((exp - len(a), 2), dtype=np.int16)
                a = np.concatenate([a, pad], axis=0)
        off = sg["out_start_frame"] * SAMPLES_PER_FRAME
        track[off:off + exp] = a
    # 整片片尾淡出 0.3s
    fade = int(0.3 * SR)
    ramp = np.linspace(1.0, 0.0, fade).astype(np.float32)
    track[-fade:] = (track[-fade:].astype(np.float32) * ramp[:, None]).astype(np.int16)
    out = os.path.join(TMP, "成片音轨.wav")
    w = wave.open(out, "wb")
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(track.tobytes())
    w.close()
    return out


def encoder_args(name):
    if name == "nvenc":
        # 验收通过参数（20s 全链路 3.65x、PSNR 49.02dB、体积 -2.3%；全片 68 段 3.80x）
        return ["-c:v", "h264_nvenc", "-preset", "p1", "-cq", "26", "-pix_fmt", "yuv420p"]
    return ["-c:v", "libx264", "-crf", "17", "-preset", "fast", "-pix_fmt", "yuv420p"]


def run_render(edl, audio_wav, out_mp4, encoder="nvenc"):
    segs = edl["segments"]
    cmd = ["ffmpeg", "-v", "error", "-stats", "-y"]
    idx = 0
    fg = []
    for sg in segs:
        ep = sg["source"]["ep"]
        src = os.path.join(ROOT, "原片", "第%d集.mp4" % ep)
        S = sg["source"]["start_frame"]
        L = sg["frames"]
        ss = max(0.0, (S - 0.5) / FPS)
        cmd += ["-ss", "%.4f" % ss, "-i", src]
        fg.append("[%d:v]trim=end_frame=%d,setpts=PTS-STARTPTS[v%d]" % (idx, L, idx))
        idx += 1
    # 音频输入
    cmd += ["-i", audio_wav]
    aidx = idx
    concat_in = "".join("[v%d]" % i for i in range(len(segs)))
    fg.append("%sconcat=n=%d:v=1:a=0[vcat]" % (concat_in, len(segs)))
    fg.append("[vcat]subtitles=%s:fontsdir=%s[vout]" % (ASS_NAME, FONT_DIR))
    cmd += ["-filter_complex", ";".join(fg), "-map", "[vout]", "-map", "%d:a" % aidx]
    cmd += encoder_args(encoder)
    cmd += ["-r", "30", "-c:a", "aac", "-b:a", "192k"]
    cmd += ["-t", "%.4f" % (edl["total_frames"] / FPS)]
    cmd += ["-movflags", "+faststart", out_mp4]
    with open(os.path.join(TMP, "_ffmpeg合成cmd.txt"), "w", encoding="utf-8") as f:
        f.write(" ".join(cmd))
    r = subprocess.run(cmd, cwd=TMP, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    print(r.stderr[-1500:], flush=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg render failed: %s" % r.stderr[:800])
    return out_mp4


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    return json.loads(r.stdout)


def main():
    args = sys.argv[1:]
    enc = args[args.index("--encoder") + 1] if "--encoder" in args else "nvenc"
    if enc not in ("nvenc", "x264"):
        raise SystemExit("unknown --encoder %s (expected nvenc|x264)" % enc)
    out_mp4 = os.path.join(OUT_VIDEO_DIR, args[args.index("--out") + 1] if "--out" in args else "审核片_V1.mp4")
    edl = json.load(open(EDL, encoding="utf-8"))
    print("EDL total_frames=%d total=%.2fs segs=%d" % (edl["total_frames"], edl["total_s"], edl["segment_count"]))
    ass_path, events = build_ass(edl)
    print("ASS ->", ass_path, "events=", len(events))
    audio_wav = build_audio(edl)
    print("audio ->", audio_wav)
    os.makedirs(OUT_VIDEO_DIR, exist_ok=True)
    run_render(edl, audio_wav, out_mp4, enc)
    # 合成自检
    info = probe(out_mp4)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = next(s for s in info["streams"] if s["codec_type"] == "audio")
    dur = float(info["format"]["duration"])
    nb = int(v.get("nb_frames", 0))
    check = {
        "output": out_mp4,
        "encoder": enc,
        "video": {"codec": v["codec_name"], "w": v["width"], "h": v["height"], "fps": v["r_frame_rate"],
                  "nb_frames": nb, "duration": v.get("duration")},
        "audio": {"codec": a["codec_name"], "sample_rate": a["sample_rate"], "channels": a["channels"],
                  "bitrate": a.get("bit_rate")},
        "container_duration": dur,
        "expected_frames": edl["total_frames"],
        "frames_match": nb == edl["total_frames"],
        "duration_diff_s": round(dur - edl["total_frames"] / FPS, 3),
        "audible": os.path.getsize(out_mp4) > 1000,
    }
    with open(os.path.join(TMP, "合成自检.json"), "w", encoding="utf-8") as f:
        json.dump(check, f, ensure_ascii=False, indent=2)
    print(json.dumps(check, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
