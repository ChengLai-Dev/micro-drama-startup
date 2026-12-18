# -*- coding: utf-8 -*-
# -*- coding: utf-8 -*-
# 通用工具：给成片叠加半透明移动水印（文字 + 圆形头像，全程缓慢漂移，避让底部字幕带）
# 用法:
#   python tools\工具_水印叠加.py --input 成片.mp4 --output 成片_水印.mp4
#   python tools\工具_水印叠加.py --input in.mp4 --output out.mp4 --ss 0 --duration 15 --encoder x264
# 设计:
#   - 自适应任意分辨率/帧率/横竖屏；水印尺寸按画面短边缩放
#   - 轨迹：默认 --path edge 沿画面四边绕圈（上→右→下→左，不飘到画面中间），每帧恒定整数像素；
#           --path bounce 为安全区内斜向弹跳（可选）
#   - 抗抖：overlay 走 yuv444（4:4:4）合成再回 yuv420p，避免 4:2:0 色度采样把坐标量化到偶数像素产生抖动
#   - 安全区：左右各留 margin_frac，纵向从 top_frac 到 safe_bottom（默认 0.58H，避开底部字幕带）
#   - 透明度烘焙进 PNG alpha；文字白字黑描边 + 圆形头像（默认左文/头像居中/右文，--layout right 可改右置），整体统一透明
#   - 视频默认 NVENC 编码（--encoder nvenc|x264 可切），音频直接 copy 不重编
import argparse
import json
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if os.path.join(ROOT, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "tools"))
from 剧配置 import load_account_config, account_path  # noqa: E402

FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/System/Library/Fonts/PingFang.ttc",
]


def resolve_font(arg=None, account=None):
    cands = [arg] if arg else []
    if (account or {}).get("watermark_font"):
        cands.append(account_path(account, "watermark_font", ROOT))
    cands += FONT_CANDIDATES
    for p in cands:
        if p and os.path.isfile(p):
            return p
    raise SystemExit("找不到可用字体（--font 或 账号配置.json watermark_font 或系统字体候选均缺失）")


