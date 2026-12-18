# -*- coding: utf-8 -*-
# 阶段5 合成审核片（单 pass 帧精确）：EDL → ASS 双字幕 + 音轨(0电平静音N段/TTS + O段全电平) + 单 pass concat + 一次编码
# 口径（《黑虎守村记》审核片 V1，30fps 1080x1922）：
#   TTS 入场 0.05s、N 段长=ceil((trim+0.12)*30)、相邻 N 句间静音≈0.12s；
#   ASS 字号 68（白芯高49px 对齐原字幕实测49px）、MarginV 585（解说白芯底 y1329 在原字幕白芯顶 y1337 上方 8px）、粗体白字黑边；
#   PlayRes 1080x1922；O 段源片全电平 atrim 按帧 round(f*44100/30)，0.08s 淡入淡出；整片仅片尾 0.15s 淡出（落在 O012 句尾）。
# 用法: python script\阶段5_合成.py [--encoder nvenc|x264] [--out 审核片_V1.mp4]
import json, math, os, subprocess, sys, wave
import numpy as np
from PIL import ImageFont

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = os.path.join(ROOT, "中间产物")
EDL = os.path.join(TMP, "EDL_决策.json")
OUT_DIR = os.path.join(ROOT, "成片")
SR = 48000; SRC_SR = 44100; FPS = 30
SPF = SR // FPS  # 1600
LEAD = int(0.05 * SR)  # 2400
FONT_DIR_REL = "../字体"
ASS_NAME = "sub_view.ass"
ASS_FS = 68
ASS_MV = 585
ASS_MAX_W = 952
_FONT = None


def tc(t):
    if t < 0: t = 0
    cs = int(round(t * 100)); h = cs // 360000; cs %= 360000; m = cs // 6000; cs %= 6000; s = cs // 100; c = cs % 100
    return "%d:%02d:%02d.%02d" % (h, m, s, c)


ASS_HEAD = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1922
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Microsoft YaHei,%d,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,0,2,60,60,%d,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" % (ASS_FS, ASS_MV)


def split_display(text):
    """按最终样式实测宽度拆单行显示事件（保留语义空格，禁超宽）。"""
    global _FONT
    if _FONT is None:
        # PIL 51px 字宽≈libass Fontsize 68 的白芯宽（按旧口径 75px↔FS100 比例缩放）
        _FONT = ImageFont.truetype(os.path.join(ROOT, "字体", "msyhbd.ttc"), 51)
    tokens = []
    for tok in text.split():
        w = _FONT.getlength(tok)
        if w <= ASS_MAX_W:
            tokens.append(tok)
        else:
            cur = ""
            for ch in tok:
                if cur and _FONT.getlength(cur + ch) > ASS_MAX_W:
                    tokens.append(cur); cur = ch
                else:
                    cur += ch
            if cur: tokens.append(cur)
    lines = []; cur = ""
    for tok in tokens:
        cand = tok if not cur else cur + tok  # 字幕屏幕无空格（空格只作分词/排版锚点）
        if cur and _FONT.getlength(cand) > ASS_MAX_W:
            lines.append(cur); cur = tok
        else:
            cur = cand
    if cur: lines.append(cur)
    return lines


def build_ass(edl):
    lines = [ASS_HEAD]; events = []
    for sg in edl["segments"]:
        if sg["type"] != "N":
            continue
        t0 = sg["out_start_frame"] / FPS
        seg_end = t0 + sg["frames"] / FPS
        start = t0 + 0.05
        end = min(seg_end - 0.02, t0 + 0.05 + sg["trim_s"] + 0.05)
        parts = split_display(sg["text"])
        weights = [max(1, len(p.replace(" ", ""))) for p in parts]; tot = sum(weights); acc = 0
        for part, w in zip(parts, weights):
            ps = start + (end - start) * acc / tot; acc += w; pe = start + (end - start) * acc / tot
            lines.append("Dialogue: 0,%s,%s,Default,,0,0,0,,%s\n" % (tc(ps), tc(pe), part))
            events.append({"id": sg["id"], "text": part, "start": round(ps, 2), "end": round(pe, 2),
                           "width_px": round(_FONT.getlength(part), 1) if _FONT else None})
    ass_path = os.path.join(TMP, ASS_NAME)
    with open(ass_path, "w", encoding="utf-8", newline="\n") as f:
        f.write("".join(lines))
    return ass_path, events


def read_wav_i16(path):
    w = wave.open(path, "rb"); ch = w.getnchannels(); sr = w.getframerate(); n = w.getnframes()
    a = np.frombuffer(w.readframes(n), dtype=np.int16); w.close()
    if ch == 1: a = np.repeat(a, 2)
    return a.reshape(-1, 2), sr


