# -*- coding: utf-8 -*-
# 片尾 CTA 字卡（去女声版）：与 发布版_V5_最终版.mp4 做单变量对照
# 改动只有一处：片尾字卡段（196 帧 / 6.533s，50% 大字字卡画面不变）的音频由女声朗读改为数字静音
# 其余不变：正片（发布版_V5_水印.mp4，8722 帧）、字卡 PNG、卡段帧数/时长、编码参数（libx264 crf17 fast / AAC 192k 48k）
# 输入: 成片\发布版_V5_水印.mp4 + 审核\片尾字卡_50_女声版.png + 中间产物\发布版_混音音轨.wav
# 输出: 成片\发布版_V5_无女声版.mp4（新文件，不覆盖 最终版）
import json
import os
import subprocess
import wave

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = os.path.join(ROOT, "中间产物")
FPS = 30
SR = 48000
W, H = 1920, 1080
FILM = os.path.join(ROOT, "成片", "发布版_V5_水印.mp4")
FILM_MIX_WAV = os.path.join(TMP, "发布版_混音音轨.wav")
EDL_JSON = os.path.join(TMP, "EDL_决策.json")
CARD_PNG = os.path.join(ROOT, "审核", "片尾字卡_50_女声版.png")
OUT = os.path.join(ROOT, "成片", "发布版_V5_无女声版.mp4")
FULL_WAV = os.path.join(TMP, "发布版_V5_无女声版音轨.wav")
REPORT = os.path.join(TMP, "发布版_V5_无女声版_自检.json")
CARD_FRAMES = 196  # 与女声版一致（0.15 前导 + 3.38 朗读 + 3.0 停留 = 6.533s），只把音频换成静音


def probe(path):
    info = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
        capture_output=True, text=True, encoding="utf-8", errors="ignore").stdout)
    v = next(x for x in info["streams"] if x["codec_type"] == "video")
    a = next(x for x in info["streams"] if x["codec_type"] == "audio")
    return {
        "width": int(v["width"]), "height": int(v["height"]), "fps": v["r_frame_rate"],
        "nb_frames": int(v.get("nb_frames", 0)), "duration_s": float(v.get("duration", 0)),
        "has_audio": True, "audio_codec": a["codec_name"], "audio_sample_rate": a["sample_rate"],
        "audio_channels": a["channels"], "audio_duration_s": a.get("duration"),
    }


def pcm_rms_db(path, t0, t1):
    w = wave.open(path, "rb")
    sr = w.getframerate()
    ch = w.getnchannels()
    n0 = int(round(t0 * sr))
    n1 = int(round(t1 * sr))
    w.readframes(n0)
    raw = np.frombuffer(w.readframes(n1 - n0), dtype=np.int16).reshape(-1, ch)
    w.close()
    f = raw.astype(np.float64) / 32768.0
    rms = float(np.sqrt(np.mean(f ** 2)))
    peak = float(np.max(np.abs(f)))
    return round(20 * np.log10(rms + 1e-12), 2), round(peak, 6)


def main():
    if os.path.exists(OUT):
        raise SystemExit("refuse overwrite: " + OUT)
    film_frames = int(json.load(open(EDL_JSON, encoding="utf-8"))["total_frames"])
    if film_frames != 8722:
        raise SystemExit("unexpected film_frames: %d" % film_frames)
    total_frames = film_frames + CARD_FRAMES
    dur = total_frames / FPS

    # 1) 全片音轨 = 正片混音 wav（8722 帧）+ 卡段数字静音（196 帧）
    fw = wave.open(FILM_MIX_WAV, "rb")
    if fw.getframerate() != SR or fw.getnchannels() != 2 or fw.getsampwidth() != 2:
        raise SystemExit("unexpected mix wav format")
    fraw = np.frombuffer(fw.readframes(fw.getnframes()), dtype=np.int16).reshape(-1, 2)
    fw.close()
    if len(fraw) != film_frames * (SR // FPS):
        raise SystemExit("mix wav length mismatch: %d" % len(fraw))
    card_samples = CARD_FRAMES * (SR // FPS)
    silence = np.zeros((card_samples, 2), dtype=np.int16)
    full = np.concatenate([fraw, silence], axis=0)
    ww = wave.open(FULL_WAV, "wb")
    ww.setnchannels(2); ww.setsampwidth(2); ww.setframerate(SR)
    ww.writeframes(full.tobytes()); ww.close()

    # 2) 视频 = 正片 8722 帧 + 字卡 PNG 196 帧；音频 = 上面的合成音轨
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", FILM,
           "-loop", "1", "-framerate", str(FPS), "-i", CARD_PNG, "-i", FULL_WAV,
           "-filter_complex",
           "[0:v]trim=end_frame=%d,setpts=PTS-STARTPTS[f];[1:v]scale=%d:%d,format=yuv420p,trim=end_frame=%d,setpts=PTS-STARTPTS[c];[f][c]concat=n=2:v=1:a=0[v]" % (film_frames, W, H, CARD_FRAMES),
           "-map", "[v]", "-map", "2:a", "-c:v", "libx264", "-crf", "17", "-preset", "fast",
           "-pix_fmt", "yuv420p", "-r", "30", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
           "-movflags", "+faststart", "-t", "%.4f" % dur, OUT]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise SystemExit("mux fail: " + r.stderr[:800])

    # 3) 自检：帧数/时长 + 成片解码音频（卡段静音、正片尾段有声）
    out_info = probe(OUT)
    check_wav = os.path.join(TMP, "_无女声版_成片解码音轨.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", OUT, "-vn", "-ac", "2", "-ar", str(SR), "-c:a", "pcm_s16le", check_wav], check=True)
    film_tail_db, film_tail_pk = pcm_rms_db(check_wav, 280.0, 290.5)
    card_db, card_pk = pcm_rms_db(check_wav, 290.9, dur - 0.05)
    os.remove(check_wav)
    rep = {
        "out": OUT,
        "variant": "no_voice_card",
        "changed": "片尾字卡段（196 帧 / 6.533s）音频：女声朗读 → 数字静音；字卡画面/正片/帧数不变",
        "card_png": CARD_PNG,
        "card_frames": CARD_FRAMES,
        "card_duration_s": round(CARD_FRAMES / FPS, 3),
        "film_frames": film_frames,
        "total_frames": total_frames,
        "out_nb_frames": out_info["nb_frames"],
        "frames_match": out_info["nb_frames"] == total_frames,
        "duration_s": round(dur, 3),
        "out": OUT,
        "out_video": out_info,
        "card_audio_rms_db": card_db,
        "card_audio_peak": card_pk,
        "film_tail_280_290s_rms_db": film_tail_db,
        "film_tail_peak": film_tail_pk,
        "size": os.path.getsize(OUT),
    }
    rep["status"] = "OK" if (rep["frames_match"] and card_pk == 0.0 and film_tail_db > -45.0) else "FAIL"
    with open(REPORT, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=2)
    print(json.dumps(rep, ensure_ascii=True, indent=2))
    return 0 if rep["status"] == "OK" else 1


if __name__ == "__main__":
    raise SystemExit(main())
