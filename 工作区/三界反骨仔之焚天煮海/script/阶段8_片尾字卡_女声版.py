# -*- coding: utf-8 -*-
# 片尾 CTA 字卡（女声版 · 50% 大字 + 加间距）：晓晓念「红果短剧搜 老头挽歌 观看完整版」，念完后续停 3 秒
# 输入: 成片\发布版_V5_水印.mp4（正片，尾 15s 已停 BGM）
# 输出: 成片\发布版_V5_最终版.mp4（正片 + 女声字卡段，追加卡段音频=女声+静音）
import json
import math
import os
import subprocess
import sys
import wave

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = os.path.join(ROOT, "中间产物")
FPS = 30
SR = 48000
W, H = 1920, 1080
FONT = os.path.join(ROOT, "字体", "msyhbd.ttc")
VOICE_MP3 = os.path.join(ROOT, "审核", "CTA女声试听_Xiaoxiao.mp3")
FILM = os.path.join(ROOT, "成片", "发布版_V5_水印.mp4")
FILM_MIX_WAV = os.path.join(TMP, "发布版_混音音轨.wav")
CLEAN = os.path.join(TMP, "发布版_去字幕_V5.mp4")
OUT = os.path.join(ROOT, "成片", "发布版_V5_最终版.mp4")
CARD_PNG = os.path.join(ROOT, "审核", "片尾字卡_50_女声版.png")
LEAD_S = 0.15
TAIL_HOLD_S = 3.0
PAD_TOTAL_S = 0.10  # 正片尾到卡段人声起点的额外静音（含 LEAD）


def trim_voice():
    norm = os.path.join(TMP, "CTA女声_norm.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", VOICE_MP3, "-af", "loudnorm=I=-13:TP=-2:LRA=11",
                    "-ar", str(SR), "-ac", "2", "-c:a", "pcm_s16le", norm], check=True)
    w = wave.open(norm, "rb"); sr = w.getframerate(); ch = w.getnchannels()
    raw = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).reshape(-1, ch); w.close()
    mono = raw.astype(np.float32).mean(axis=1) / 32768.0
    nwin = int(sr * 0.01)
    n = len(mono) // nwin
    rms = np.sqrt(np.mean(mono[:n * nwin].reshape(n, nwin) ** 2, axis=1))
    db = 20 * np.log10(rms + 1e-9)
    idx = np.where(db > -40.0)[0]
    head = max(0.0, idx[0] * 0.01 - 0.04)
    tail = min(len(mono) / sr, (idx[-1] + 1) * 0.01 + 0.07)
    i0 = int(round(head * sr)); i1 = int(round(tail * sr))
    seg = raw[i0:i1]
    trim_s = len(seg) / sr
    return seg, trim_s


def make_card_png():
    cap = cv2.VideoCapture(CLEAN)
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(289.5 * 30))
    ok, fr = cap.read(); cap.release()
    bg = Image.fromarray(cv2.cvtColor(fr, cv2.COLOR_BGR2RGB)).filter(ImageFilter.GaussianBlur(22))
    bg = Image.blend(bg, Image.new("RGB", (W, H), (12, 12, 16)), 0.45)
    alias, line1, line3 = "老头挽歌", "红果短剧搜", "观看完整版"
    target = W * 0.50
    lo, hi = 10, 700
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if ImageFont.truetype(FONT, mid).getlength(alias) <= target:
            lo = mid
        else:
            hi = mid - 1
    fa_size = lo
    fa = ImageFont.truetype(FONT, fa_size)
    f1 = ImageFont.truetype(FONT, int(round(fa_size * 0.40)))
    f3 = ImageFont.truetype(FONT, int(round(fa_size * 0.39)))
    im = bg.copy(); d = ImageDraw.Draw(im)
    sw_a = max(8, int(round(fa_size * 0.055))); sw_s = max(4, int(round(fa_size * 0.022)))
    cy_alias = 540
    cy1 = cy_alias - int(fa_size * 1.12)
    cy3 = cy_alias + int(fa_size * 1.12)
    for txt, font, cy, fill, sw in [(line1, f1, cy1, (255, 255, 255), sw_s), (alias, fa, cy_alias, (255, 224, 130), sw_a), (line3, f3, cy3, (255, 255, 255), sw_s)]:
        d.text((W / 2, cy), txt, font=font, fill=fill, stroke_width=sw, stroke_fill=(0, 0, 0), anchor="mm")
    im.save(CARD_PNG)
    return fa_size, float(fa.getlength(alias) / W)