def build_o_audio(sg, o_dir):
    ep = sg["source"]["ep"]; src = os.path.join(ROOT, "原片", "第%d集.mp4" % ep)
    i0 = int(round(sg["source"]["start_frame"] * SRC_SR / FPS)); i1 = int(round(sg["source"]["end_frame_excl"] * SRC_SR / FPS))
    dur = (i1 - i0) / SRC_SR
    out = os.path.join(o_dir, "O_%s.wav" % sg["id"])
    af = ("atrim=start_sample=%d:end_sample=%d,asetpts=PTS-STARTPTS,"
          "aresample=%d,afade=t=in:st=0:d=0.08,afade=t=out:st=%.4f:d=0.08" % (i0, i1, SR, max(0.0, dur - 0.08)))
    r = subprocess.run(["ffmpeg", "-v", "error", "-i", src, "-af", af, "-ac", "2", "-c:a", "pcm_s16le", "-y", out],
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise RuntimeError("O audio fail %s: %s" % (sg["id"], r.stderr[:300]))
    return out


def build_audio(edl):
    o_dir = os.path.join(TMP, "O音频"); os.makedirs(o_dir, exist_ok=True)
    total_samples = edl["total_frames"] * SPF
    track = np.zeros((total_samples, 2), dtype=np.int16)
    for sg in edl["segments"]:
        if sg["type"] == "N":
            wav = os.path.join(ROOT, "解说配音", sg["trim_wav"])
            a, sr = read_wav_i16(wav)
            if sr != SR: raise RuntimeError("unexpected sr %s" % wav)
            off = sg["out_start_frame"] * SPF + LEAD
            if off + len(a) > (sg["out_start_frame"] + sg["frames"]) * SPF:
                raise RuntimeError("TTS overflow %s" % sg["id"])
            track[off:off + len(a)] = a
        elif sg["type"] == "O":
            wav = build_o_audio(sg, o_dir)
            a, sr = read_wav_i16(wav)
            mu = sg.get("mute_head_until_frame")
            if mu is not None:
                nzero = max(0, min(len(a), int((int(mu) - int(sg["source"]["start_frame"])) * SPF)))
                if nzero > 0:
                    a = a.copy()
                    a[:nzero] = 0
            exp = sg["frames"] * SPF
            if len(a) > exp: a = a[:exp]
            elif len(a) < exp: a = np.vstack([a, np.zeros((exp - len(a), 2), dtype=np.int16)])
            off = sg["out_start_frame"] * SPF
            track[off:off + exp] = a
    # 整片片尾淡出 0.15s（只落在 O012 句尾）
    fade = int(0.15 * SR)
    ramp = np.linspace(1.0, 0.0, fade).astype(np.float32)
    track[-fade:] = (track[-fade:].astype(np.float32) * ramp[:, None]).astype(np.int16)
    out = os.path.join(TMP, "成片音轨.wav")
    w = wave.open(out, "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(track.tobytes()); w.close()
    return out


def encoder_args(name):
    if name == "nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p1", "-cq", "26", "-pix_fmt", "yuv420p"]
    return ["-c:v", "libx264", "-crf", "17", "-preset", "fast", "-pix_fmt", "yuv420p"]


def run_render(edl, audio_wav, out_mp4, encoder="nvenc"):
    segs = edl["segments"]
    cmd = ["ffmpeg", "-v", "error", "-stats", "-y"]
    fg = []; idx = 0
    for sg in segs:
        ep = sg["source"]["ep"]; src = os.path.join(ROOT, "原片", "第%d集.mp4" % ep)
        S = sg["source"]["start_frame"]; L = sg["frames"]
        ss = max(0.0, (S - 0.5) / FPS)
        cmd += ["-ss", "%.4f" % ss, "-i", src]
        fg.append("[%d:v]trim=end_frame=%d,setpts=PTS-STARTPTS[v%d]" % (idx, L, idx)); idx += 1
    cmd += ["-i", audio_wav]
    aidx = idx
    concat_in = "".join("[v%d]" % i for i in range(len(segs)))
    fg.append("%sconcat=n=%d:v=1:a=0[vcat]" % (concat_in, len(segs)))
    fg.append("[vcat]subtitles=%s:fontsdir=%s[vout]" % (ASS_NAME, FONT_DIR_REL))
    cmd += ["-filter_complex", ";".join(fg), "-map", "[vout]", "-map", "%d:a" % aidx]
    cmd += encoder_args(encoder)
    cmd += ["-r", "30", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"]
    cmd += ["-t", "%.4f" % (edl["total_frames"] / FPS), "-movflags", "+faststart", out_mp4]
    open(os.path.join(TMP, "_ffmpeg合成cmd.txt"), "w", encoding="utf-8").write(" ".join(cmd))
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
    if enc not in ("nvenc", "x264"): raise SystemExit("unknown encoder")
    out_mp4 = os.path.join(OUT_DIR, args[args.index("--out") + 1] if "--out" in args else "审核片_V1.mp4")
    edl = json.load(open(EDL, encoding="utf-8"))
    print("EDL total_frames=%d total=%.2fs segs=%d" % (edl["total_frames"], edl["total_s"], edl["segment_count"]))
    ass_path, events = build_ass(edl)
    over = [e for e in events if e["width_px"] and e["width_px"] > ASS_MAX_W]
    print("ASS ->", ass_path, "events=", len(events), "overwidth=", len(over))
    if over:
        print("OVERWIDTH:", over[:5])
    audio_wav = build_audio(edl)
    os.makedirs(OUT_DIR, exist_ok=True)
    run_render(edl, audio_wav, out_mp4, enc)
    info = probe(out_mp4)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = next(s for s in info["streams"] if s["codec_type"] == "audio")
    nb = int(v.get("nb_frames", 0)); dur = float(info["format"]["duration"])
    check = {"output": out_mp4, "encoder": enc,
             "video": {"codec": v["codec_name"], "w": v["width"], "h": v["height"], "fps": v["r_frame_rate"], "nb_frames": nb, "duration": v.get("duration")},
             "audio": {"codec": a["codec_name"], "sample_rate": a["sample_rate"], "channels": a["channels"], "bitrate": a.get("bit_rate")},
             "container_duration": dur, "expected_frames": edl["total_frames"], "frames_match": nb == edl["total_frames"],
             "duration_diff_s": round(dur - edl["total_frames"] / FPS, 3), "audible": os.path.getsize(out_mp4) > 1000,
             "ass_events": len(events), "ass_overwidth": len(over)}
    json.dump(check, open(os.path.join(TMP, "合成自检.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    json.dump(events, open(os.path.join(TMP, "ass_events.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(json.dumps(check, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
