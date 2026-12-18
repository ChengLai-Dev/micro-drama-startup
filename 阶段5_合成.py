# -*- coding: utf-8 -*-
# 阶段5 合成审核片/看片版（单 pass 帧精确；通用：剧规格/fps/源采样率/字幕样式与时间参数全部来自 EDL + 分析\ASS样式.json）
# 用法: python 阶段5_合成.py --drama-dir 工作区\<剧名> [--encoder nvenc|x264] [--out 成片\审核片_V1.mp4]
# 输入: <剧>\中间产物\EDL_决策.json、<剧>\解说配音\Nxxx_trim.wav、<剧>\分析\ASS样式.json（review 段）
# 输出: <剧>\中间产物\sub_view.ass、成片音轨.wav、ass_events.json、合成自检.json、<out>
# 口径: N 段原片静音 + TTS 延迟 tts_lead_s 入场；O 段原片全电平（按该集真实采样率 atrim + 淡入淡出）；
#       字幕单轨 ASS（看片版双字幕：N 解说叠加在原字幕带上方/下方由 review.margin_v 标定决定，原片烧录字幕保留原位）。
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

REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
if os.path.join(REPO_ROOT, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(REPO_ROOT, "tools"))
from 剧配置 import (resolve_drama_dir, load_profile, find_repo_root, probe_video,
                    resolve_drama_path, resolve_cli_out, resolve_fps,
                    next_versioned_path, resolve_source_path)  # noqa: E402

try:
    REPO_ROOT = find_repo_root()
except SystemExit:
    pass

SR = 48000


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


def load_style(drama_dir, section="review"):
    p = os.path.join(drama_dir, "分析", "ASS样式.json")
    if not os.path.isfile(p):
        raise SystemExit("[阶段5合成] 缺少该剧字幕样式配置 %s（参考 review/release 字段；或从旧脚本常量迁出）" % p)
    cfg = json.load(open(p, encoding="utf-8"))
    st = cfg.get(section)
    if not isinstance(st, dict):
        raise SystemExit("[阶段5合成] %s 缺少 %s 段" % (p, section))
    return st