def probe_video(path):
    cmd = [
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate,nb_frames,duration",
        "-of", "json", path,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    info = json.loads(res.stdout)["streams"][0]
    w = int(info["width"])
    h = int(info["height"])
    fps_str = info["r_frame_rate"]
    num, den = fps_str.split("/")
    fps = float(num) / float(den)
    return w, h, fps, fps_str


def make_circle_avatar(path, diameter):
    """中心裁正方形 + 圆形蒙版（4x 超采样抗锯齿）+ 细白环。返回 RGBA。"""
    im = Image.open(path).convert("RGB")
    s = min(im.width, im.height)
    left = (im.width - s) // 2
    top = (im.height - s) // 2
    im = im.crop((left, top, left + s, top + s)).resize((diameter, diameter), Image.LANCZOS)
    # 圆形蒙版（超采样）
    ss = 4
    mask_big = Image.new("L", (diameter * ss, diameter * ss), 0)
    md = ImageDraw.Draw(mask_big)
    md.ellipse((0, 0, diameter * ss - 1, diameter * ss - 1), fill=255)
    mask = mask_big.resize((diameter, diameter), Image.LANCZOS)
    out = Image.new("RGBA", (diameter, diameter), (0, 0, 0, 0))
    out.paste(im, (0, 0), mask)
    # 细白环
    ring = Image.new("RGBA", (diameter, diameter), (0, 0, 0, 0))
    rd = ImageDraw.Draw(ring)
    ring_w = max(1, int(round(diameter * 0.028)))
    rd.ellipse((0, 0, diameter - 1, diameter - 1), outline=(255, 255, 255, 255), width=ring_w)
    out = Image.alpha_composite(out, ring)
    return out


def text_layer(s, font, stroke):
    """把一段文字画成紧贴内容边的 RGBA 图层（含描边）。"""
    tmp = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    td = ImageDraw.Draw(tmp)
    bbox = td.textbbox((0, 0), s, font=font, stroke_width=stroke)
    w = bbox[2] - bbox[0]
    h = bbox[3] - bbox[1]
    layer = Image.new("RGBA", (max(1, w), max(1, h)), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.text((-bbox[0], -bbox[1]), s, font=font, fill=(255, 255, 255, 255),
            stroke_width=stroke, stroke_fill=(0, 0, 0, 235))
    return layer


def build_watermark_png(text, avatar_path, font_path, out_png, base_short, scale, opacity,
                        layout, report):
    font_size = int(round(base_short * 0.061 * scale))
    avatar_d = int(round(base_short * 0.088 * scale))
    gap = int(round(base_short * 0.013 * scale))
    stroke = max(2, int(round(font_size * 0.068)))
    font = ImageFont.truetype(font_path, font_size)
    avatar = make_circle_avatar(avatar_path, avatar_d)

    if layout == "middle":
        # 左半文字 + 头像居中 + 右半文字
        half = len(text) // 2
        left_s = text[:half]
        right_s = text[half:]
        left_img = text_layer(left_s, font, stroke)
        right_img = text_layer(right_s, font, stroke)
        wm_w = left_img.width + gap + avatar_d + gap + right_img.width
        wm_h = max(left_img.height, right_img.height, avatar_d)
        wm_w += wm_w % 2
        wm_h += wm_h % 2
        canvas = Image.new("RGBA", (wm_w, wm_h), (0, 0, 0, 0))
        canvas.alpha_composite(left_img, (0, (wm_h - left_img.height) // 2))
        canvas.alpha_composite(avatar, (left_img.width + gap, (wm_h - avatar_d) // 2))
        canvas.alpha_composite(right_img, (left_img.width + gap + avatar_d + gap,
                                           (wm_h - right_img.height) // 2))
    else:
        # 文字在左 + 头像右置
        txt_img = text_layer(text, font, stroke)
        wm_w = txt_img.width + gap + avatar_d
        wm_h = max(txt_img.height, avatar_d)
        wm_w += wm_w % 2
        wm_h += wm_h % 2
        canvas = Image.new("RGBA", (wm_w, wm_h), (0, 0, 0, 0))
        canvas.alpha_composite(txt_img, (0, (wm_h - txt_img.height) // 2))
        canvas.alpha_composite(avatar, (txt_img.width + gap, (wm_h - avatar_d) // 2))

    # 整体透明度烘焙进 alpha
    arr = np.array(canvas)
    arr[..., 3] = np.clip(arr[..., 3].astype(np.float32) * opacity, 0, 255).astype(np.uint8)
    canvas = Image.fromarray(arr, "RGBA")
    canvas.save(out_png)
    report["watermark_png"] = {"path": out_png, "w": wm_w, "h": wm_h, "layout": layout,
                               "font_size": font_size, "avatar_d": avatar_d, "stroke": stroke}


def main():
    account = load_account_config(ROOT)
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--text", default=None, help="水印文字（默认取 账号配置.json nickname）")
    ap.add_argument("--avatar", default=None, help="圆形头像图（默认取 账号配置.json avatar）")
    ap.add_argument("--font", default=None, help="字体文件（默认取 账号配置.json watermark_font 或系统候选）")
    ap.add_argument("--opacity", type=float, default=0.20)
    ap.add_argument("--scale", type=float, default=0.40)
    ap.add_argument("--layout", choices=["middle", "right"], default="middle",
                    help="middle=左文+头像居中+右文；right=文字+头像右置")
    ap.add_argument("--path", choices=["edge", "bounce"], default="edge",
                    help="edge=沿画面四边匀速绕圈漂（默认）；bounce=安全区内斜向弹跳")
    ap.add_argument("--step", type=int, default=1, help="沿轨迹每帧位移(整数像素)")
    ap.add_argument("--phase", type=int, default=0, help="轨迹起始相位(帧数，默认从左上角起步)")
    ap.add_argument("--step-x", type=int, default=1, help="bounce 模式横向每帧位移(整数像素)")
    ap.add_argument("--step-y", type=int, default=1, help="bounce 模式纵向每帧位移(整数像素)")
    ap.add_argument("--margin", type=float, default=0.025, help="edge 四边贴边边距(占对应边比例)")
    ap.add_argument("--top", type=float, default=0.05, help="bounce 顶部安全边距(占高比例)")
    ap.add_argument("--safe-bottom", type=float, default=0.58, help="bounce 水位底边不越过此高度比例（避让字幕带）")
    ap.add_argument("--asset-out", default=None, help="水印透明 PNG 输出（默认取 账号配置.json watermark_asset_out）")
    ap.add_argument("--report", default=None)
    ap.add_argument("--encoder", choices=["nvenc", "x264"], default="nvenc")
    ap.add_argument("--ss", type=float, default=None, help="仅截取片段起点(秒)")
    ap.add_argument("--duration", type=float, default=None, help="仅截取片段时长(秒)")
    args = ap.parse_args()
    if args.text is None:
        args.text = account.get("nickname")
        if not args.text:
            raise SystemExit("缺少水印文字：请传 --text 或在 账号配置.json 配置 nickname")
    if args.avatar is None:
        args.avatar = account_path(account, "avatar", ROOT) or account_path(account, "avatar_circle", ROOT)
        if not args.avatar:
            raise SystemExit("缺少头像：请传 --avatar 或在 账号配置.json 配置 avatar")
    if args.font is None:
        args.font = resolve_font(None, account)
    if args.asset_out is None:
        args.asset_out = account_path(account, "watermark_asset_out", ROOT) or \
            os.path.join(ROOT, "水印", "水印透明图.png")
    if not os.path.isfile(args.input):
        print("ERR: 输入不存在: " + args.input)
        sys.exit(2)
    if not os.path.isfile(args.avatar):
        print("ERR: 头像不存在: " + args.avatar)
        sys.exit(2)
    probed_w, probed_h, fps, fps_str = probe_video(args.input)
    # 片段裁剪时水印尺寸/安全区按整片分辨率算即可（由输入探测到）
    short = min(probed_w, probed_h)
    os.makedirs(os.path.dirname(os.path.abspath(args.asset_out)), exist_ok=True)

    report = {"input": os.path.abspath(args.input), "output": os.path.abspath(args.output),
              "width": probed_w, "height": probed_h, "fps": fps_str, "fps_value": fps,
              "text": args.text, "opacity": args.opacity, "scale": args.scale,
              "path_mode": args.path, "step_px_per_frame": args.step, "phase_frames": args.phase,
              "encoder": args.encoder}
    build_watermark_png(args.text, args.avatar, args.font, args.asset_out, short,
                        args.scale, args.opacity, args.layout, report)
    wm = report["watermark_png"]
    ww, wh = wm["w"], wm["h"]

    if args.path == "edge":
        # 贴边绕圈：上边→右边→下边→左边，全程远离画面中央；步长恒为整数像素/帧
        mx = int(round(probed_w * args.margin))
        my = int(round(probed_h * args.margin))
        xmin = mx
        xmax = max(xmin, probed_w - mx - ww)
        ymin = my
        ymax = max(ymin, probed_h - my - wh)
        l1 = max(1, xmax - xmin)   # 上/下边长
        l2 = max(1, ymax - ymin)   # 左/右边长
        per = 2 * (l1 + l2)
        step = max(1, args.step)
        S = "mod((n+%d)*%d,%d)" % (args.phase, step, per)
        x_expr = ("if(lt(%s,%d),%d+%s,"
                  "if(lt(%s,%d),%d,"
                  "if(lt(%s,%d),%d-(%s-%d),%d)))"
                  % (S, l1, xmin, S, S, l1 + l2, xmax,
                     S, 2 * l1 + l2, xmax, S, l1 + l2, xmin))
        y_expr = ("if(lt(%s,%d),%d,"
                  "if(lt(%s,%d),%d+(%s-%d),"
                  "if(lt(%s,%d),%d,%d-(%s-%d))))"
                  % (S, l1, ymin, S, l1 + l2, ymin, S, l1,
                     S, 2 * l1 + l2, ymax, ymax, S, 2 * l1 + l2))
        report["trajectory"] = {"mode": "edge", "xmin": xmin, "xmax": xmax, "ymin": ymin, "ymax": ymax,
                                "l1": l1, "l2": l2, "perimeter_frames": per,
                                "loop_s": round(per / step / fps, 2),
                                "x_expr": x_expr, "y_expr": y_expr}
    else:
        mx = int(round(probed_w * args.margin))
        xmin = mx
        xmax = max(xmin, probed_w - mx - ww)
        ymin = int(round(probed_h * args.top))
        ymax = max(ymin, int(round(probed_h * args.safe_bottom)) - wh)
        # 恒速斜向弹跳：三角波，每帧恒移 step 像素（整数），无速度渐变/取整突变
        rx = max(1, xmax - xmin)
        ry = max(1, ymax - ymin)
        sx = max(1, args.step_x)
        sy = max(1, args.step_y)
        x_expr = "%d+%d-abs(mod((n+%d)*%d,%d)-%d)" % (xmin, rx, args.phase, sx, 2 * rx, rx)
        y_expr = "%d+%d-abs(mod((n+%d)*%d+%d,%d)-%d)" % (ymin, ry, args.phase, sy, ry // 2, 2 * ry, ry)
        report["trajectory"] = {"mode": "bounce", "xmin": xmin, "xmax": xmax, "ymin": ymin, "ymax": ymax,
                                "x_expr": x_expr, "y_expr": y_expr}

    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    if args.encoder == "nvenc":
        cmd += ["-hwaccel", "cuda"]
    if args.ss is not None:
        cmd += ["-ss", "%.3f" % args.ss]
    cmd += ["-i", args.input]
    cmd += ["-loop", "1", "-framerate", fps_str, "-i", args.asset_out,
            "-filter_complex",
            "[0:v]format=yuv444p[b];[1:v]format=rgba[wm];[b][wm]overlay=format=yuv444:x='%s':y='%s':shortest=1,format=yuv420p[v]" % (x_expr, y_expr),
            "-map", "[v]", "-map", "0:a?"]
    if args.ss is not None or args.duration is not None:
        # 片段预览：音频重编码，避免 copy 时负时间戳/预卷抖动
        cmd += ["-c:a", "aac", "-b:a", "192k"]
    else:
        # 整片：音频直接 copy 不重编
        cmd += ["-c:a", "copy"]
    if args.encoder == "nvenc":
        cmd += ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "23", "-rc", "vbr", "-b:v", "0"]
    else:
        cmd += ["-c:v", "libx264", "-crf", "17", "-preset", "fast"]
    cmd += ["-pix_fmt", "yuv420p"]
    if args.duration is not None:
        cmd += ["-t", "%.3f" % args.duration]
    cmd += ["-movflags", "+faststart", args.output]
    report["ffmpeg_cmd"] = cmd
    print("RUN: " + " ".join(cmd))
    r = subprocess.run(cmd)
    if r.returncode != 0:
        report["status"] = "FAIL"
        report["returncode"] = r.returncode
    else:
        ow, oh, ofps, ofps_str = probe_video(args.output)
        report["status"] = "OK"
        report["out_size"] = [ow, oh]
        report["out_fps"] = ofps_str
    if args.report:
        os.makedirs(os.path.dirname(os.path.abspath(args.report)), exist_ok=True)
        with open(args.report, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
    print("STATUS=" + report["status"])
    sys.exit(0 if report["status"] == "OK" else 1)


if __name__ == "__main__":
    main()
