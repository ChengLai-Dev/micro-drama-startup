# -*- coding: utf-8 -*-
"""
通用工具：片尾 CTA 字卡模板（默认“红果短剧搜 / <别名> / 观看完整版”，停留 5 秒）
====================================================================
规则依据（AGENTS.md 硬规则 21 / 阶段 8、references/06 第 2 节）：
  - CTA 字卡只能放在正片最后一句悬念句之后，独立字卡、不解释剧情、不替代悬念句、不盖最后原声；
  - 默认停留 5 秒（2026-12-16 用户定版：起码 5 秒方便观众记住搜索词；任务页另有规定从其规定）；
  - 三行统一版式：第一行“<App>搜”，第二行别名（金黄色放大），第三行动作（默认“观看完整版”）；
    无顶部装饰线；背景用去字幕母带末段画面虚化压暗（或纯色深底），字白/金黄 + 黑描边粗体；
    卡段音频为数字静音，正片音画不重改（只追加卡段）。

用法：
  python tools\\工具_片尾CTA字卡.py --input 成片\\发布版_V7_TimeBack.mp4 --alias 晚晚的咖啡 ^
    --output 成片\\发布版_V8_TimeBack_CTA.mp4
  # 指定背景取帧（推荐给去字幕后的干净母带 + 末段时间；不给则取 input 末帧）
  python tools\\工具_片尾CTA字卡.py --input ... --alias 晚晚的咖啡 ^
    --bg-source 中间产物\\发布版_去字幕_视频_V7.mp4 --bg-time 274.6 ^
    --output 成片\\发布版_V8_TimeBack_CTA.mp4
  # 可选参数: --app 红果短剧  --action 观看完整版  --duration 5.0  --encoder x264|nvenc
  #           --font <粗体ttc>  --bg-image <直接给背景图>  --force（允许覆盖已存在的输出）
  #           --report <自检JSON>  --card-out <字卡PNG>

设计：
  - 自适应任意分辨率/横竖屏/帧率（按 1080x1920 设计稿等比缩放居中）；
  - 输出默认拒绝覆盖已存在文件（母带版本化），确需覆盖加 --force；
  - 视频默认 x264 crf17 高质量编码（--encoder nvenc 可切硬件编码，失败非零退出不回退）；
  - 生成后自检帧账：期望帧数 = 源帧数 + 卡段帧数，并核对音视频时长/编码/落盘自检 JSON。
"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_CANDIDATES = [
    os.path.join(ROOT, "字体", "msyhbd.ttc"),
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\msyh.ttc",
]
DEFAULT_DURATION = 5.0
# 设计稿（1080x1920）的三行版式：字号 / 中心 y / 颜色
LAYOUT_1080x1920 = {
    "line1": {"size": 66, "cy": 790, "color": (255, 255, 255)},
    "alias": {"size": 118, "cy": 940, "color": (255, 224, 130)},
    "action": {"size": 64, "cy": 1100, "color": (255, 255, 255)},
}
# 描边宽度（1080x1920 设计稿：5px，与已定版 V8 字卡一致；按分辨率等比缩放）
STROKE_1080 = 5
BG_BLUR_1080 = 18.0
BG_DARK = (12, 12, 16)


def probe_video(path):
    cmd = ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-print_format", "json", path]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise SystemExit("ffprobe 失败: " + path)
    info = json.loads(r.stdout)
    streams = info.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if v is None:
        raise SystemExit("输入没有视频流: " + path)
    num, den = str(v.get("r_frame_rate", "25/1")).split("/")
    fps = float(num) / float(den) if float(den) else 25.0
    nb = v.get("nb_frames")
    nb = int(nb) if nb and str(nb).isdigit() else None
    dur = float(info.get("format", {}).get("duration") or v.get("duration") or 0.0)
    return {"width": int(v["width"]), "height": int(v["height"]), "fps": fps,
            "fps_str": v.get("r_frame_rate", "25/1"), "nb_frames": nb, "duration": dur,
            "has_audio": a is not None, "audio": a or {}, "format": info.get("format", {})}


def resolve_font(font_arg):
    if font_arg:
        if not os.path.isfile(font_arg):
            raise SystemExit("字体不存在: " + font_arg)
        return font_arg
    for p in FONT_CANDIDATES:
        if os.path.isfile(p):
            return p
    raise SystemExit("找不到粗体字体（msyhbd.ttc），请用 --font 指定")


def ensure_parent(path):
    d = os.path.dirname(os.path.abspath(path))
    if d:
        os.makedirs(d, exist_ok=True)


def build_card(width, height, alias, app, action, font_path, bg_image=None, bg_source=None,
               bg_time=None, src_duration=None, bg_out=None, report=None):
    if bg_image:
        if not os.path.isfile(bg_image):
            raise SystemExit("背景图不存在: " + bg_image)
        tmp_bg = bg_image
    else:
        tmp_bg = bg_out
        if not bg_source or not tmp_bg:
            raise SystemExit("需要 --bg-image 或 --bg-source/--bg-out")
        # 背景取帧：bg_source（默认 input）在 bg_time（默认 源时长-0.6s）
        t = bg_time
        if t is None:
            dur = src_duration or 0.0
            t = max(0.0, dur - 0.6)
        ensure_parent(tmp_bg)
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "%.3f" % float(t), "-i", bg_source,
                            "-frames:v", "1", tmp_bg], capture_output=True, text=True, encoding="utf-8", errors="ignore")
        if r.returncode != 0 or not os.path.exists(tmp_bg):
            raise SystemExit("背景取帧失败: %s t=%.3f %s" % (bg_source, float(t), r.stderr[:300]))
    bg = Image.open(tmp_bg).convert("RGB").resize((width, height), Image.LANCZOS)
    s = min(width / 1080.0, height / 1920.0)
    blur = max(0.1, BG_BLUR_1080 * s)
    bg = bg.filter(ImageFilter.GaussianBlur(blur))
    arr = np.asarray(bg).astype(np.float32) * 0.20 + np.array(BG_DARK, dtype=np.float32) * 0.80
    bg = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(bg)
    texts = [
        (report["lines"]["line1"], LAYOUT_1080x1920["line1"]),
        (report["lines"]["alias"], LAYOUT_1080x1920["alias"]),
        (report["lines"]["action"], LAYOUT_1080x1920["action"]),
    ]
    overflow = False
    for text, spec in texts:
        size = max(12, int(round(spec["size"] * s)))
        stroke = max(2, int(round(STROKE_1080 * s)))
        font = ImageFont.truetype(font_path, size)
        bb = d.textbbox((0, 0), text, font=font, stroke_width=stroke)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        cy = int(round(spec["cy"] * (height / 1920.0)))
        x = (width - tw) // 2 - bb[0]
        y = cy - th // 2 - bb[1]
        if x < 0 or x + tw > width:
            overflow = True
        d.text((x, y), text, font=font, fill=spec["color"], stroke_width=stroke, stroke_fill=(0, 0, 0))
    return bg, {"scale": round(s, 4), "font": font_path, "width": width, "height": height,
                "text_overflow": overflow, "texts": [t[0] for t in texts]}


def main():
    ap = argparse.ArgumentParser(description="片尾 CTA 字卡模板（默认“红果短剧搜 / 别名 / 观看完整版”，停留5秒）")
    ap.add_argument("--input", required=True, help="正片视频（CTA 追加在其最后一句悬念之后）")
    ap.add_argument("--output", required=True, help="输出成片路径")
    ap.add_argument("--app", default="红果短剧", help="第一行 = '<app>搜'，默认 红果短剧")
    ap.add_argument("--alias", default="晚晚的咖啡", help="第二行别名/搜索词，默认 晚晚的咖啡")
    ap.add_argument("--action", default="观看完整版", help="第三行动作，默认 观看完整版")
    ap.add_argument("--duration", type=float, default=DEFAULT_DURATION,
                    help="字卡停留秒数，默认 5.0（规则21：起码5秒；任务页另有规定从其规定）")
    ap.add_argument("--font", default=None, help="粗体字体 ttc/ttf，默认自动找 msyhbd.ttc")
    ap.add_argument("--bg-source", default=None, help="背景取帧的视频（推荐去字幕后的干净母带；默认用 input）")
    ap.add_argument("--bg-time", type=float, default=None, help="背景取帧时间秒（默认 源时长-0.6s）")
    ap.add_argument("--bg-image", default=None, help="直接给背景图（优先于 --bg-source）")
    ap.add_argument("--bg-out", default=None, help="背景取帧原始 jpg 输出路径（默认临时文件，自动清理）")
    ap.add_argument("--card-out", default=None, help="字卡 PNG 输出路径（默认 <output同目录>/<输出名>_片尾字卡.png）")
    ap.add_argument("--encoder", choices=["x264", "nvenc"], default="x264")
    ap.add_argument("--report", default=None, help="自检 JSON 输出路径（默认 <output去扩展名>_自检.json）")
    ap.add_argument("--force", action="store_true", help="允许覆盖已存在的输出（默认拒绝，母版版本化）")
    args = ap.parse_args()

    if not os.path.isfile(args.input):
        raise SystemExit("输入不存在: " + args.input)
    if os.path.exists(args.output) and not args.force:
        raise SystemExit("输出已存在，拒绝覆盖（母版版本化；确需覆盖加 --force）: " + args.output)
    if args.duration <= 0:
        raise SystemExit("--duration 必须 > 0")
    if args.duration < 5.0 - 1e-6:
        print("WARN: CTA 时长 %.2fs < 5s（规则21默认起码5秒；任务页另有规定从其规定）" % args.duration, flush=True)

    src = probe_video(args.input)
    W, H, fps = src["width"], src["height"], src["fps"]
    fps_str = src["fps_str"]
    src_frames = src["nb_frames"] if src["nb_frames"] else int(round(src["duration"] * fps))
    card_frames = int(round(args.duration * fps))
    card_dur = card_frames / fps
    total_frames = src_frames + card_frames
    total_dur = total_frames / fps
    font_path = resolve_font(args.font)
    ensure_parent(args.output)
    card_png = args.card_out or os.path.splitext(args.output)[0] + "_片尾字卡.png"
    ensure_parent(card_png)
    report_path = args.report or os.path.splitext(args.output)[0] + "_自检.json"
    ensure_parent(report_path)

    tmp_bg = args.bg_out
    cleanup_bg = False
    if not args.bg_image and not tmp_bg:
        tmp_bg = os.path.join(os.path.dirname(os.path.abspath(args.output)), "_cta_bg_raw_tmp.png")
        cleanup_bg = True
    lines = {"line1": "%s搜" % args.app, "alias": args.alias, "action": args.action}
    report = {
        "input": os.path.abspath(args.input), "output": os.path.abspath(args.output),
        "source_video": {"width": W, "height": H, "fps": fps_str, "nb_frames": src_frames,
                         "duration_s": round(src["duration"], 3), "has_audio": src["has_audio"]},
        "card": {"frames": card_frames, "duration_s": round(card_dur, 3), "png": os.path.abspath(card_png),
                 "duration_requested_s": args.duration, "rule21_default_5s": True},
        "lines": lines, "bg_source": args.bg_source or args.input,
        "bg_time": args.bg_time if args.bg_time is not None else round(max(0.0, src["duration"] - 0.6), 3),
        "encoder": args.encoder,
    }
    bg, layout_info = build_card(W, H, args.alias, args.app, args.action, font_path, bg_image=args.bg_image,
                                 bg_source=args.bg_source or args.input, bg_time=args.bg_time,
                                 src_duration=src["duration"], bg_out=tmp_bg, report=report)
    report["layout"] = layout_info
    bg.save(card_png)
    if cleanup_bg and tmp_bg and os.path.exists(tmp_bg):
        try:
            os.remove(tmp_bg)
        except OSError:
            pass

    cmd = ["ffmpeg", "-v", "error", "-y"]
    if not src["has_audio"]:
        cmd += ["-i", args.input, "-loop", "1", "-framerate", fps_str, "-t", "%.3f" % (card_dur + 0.2),
                "-i", card_png, "-f", "lavfi", "-t", "%.3f" % (total_dur + 0.2),
                "-i", "anullsrc=r=48000:cl=stereo"]
        fc = ("[0:v]fps=%s,format=yuv420p[v0];[1:v]fps=%s,format=yuv420p,trim=end_frame=%d,setpts=PTS-STARTPTS[v1];"
              "[v0][v1]concat=n=2:v=1:a=0[v];"
              "[2:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,atrim=duration=%.6f[a]"
              % (fps_str, fps_str, card_frames, total_dur))
    else:
        cmd += ["-i", args.input, "-loop", "1", "-framerate", fps_str, "-t", "%.3f" % (card_dur + 0.2),
                "-i", card_png, "-f", "lavfi", "-t", "%.3f" % (card_dur + 0.2),
                "-i", "anullsrc=r=48000:cl=stereo"]
        fc = ("[0:v]fps=%s,format=yuv420p[v0];[1:v]fps=%s,format=yuv420p,trim=end_frame=%d,setpts=PTS-STARTPTS[v1];"
              "[v0][v1]concat=n=2:v=1:a=0[v];"
              "[0:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[a0];"
              "[2:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,atrim=duration=%.6f[a1];"
              "[a0][a1]concat=n=2:v=0:a=1[a]"
              % (fps_str, fps_str, card_frames, card_dur))
    cmd += ["-filter_complex", fc, "-map", "[v]", "-map", "[a]"]
    if args.encoder == "nvenc":
        cmd += ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "19", "-rc", "vbr", "-b:v", "0"]
    else:
        cmd += ["-c:v", "libx264", "-crf", "17", "-preset", "fast"]
    cmd += ["-pix_fmt", "yuv420p", "-r", fps_str,
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-movflags", "+faststart", "-t", "%.6f" % total_dur, args.output]
    report["ffmpeg_cmd"] = cmd
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        report["status"] = "FAIL"
        report["returncode"] = r.returncode
        report["error"] = r.stderr[:1200]
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print("FAIL ffmpeg rc=%d: %s" % (r.returncode, r.stderr[:500]))
        sys.exit(r.returncode if r.returncode else 3)

    out = probe_video(args.output)
    out_nb = out["nb_frames"] if out["nb_frames"] else int(round(out["duration"] * out["fps"]))
    report["out_video"] = {"width": out["width"], "height": out["height"], "fps": out["fps_str"],
                           "nb_frames": out_nb, "duration_s": round(out["duration"], 3),
                           "has_audio": out["has_audio"]}
    report["out_audio"] = {"codec": out["audio"].get("codec_name"), "sample_rate": out["audio"].get("sample_rate"),
                           "channels": out["audio"].get("channels"),
                           "duration_s": out["audio"].get("duration")}
    report["expected_total_frames"] = total_frames
    report["expected_total_duration_s"] = round(total_dur, 3)
    report["frames_match"] = (out_nb == total_frames)
    report["duration_match"] = abs(out["duration"] - total_dur) <= 0.08
    report["size"] = os.path.getsize(args.output)
    report["status"] = "OK"
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({k: report[k] for k in ["output", "lines", "card", "out_video", "frames_match",
                                             "duration_match", "status"]}, ensure_ascii=False, indent=2))
    print("报告: " + report_path + " ; 字卡: " + card_png)
    return 0


if __name__ == "__main__":
    sys.exit(main())