def ass_head(st, width, height):
    return """[Script Info]
ScriptType: v4.00+
PlayResX: %d
PlayResY: %d
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,%s,%s,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,0,2,60,60,%s,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" % (width, height, st.get("font_name", "Microsoft YaHei"), st["ass_fs"], st["margin_v"])


def split_lines(text, font, max_w, keep_space):
    """按最终样式实测宽度拆单行字幕；只拆显示行，不改解说文本。keep_space 决定词间是否保留排版空格。"""
    parts = []
    for tok in text.split():
        if font.getlength(tok) <= max_w:
            parts.append(tok)
        else:
            cur = ""
            for ch in tok:
                if cur and font.getlength(cur + ch) > max_w:
                    parts.append(cur)
                    cur = ch
                else:
                    cur += ch
            if cur:
                parts.append(cur)
    lines, cur = [], ""
    for tok in parts:
        cand = tok if not cur else (cur + (" " if keep_space else "") + tok)
        if cur and font.getlength(cand) > max_w:
            lines.append(cur)
            cur = tok
        else:
            cur = cand
    if cur:
        lines.append(cur)
    return lines or [""]


def build_ass(edl, st, drama_dir, tmp_dir, fps, width, height, ass_name="sub_view.ass"):
    font_path = os.path.join(drama_dir, st["font_file"])
    if not os.path.isfile(font_path):
        raise SystemExit("[阶段5合成] 字体文件不存在: %s" % font_path)
    font = ImageFont.truetype(font_path, int(st["font_px"]))
    max_w = float(st["max_w"])
    keep_space = bool(st.get("keep_space", True))
    ass_path = os.path.join(tmp_dir, ass_name)
    lines = [ass_head(st, width, height)]
    events = []
    for sg in edl["segments"]:
        if sg["type"] != "N":
            continue
        t0 = sg["out_start_frame"] / fps
        seg_end = t0 + sg["frames"] / fps
        start = t0 + float(st["ass_start_offset_s"])
        end = min(seg_end - float(st.get("ass_end_safe_s", 0.02)),
                  t0 + float(st["tts_lead_s"]) + float(sg["trim_s"]) + float(st["ass_tail_pad_s"]))
        if end <= start:
            print("[阶段5合成] 警告：%s 字幕时长非正（start=%.3f end=%.3f，段过短或 trim_s/lead 偏大），"
                  "已夹到 0.02s；请复核 EDL 与 ASS样式 时序参数" % (sg["id"], start, end), flush=True)
            end = start + 0.02
        parts = split_lines(sg["text"], font, max_w, keep_space)
        weights = [max(1, len(p.replace(" ", ""))) for p in parts]
        tot = sum(weights)
        acc = 0
        for part, w in zip(parts, weights):
            ps = start + (end - start) * acc / tot
            acc += w
            pe = start + (end - start) * acc / tot
            lines.append("Dialogue: 0,%s,%s,Default,,0,0,0,,%s\n" % (tc(ps), tc(pe), part))
            events.append({"id": sg["id"], "text": part, "start": round(ps, 2), "end": round(pe, 2),
                           "width_px": round(font.getlength(part), 1)})
    body = "".join(lines)
    with open(ass_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(body)
    # 固定名 sub_view.ass 作为「最近一次」指针保留，版本化文件供下游按版本取用
    if ass_name != "sub_view.ass":
        with open(os.path.join(tmp_dir, "sub_view.ass"), "w", encoding="utf-8", newline="\n") as f:
            f.write(body)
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


def source_path_for(profile, ep):
    p = profile["sources"].get(ep)
    if p and os.path.isfile(p):
        return p
    return resolve_source_path(os.path.join(profile["drama_dir"], "原片"),
                               profile["source_pattern"], ep)


def build_o_audio(sg, o_dir, profile, fps, st):
    ep = int(sg["source"]["ep"])
    src = source_path_for(profile, ep)
    src_sr = int(profile["ep_info"].get(ep, {}).get("sample_rate") or probe_video(src)["sample_rate"] or 0)
    if src_sr <= 0:
        raise RuntimeError("无法测定源音频采样率: %s" % src)
    S, E = int(sg["source"]["start_frame"]), int(sg["source"]["end_frame_excl"])
    i0 = int(round(S * src_sr / fps))
    i1 = int(round(E * src_sr / fps))
    dur = (i1 - i0) / float(src_sr)
    fade = float(st.get("o_fade_s", 0.08))
    ff = max(0.0, dur - fade)
    out = os.path.join(o_dir, "O_%s.wav" % sg["id"])
    af = ("atrim=start_sample=%d:end_sample=%d,asetpts=PTS-STARTPTS,aresample=%d,"
          "afade=t=in:st=0:d=%.4f,afade=t=out:st=%.4f:d=%.4f" % (i0, i1, SR, fade, ff, fade))
    cmd = ["ffmpeg", "-v", "error", "-i", src, "-af", af, "-ac", "2", "-c:a", "pcm_s16le", "-y", out]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise RuntimeError("O audio fail %s: %s" % (sg["id"], r.stderr[:300]))
    return out


def build_audio(edl, profile, tmp_dir, fps, st):
    o_dir = os.path.join(tmp_dir, "O音频")
    os.makedirs(o_dir, exist_ok=True)
    total_samples = int(round(int(edl["total_frames"]) * SR / fps))
    track = np.zeros((total_samples, 2), dtype=np.int16)
    for sg in edl["segments"]:
        if sg["type"] != "N":
            continue
        wav = os.path.join(profile["drama_dir"], "解说配音", sg["trim_wav"])
        a, sr = read_wav_i16(wav)
        if sr != SR:
            raise RuntimeError("unexpected sr %s (%s)" % (sr, wav))
        off = int(round(sg["out_start_frame"] * SR / fps)) + int(round(float(st["tts_lead_s"]) * SR))
        seg_end = int(round((sg["out_start_frame"] + sg["frames"]) * SR / fps))
        if off + len(a) > seg_end:
            raise RuntimeError("TTS overflow %s: 音频 %d 样本 + 延迟越过段尾 %d（trim=%.3fs frames=%d fps=%s lead=%.2fs）"
                               % (sg["id"], len(a), seg_end, float(sg["trim_s"]), int(sg["frames"]), fps,
                                  float(st["tts_lead_s"])))
        end = min(total_samples, off + len(a))
        if end > off:
            track[off:end] = np.clip(track[off:end].astype(np.int32) + a[:end - off].astype(np.int32),
                                     -32768, 32767).astype(np.int16)
    for sg in edl["segments"]:
        if sg["type"] != "O":
            continue
        wav = build_o_audio(sg, o_dir, profile, fps, st)
        a, sr = read_wav_i16(wav)
        if sr != SR:
            raise RuntimeError("O resample fail %s sr=%s" % (sg["id"], sr))
        exp = int(round(int(sg["frames"]) * SR / fps))
        if len(a) > exp:
            a = a[:exp]
        elif len(a) < exp:
            a = np.concatenate([a, np.zeros((exp - len(a), 2), dtype=np.int16)], axis=0)
        off = int(round(sg["out_start_frame"] * SR / fps))
        end = min(total_samples, off + exp)
        track[off:end] = a[:end - off]
    fade_s = float(st.get("fade_tail_s", 0.0))
    fade = int(round(fade_s * SR))
    if fade > 0 and total_samples > 0:
        fade = min(fade, total_samples)
        ramp = np.linspace(1.0, 0.0, fade).astype(np.float32)
        track[-fade:] = (track[-fade:].astype(np.float32) * ramp[:, None]).astype(np.int16)
    out = os.path.join(tmp_dir, "成片音轨.wav")
    w = wave.open(out, "wb")
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes(track.tobytes())
    w.close()
    return out


def encoder_args(name):
    if name == "nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p1", "-cq", "26", "-pix_fmt", "yuv420p"]
    return ["-c:v", "libx264", "-crf", "17", "-preset", "fast", "-pix_fmt", "yuv420p"]


def run_render(edl, audio_wav, out_mp4, encoder, profile, tmp_dir, fps,
               ass_name="sub_view.ass", font_dir=None):
    segs = edl["segments"]
    cmd = ["ffmpeg", "-v", "error", "-stats", "-y"]
    fg, idx = [], 0
    for sg in segs:
        ep = int(sg["source"]["ep"])
        src = source_path_for(profile, ep)
        S, L = int(sg["source"]["start_frame"]), int(sg["frames"])
        ss = max(0.0, (S - 0.5) / fps)
        cmd += ["-ss", "%.4f" % ss, "-i", src]
        fg.append("[%d:v]trim=end_frame=%d,setpts=PTS-STARTPTS[v%d]" % (idx, L, idx))
        idx += 1
    cmd += ["-i", audio_wav]
    aidx = idx
    concat_in = "".join("[v%d]" % i for i in range(len(segs)))
    fg.append("%sconcat=n=%d:v=1:a=0[vcat]" % (concat_in, len(segs)))
    font_abs = font_dir or os.path.join(profile["drama_dir"], "字体")
    font_rel = os.path.relpath(font_abs, tmp_dir).replace("\\", "/")
    fg.append("[vcat]subtitles=%s:fontsdir=%s[vout]" % (ass_name, font_rel))
    cmd += ["-filter_complex", ";".join(fg), "-map", "[vout]", "-map", "%d:a" % aidx]
    cmd += encoder_args(encoder)
    cmd += ["-r", ("%d" % fps if float(fps).is_integer() else str(fps)), "-ar", str(SR), "-ac", "2",
            "-c:a", "aac", "-b:a", "192k"]
    cmd += ["-t", "%.4f" % (int(edl["total_frames"]) / fps), "-movflags", "+faststart", out_mp4]
    with open(os.path.join(tmp_dir, "_ffmpeg合成cmd.txt"), "w", encoding="utf-8") as f:
        f.write(" ".join(cmd))
    r = subprocess.run(cmd, cwd=tmp_dir, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    print(r.stderr[-1500:], flush=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg render failed: %s" % r.stderr[:800])
    return out_mp4


def main(argv=None):
    ap = argparse.ArgumentParser(description="阶段5 合成审核片（通用：读 EDL + ASS样式.json + 剧规格）")
    ap.add_argument("--drama-dir", default=None, help="剧工作区（默认 DRAMA_DIR / 当前剧）")
    ap.add_argument("--edl", default=None, help="EDL JSON（默认 <剧>\\中间产物\\EDL_决策.json）")
    ap.add_argument("--out", default=None, help="输出 mp4（默认按版本递增 <剧>\\成片\\审核片_V{N+1}.mp4，不覆盖旧片）")
    ap.add_argument("--encoder", choices=["nvenc", "x264"], default="nvenc")
    ap.add_argument("--style-section", default="review")
    args = ap.parse_args(argv)
    drama_dir = resolve_drama_dir(args.drama_dir, script_file=__file__, repo_root=REPO_ROOT)
    profile = load_profile(drama_dir)
    edl_path = resolve_drama_path(drama_dir, args.edl) if args.edl else os.path.join(drama_dir, "中间产物", "EDL_决策.json")
    if not os.path.isfile(edl_path):
        raise SystemExit("[阶段5合成] EDL 不存在: %s" % edl_path)
    edl = json.load(open(edl_path, encoding="utf-8"))
    fps = resolve_fps(edl=edl, profile=profile)
    W, H = int(profile["width"] or 0), int(profile["height"] or 0)
    if W <= 0 or H <= 0:
        raise SystemExit("[阶段5合成] 剧规格宽高未知（%dx%d）：补 分析\\素材清单.json 或确认原片可 ffprobe" % (W, H))
    # 混帧率保护：EDL 用单一 fps 换算源帧↔时间，各集 fps 不一致会静默取错音频/字幕位置
    bad_fps = []
    for sg in edl["segments"]:
        ep = int(sg["source"]["ep"])
        ep_fps = profile["ep_info"].get(ep, {}).get("fps")
        if ep_fps and abs(float(ep_fps) - fps) > 0.01 and ep not in bad_fps:
            bad_fps.append(ep)
    if bad_fps:
        raise SystemExit("[阶段5合成] 以下集 fps 与 EDL fps=%.3f 不一致，帧↔时间换算会错位：%s"
                         % (fps, sorted(bad_fps)))
    st = load_style(drama_dir, args.style_section)
    tmp_dir = os.path.join(drama_dir, "中间产物")
    os.makedirs(tmp_dir, exist_ok=True)
    if args.out:
        out_mp4 = resolve_cli_out(drama_dir, args.out, os.path.join(drama_dir, "成片"))
    else:
        out_mp4 = next_versioned_path(os.path.join(drama_dir, "成片"), "审核片_")
        print("未指定 --out，按版本递增输出（不覆盖旧片）：%s" % out_mp4, flush=True)
    os.makedirs(os.path.dirname(out_mp4), exist_ok=True)

    m_ver = re.search(r"_V(\d+)", os.path.basename(out_mp4))
    ass_name = "sub_view_V%s.ass" % m_ver.group(1) if m_ver else "sub_view.ass"
    print("EDL total_frames=%d total=%.2fs segs=%d fps=%s %dx%d" % (
        edl["total_frames"], edl["total_frames"] / fps, len(edl["segments"]), fps, W, H), flush=True)
    ass_path, events = build_ass(edl, st, drama_dir, tmp_dir, fps, W, H, ass_name)
    print("ASS ->", ass_path, "events=", len(events), flush=True)
    audio_wav = build_audio(edl, profile, tmp_dir, fps, st)
    print("audio ->", audio_wav, flush=True)
    font_dir = os.path.dirname(os.path.join(drama_dir, st["font_file"]))
    run_render(edl, audio_wav, out_mp4, args.encoder, profile, tmp_dir, fps,
               ass_name=ass_name, font_dir=font_dir)
    pr = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", out_mp4],
        capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if pr.returncode != 0:
        raise SystemExit("[阶段5合成] ffprobe 成片失败：%s\n%s" % (out_mp4, (pr.stderr or "")[:300]))
    info = json.loads(pr.stdout)
    v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
    a = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), None)
    if v is None or a is None:
        raise SystemExit("[阶段5合成] 成片缺视频或音频流：%s" % out_mp4)
    nb = int(v.get("nb_frames", 0))
    check = {
        "output": out_mp4, "encoder": args.encoder, "fps": fps, "size": [W, H],
        "ass_file": ass_name,
        "video": {"codec": v["codec_name"], "w": v["width"], "h": v["height"], "fps": v["r_frame_rate"],
                  "nb_frames": nb, "duration": v.get("duration")},
        "audio": {"codec": a["codec_name"], "sample_rate": a["sample_rate"], "channels": a["channels"],
                  "bitrate": a.get("bit_rate")},
        "container_duration": info["format"]["duration"],
        "expected_frames": edl["total_frames"], "frames_match": nb == edl["total_frames"],
        "duration_diff_s": round(float(info["format"]["duration"]) - edl["total_frames"] / fps, 3),
        "audible": os.path.getsize(out_mp4) > 1000,
        "ass_events": len(events),
    }
    with open(os.path.join(tmp_dir, "合成自检.json"), "w", encoding="utf-8") as f:
        json.dump(check, f, ensure_ascii=False, indent=2)
    with open(os.path.join(tmp_dir, "ass_events.json"), "w", encoding="utf-8") as f:
        json.dump(events, f, ensure_ascii=False, indent=2)
    print(json.dumps(check, ensure_ascii=False, indent=2))
    if nb != int(edl["total_frames"]):
        raise SystemExit("[阶段5合成] 成片帧数 %d ≠ EDL total_frames %d（自检已落盘，请复核）：%s"
                         % (nb, int(edl["total_frames"]), out_mp4))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