def main():
    seg, voice_s = trim_voice()
    lead = int(round(LEAD_S * SR))
    card_s = LEAD_S + voice_s + TAIL_HOLD_S
    card_frames = int(math.ceil(card_s * FPS))
    card_samples = card_frames * (SR // FPS)
    fa_size, ratio = make_card_png()
    # card audio wav
    card_wav = os.path.join(TMP, "CTA卡段音频.wav")
    track = np.zeros((card_samples, 2), dtype=np.int16)
    track[lead:lead + len(seg)] = seg
    w = wave.open(card_wav, "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(track.tobytes()); w.close()
    # full audio = film mix + card audio
    fw = wave.open(FILM_MIX_WAV, "rb")
    fraw = np.frombuffer(fw.readframes(fw.getnframes()), dtype=np.int16).reshape(-1, 2)
    fsr = fw.getframerate(); fw.close()
    full_wav = os.path.join(TMP, "发布版_V5_最终版音轨.wav")
    full = np.concatenate([fraw, track], axis=0)
    ww = wave.open(full_wav, "wb"); ww.setnchannels(2); ww.setsampwidth(2); ww.setframerate(SR); ww.writeframes(full.tobytes()); ww.close()
    film_frames = sum(1 for _ in open(os.path.join(TMP, "EDL_决策.json"), encoding="utf-8")) and json.load(open(os.path.join(TMP, "EDL_决策.json"), encoding="utf-8"))["total_frames"]
    total_frames = film_frames + card_frames
    dur = total_frames / FPS
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", FILM, "-loop", "1", "-framerate", str(FPS), "-i", CARD_PNG, "-i", full_wav,
           "-filter_complex", "[0:v]trim=end_frame=%d,setpts=PTS-STARTPTS[f];[1:v]scale=%d:%d,format=yuv420p,trim=end_frame=%d,setpts=PTS-STARTPTS[c];[f][c]concat=n=2:v=1:a=0[v]" % (film_frames, W, H, card_frames),
           "-map", "[v]", "-map", "2:a", "-c:v", "libx264", "-crf", "17", "-preset", "fast", "-pix_fmt", "yuv420p", "-r", "30",
           "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", "-t", "%.4f" % dur, OUT]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise SystemExit("mux fail: " + r.stderr[:800])
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", OUT], capture_output=True, text=True, encoding="utf-8", errors="ignore").stdout)
    v = next(x for x in info["streams"] if x["codec_type"] == "video")
    nb = int(v.get("nb_frames", 0))
    rep = {"out": OUT, "alias": "老头挽歌", "voice": "zh-CN-XiaoxiaoNeural", "alias_width_ratio": round(ratio, 3),
           "alias_font_size": fa_size, "voice_trim_s": round(voice_s, 3), "lead_s": LEAD_S, "tail_hold_s": TAIL_HOLD_S,
           "card_duration_s": round(card_frames / FPS, 3), "card_frames": card_frames, "film_frames": film_frames,
           "total_frames": total_frames, "out_nb_frames": nb, "frames_match": nb == total_frames,
           "duration_s": round(dur, 3), "card_png": CARD_PNG, "card_audio_wav": card_wav,
           "voice_end_s_in_card": round(LEAD_S + voice_s, 3)}
    with open(os.path.join(TMP, "发布版_V5_最终版_自检.json"), "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=2)
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
