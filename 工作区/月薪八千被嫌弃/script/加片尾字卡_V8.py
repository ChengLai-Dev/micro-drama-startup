# -*- coding: utf-8 -*-
# 发布版 V8：在 V7 成片最后一句原声悬念之后，追加 5.0s 独立片尾字卡（2026-12-16 用户定版：起码5秒方便观众记住）：
# 红果短剧搜 / 晚晚的咖啡 / 观看完整版。前 6887 帧/275.48s 原片内容与音频不变，尾帧后补 5.0s 静音。
import json, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H, FPS = 1080, 1920, 25
CARD_FRAMES = 125  # 5.0s（2026-12-16 用户定版：片尾 CTA 起码 5 秒，方便观众记住搜索词）
SRC = os.path.join(ROOT, "成片", "发布版_V7_TimeBack.mp4")
CLEAN = os.path.join(ROOT, "中间产物", "发布版_去字幕_视频_V7.mp4")
OUT = os.path.join(ROOT, "成片", "发布版_V8_TimeBack_CTA.mp4")
BG_T = 274.6  # 从去字幕母带取末段无字幕画面做虚化暗底
FONT_BD = os.path.join(ROOT, "字体", "msyhbd.ttc")

def make_card():
    tmp_bg = os.path.join(ROOT, "中间产物", "_cta_bg_raw.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.3f" % BG_T, "-i", CLEAN, "-frames:v", "1", tmp_bg], check=True)
    bg = Image.open(tmp_bg).convert("RGB").resize((W, H), Image.LANCZOS).filter(ImageFilter.GaussianBlur(18))
    arr = np.asarray(bg).astype(np.float32) * 0.20 + np.array([12, 12, 16], dtype=np.float32) * 0.80
    bg = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(bg)
    f1 = ImageFont.truetype(FONT_BD, 66)
    f2 = ImageFont.truetype(FONT_BD, 118)
    f3 = ImageFont.truetype(FONT_BD, 64)
    lines = [("红果短剧搜", f1, 790, (255, 255, 255)), ("晚晚的咖啡", f2, 940, (255, 224, 130)), ("观看完整版", f3, 1100, (255, 255, 255))]
    for text, font, cy, color in lines:
        bb = d.textbbox((0, 0), text, font=font, stroke_width=5)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        x = (W - tw) // 2 - bb[0]
        y = cy - th // 2 - bb[1]
        d.text((x, y), text, font=font, fill=color, stroke_width=5, stroke_fill=(0, 0, 0))
    out_png = os.path.join(ROOT, "中间产物", "片尾字卡_V8.png")
    bg.save(out_png)
    return out_png

def main():
    if not os.path.exists(SRC) or not os.path.exists(CLEAN):
        raise SystemExit("source missing")
    card = make_card()
    dur_src = 275.48
    card_dur = CARD_FRAMES / FPS
    total_dur = round(dur_src + card_dur, 2)
    cmd = [
        "ffmpeg", "-v", "error", "-y",
        "-i", SRC,
        "-loop", "1", "-framerate", "25", "-t", "%.2f" % (card_dur + 0.2), "-i", card,
        "-f", "lavfi", "-t", "%.2f" % (card_dur + 0.2), "-i", "anullsrc=r=48000:cl=stereo",
        "-filter_complex",
        "[0:v]fps=25,format=yuv420p[v0];[1:v]fps=25,format=yuv420p,trim=end_frame=%d,setpts=PTS-STARTPTS[v1];"
        "[v0][v1]concat=n=2:v=1:a=0[v];"
        "[0:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[a0];"
        "[2:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,atrim=duration=%.2f[a1];"
        "[a0][a1]concat=n=2:v=0:a=1[a]" % (CARD_FRAMES, card_dur),
        "-map", "[v]", "-map", "[a]",
        "-c:v", "libx264", "-crf", "17", "-preset", "fast", "-pix_fmt", "yuv420p", "-r", "25",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
        "-movflags", "+faststart", "-t", "%.2f" % total_dur, OUT,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise SystemExit("ffmpeg fail: " + r.stderr[:1000])
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", OUT],
                                      capture_output=True, text=True, encoding="utf-8", errors="ignore").stdout)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = next(s for s in info["streams"] if s["codec_type"] == "audio")
    check = {"output": OUT, "source": SRC, "card_png": card, "card_frames": CARD_FRAMES, "card_duration_s": card_dur,
             "source_duration_s": dur_src, "total_frames_expected": 6887 + CARD_FRAMES,
             "video": {"codec": v["codec_name"], "w": v["width"], "h": v["height"], "fps": v["r_frame_rate"],
                       "nb_frames": int(v.get("nb_frames", 0)), "duration": v.get("duration")},
             "audio": {"codec": a["codec_name"], "sr": a["sample_rate"], "ch": a["channels"], "duration": a.get("duration")},
             "container_duration": info["format"]["duration"],
             "frames_match": int(v.get("nb_frames", 0)) == 6887 + CARD_FRAMES,
             "text": ["红果短剧搜", "晚晚的咖啡", "观看完整版"], "size": os.path.getsize(OUT)}
    with open(os.path.join(ROOT, "审核", "发布版V8_CTA自检.json"), "w", encoding="utf-8") as f:
        json.dump(check, f, ensure_ascii=False, indent=2)
    print(json.dumps(check, ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
