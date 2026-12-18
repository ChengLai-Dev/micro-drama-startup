# -*- coding: utf-8 -*-
"""
通用工具：片尾「关注」动画 CTA 字卡（头像下方红「＋」点击变「✓」＋直白关注文案）
====================================================================
规则依据（AGENTS.md 硬规则 21 / 阶段 8、references/06 第 2 节）：
  - CTA 只放在正片最后一句悬念句之后，独立卡段、不解释剧情、不替代悬念句、不盖最后原声；
  - 独立卡段为数字静音（动画自带头像/加号/触控点/涟漪/星屑，不配音频）；
  - 默认停留 6.0s（规则 21 起底 ≥5 秒；任务页另有规定从其规定）；
  - 默认版式：圆形头像（白框＋暖金外发光）→ 头像下缘纯红底白「＋」徽章 → 昵称 → 金色宋体大字
    「关注我」＋暖白「看更多精彩短剧」；播放到约 2.15s 触控点点击徽章：红「＋」旋转淡出、
    白色「✓」逐笔描出、涟漪扩散＋星屑飞散，文案保持不变；无红色「关注」胶囊按钮、无黑色描边。
  - 背景默认取输入视频末段一帧（或 --bg-source 指定去字幕母带）虚化压暗，叠加金色细尘/光斑。

用法：
  python tools\\工具_片尾CTA字卡.py --input 成片\\发布版_V7_TimeBack.mp4 --output 成片\\发布版_V8_TimeBack_CTA.mp4
  # 指定去字幕母带背景取帧（推荐）
  python tools\\工具_片尾CTA字卡.py --input ... --bg-source 中间产物\\发布版_去字幕_视频_V7.mp4 ^
    --bg-time 274.6 --output 成片\\发布版_V8_TimeBack_CTA.mp4
  # 可调参数：
  #   --avatar <头像图>      默认 头像\\晚晚追剧日记_仓鼠MOSS-B站姿参考编辑_seed1002_circle.png
  #   --nickname <昵称>      默认 晚晚推剧（传空串则不显示）
  #   --text-main <大字>     默认 关注我
  #   --text-sub <小字>      默认 看更多精彩短剧（传空串则不显示）
  #   --duration <秒>        默认 6.0（<5 会 WARN；>=5 可缩短/延长停留段）
  #   --encoder x264|nvenc   默认 x264
  #   --card-out <png>       默认 <output去扩展名>_片尾字卡.png（取展示态一帧作封面/预览）
  #   --report <json>        默认 <output去扩展名>_自检.json
  #   --keep-frames          保留渲染帧目录（默认编码完即清理）
  #   --force                允许覆盖已存在输出（默认拒绝，母版版本化）

输出：在输入视频最后一句之后追加动画 CTA 卡段；正片画面/音频原样保留（只做 concat），卡段音频为
数字静音；卡段结束后不再加水印（水印步骤在 CTA 之后单独执行）。
"""
import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if os.path.join(ROOT, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "tools"))
from 剧配置 import load_account_config, account_path  # noqa: E402

DESIGN_W, DESIGN_H = 1080, 1920
FONT_SERIF = r"C:\Windows\Fonts\NotoSerifSC-VF.ttf"
FONT_SANS = r"C:\Windows\Fonts\NotoSansSC-VF.ttf"
FONT_FALLBACKS = [
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/System/Library/Fonts/PingFang.ttc",
]
DEFAULT_DURATION = 6.0

RED = (254, 44, 85)
WHITE = (255, 255, 255)
WARM_WHITE = (246, 240, 230)
GOLD_TOP = (255, 246, 208)
GOLD_MID = (255, 214, 124)
GOLD_LOW = (236, 172, 78)
GOLD_DEEP = (178, 112, 36)

# 设计稿（1080x1920）布局
AV_CX, AV_CY, AV_R = 540, 800, 132
BX, BY = 540, 930          # 头像下缘加号徽章中心
NAME_CY = 1042             # 昵称（紧贴加号徽章下方，不下移）
CTA_MAIN_CY = 1211         # 主文案「关注我」＋副文案整体放在昵称下方
CTA_MAIN_CY_NO_SUB = 1240  # 无副文案时主文案位置
CTA_SUB_CY = 1301          # 副文案「看更多精彩短剧」

# 动画时间轴（秒）
T_AV_IN = 0.28
T_NAME_IN = 0.45
T_NAME_DUR = 0.72
T_BADGE_IN = 0.62
T_BADGE_DUR = 0.52
T_MAIN_IN = 0.70
T_MAIN_DUR = 0.88
T_SUB_IN = 1.04
T_SUB_DUR = 0.72
TAP = 2.15
T_FOLLOW = TAP + 0.05
SHEEN_WINDOWS = [(1.35, 1.82), (2.95, 3.45)]
POSTER_T = 3.5

LOW_W, LOW_H = 270, 480
_ly, _lx = np.mgrid[0:LOW_H, 0:LOW_W].astype(np.float32)


# ---------- 缓动 ----------
def clamp01(x):
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def seg(t, t0, t1):
    if t1 <= t0:
        return 1.0 if t >= t1 else 0.0
    return clamp01((t - t0) / (t1 - t0))


def smoothstep(x):
    x = clamp01(x)
    return x * x * (3 - 2 * x)


def ease_out_cubic(x):
    x = clamp01(x)
    return 1 - (1 - x) ** 3


def ease_out_expo(x):
    x = clamp01(x)
    return 1.0 if x >= 1 else 1 - 2 ** (-10 * x)


def ease_in_out_cubic(x):
    x = clamp01(x)
    return 4 * x * x * x if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def ease_out_back(x, s=1.45):
    x = clamp01(x)
    c3 = s + 1
    return 1 + c3 * (x - 1) ** 3 + s * (x - 1) ** 2


# ---------- 字体 / 文字 ----------
def font_path(primary):
    if os.path.isfile(primary):
        return primary
    for p in FONT_FALLBACKS:
        if os.path.isfile(p):
            return p
    raise SystemExit("找不到可用字体（NotoSerifSC/NotoSansSC/msyhbd/系统字体候选均缺失）")


def load_font(path, size, weight=None):
    f = ImageFont.truetype(font_path(path), size)
    if weight is not None:
        try:
            f.set_variation_by_axes([weight])
        except Exception:
            pass
    return f


def fit_font(path, weight, text, base_size, track_ratio, max_width, min_size=24):
    size = base_size
    while size >= min_size:
        f = load_font(path, size, weight)
        widths = [float(f.getlength(ch)) for ch in text]
        track = size * track_ratio
        total = sum(widths) + track * max(0, len(text) - 1)
        if total <= max_width:
            return f, track
        size -= 2
    f = load_font(path, min_size, weight)
    return f, min_size * track_ratio


def text_mask(text, font, tracking=0):
    asc, desc = font.getmetrics()
    widths = [float(font.getlength(ch)) for ch in text]
    total_w = int(math.ceil(sum(widths) + tracking * max(0, len(text) - 1))) + 16
    h = asc + desc + 16
    img = Image.new("L", (max(1, total_w), max(1, h)), 0)
    d = ImageDraw.Draw(img)
    x = 8.0
    for ch, w in zip(text, widths):
        d.text((x, 8), ch, font=font, fill=255)
        x += w + tracking
    bb = img.getbbox()
    if bb:
        img = img.crop(bb)
    return img


def gold_fill(mask, top=GOLD_TOP, mid=GOLD_MID, low=GOLD_LOW, deep=GOLD_DEEP):
    w, h = mask.size
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    t = np.clip((yy / max(1, h - 1)) * 0.92 + (xx / max(1, w - 1)) * 0.08, 0, 1)
    stops = [0.0, 0.42, 0.78, 1.0]
    cols = [top, mid, low, deep]
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    for i in range(3):
        c0 = np.array(cols[i], dtype=np.float32)
        c1 = np.array(cols[i + 1], dtype=np.float32)
        u = np.clip((t - stops[i]) / (stops[i + 1] - stops[i]), 0, 1)
        if i == 0:
            rgb[:] = c0 + (c1 - c0) * u[..., None]
        else:
            sel = (t >= stops[i])[..., None]
            rgb = np.where(sel, c0 + (c1 - c0) * u[..., None], rgb)
    a = np.asarray(mask, dtype=np.float32) / 255.0
    out = np.zeros((h, w, 4), dtype=np.float32)
    out[..., :3] = rgb
    out[..., 3] = a * 255.0
    return out


def white_fill(mask, color=WARM_WHITE):
    w, h = mask.size
    out = np.zeros((h, w, 4), dtype=np.float32)
    out[..., 0], out[..., 1], out[..., 2] = color
    out[..., 3] = np.asarray(mask, dtype=np.float32)
    return out


def to_img(arr):
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")


def glow_from_mask(mask, color=(255, 200, 112), blur=28, strength=0.55, pad=90):
    m = Image.new("L", (mask.width + pad * 2, mask.height + pad * 2), 0)
    m.paste(mask, (pad, pad))
    f = 0.5
    small = m.resize((max(1, int(m.width * f)), max(1, int(m.height * f))), Image.BILINEAR)
    small = small.filter(ImageFilter.GaussianBlur(blur * f))
    m2 = small.resize(m.size, Image.BICUBIC)
    a = np.asarray(m2, dtype=np.float32) / 255.0 * strength
    arr = np.zeros((m.height, m.width, 4), dtype=np.float32)
    arr[..., 0], arr[..., 1], arr[..., 2] = color
    arr[..., 3] = np.clip(a, 0, 1) * 255.0
    return to_img(arr)


def scale_alpha(layer, alpha):
    if alpha >= 0.999:
        return layer
    arr = np.asarray(layer).copy()
    arr[..., 3] = (arr[..., 3].astype(np.float32) * max(0.0, alpha)).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")


def paste_center(canvas, layer, cx, cy, scale=1.0, alpha=1.0, dy=0.0, dx=0.0):
    if alpha <= 0.001:
        return
    img = layer
    if abs(scale - 1.0) > 1e-3:
        nw, nh = max(1, int(round(layer.width * scale))), max(1, int(round(layer.height * scale)))
        img = layer.resize((nw, nh), Image.LANCZOS)
    img = scale_alpha(img, alpha)
    x = int(round(cx + dx - img.width / 2))
    y = int(round(cy + dy - img.height / 2))
    canvas.paste(img, (x, y), img)


# ---------- 背景（低分辨率柔光层，放大后叠加） ----------
def lowres_upscale(arr_low):
    img = Image.fromarray(np.clip(arr_low, 0, 255).astype(np.uint8), "RGB")
    img = img.resize((DESIGN_W, DESIGN_H), Image.BICUBIC)
    return np.asarray(img, dtype=np.float32)


def radial_glow(cx, cy, rx, ry, color):
    d = ((_lx - cx) / rx) ** 2 + ((_ly - cy) / ry) ** 2
    g = np.exp(-d * 1.6)
    out = np.zeros((LOW_H, LOW_W, 3), dtype=np.float32)
    out[..., 0], out[..., 1], out[..., 2] = color
    return out * g[..., None]


def build_base(bg_img_path):
    base = None
    if bg_img_path and os.path.isfile(bg_img_path):
        bg = Image.open(bg_img_path).convert("RGB").resize((DESIGN_W, DESIGN_H), Image.LANCZOS)
        bg = bg.filter(ImageFilter.GaussianBlur(18))
        base = np.asarray(bg, dtype=np.float32) * 0.22 + np.array([10, 11, 16], dtype=np.float32) * 0.78
        yy, xx = np.mgrid[0:DESIGN_H, 0:DESIGN_W].astype(np.float32)
        nx = (xx / (DESIGN_W - 1) - 0.5) * 2
        ny = (yy / (DESIGN_H - 1) - 0.5) * 2
        vig = np.clip(1 - (nx * nx * 0.55 + ny * ny * 0.42) * 0.42, 0.45, 1.0)
        return base * vig[..., None]
    yy, xx = np.mgrid[0:DESIGN_H, 0:DESIGN_W].astype(np.float32)
    nx = (xx / (DESIGN_W - 1) - 0.5) * 2
    ny = (yy / (DESIGN_H - 1) - 0.5) * 2
    r2 = nx * nx * 0.85 + ny * ny * 0.72
    center = np.clip(1 - r2 * 0.95, 0, 1) ** 2
    base = np.zeros((DESIGN_H, DESIGN_W, 3), dtype=np.float32)
    base[..., 0] = 7 + center * 16
    base[..., 1] = 8 + center * 17
    base[..., 2] = 14 + center * 26
    vig = np.clip(1 - r2 * 0.48, 0.28, 1.0) ** 1.2
    return base * vig[..., None]


def build_particles():
    rng = np.random.default_rng(20261218)
    parts = []
    for _ in range(30):
        parts.append({
            "x": rng.uniform(0.04, 0.96) * LOW_W, "y0": rng.uniform(0, LOW_H + 80),
            "v": rng.uniform(9, 30), "amp": rng.uniform(2, 14),
            "freq": rng.uniform(0.3, 0.9), "phase": rng.uniform(0, math.tau),
            "sigma": rng.uniform(1.0, 2.4), "gain": rng.uniform(0.28, 0.62),
            "warm": bool(rng.random() < 0.80),
        })
    for _ in range(14):
        parts.append({
            "x": rng.uniform(0.04, 0.96) * LOW_W, "y0": rng.uniform(0, LOW_H + 80),
            "v": rng.uniform(5, 15), "amp": rng.uniform(4, 18),
            "freq": rng.uniform(0.2, 0.6), "phase": rng.uniform(0, math.tau),
            "sigma": rng.uniform(3.2, 5.2), "gain": rng.uniform(0.10, 0.26),
            "warm": bool(rng.random() < 0.75),
        })
    return parts


def build_glows():
    return {
        "warm": radial_glow(LOW_W * 0.5, LOW_H * 0.47, LOW_W * 0.85, LOW_H * 0.5, (255, 186, 96)),
        "cool": radial_glow(LOW_W * 0.5, LOW_H * 0.40, LOW_W * 1.1, LOW_H * 0.75, (60, 88, 160)),
        "warm2": radial_glow(LOW_W * 0.30, LOW_H * 0.68, LOW_W * 0.7, LOW_H * 0.42, (180, 120, 70)),
    }


def background_frame(parts, glows, t, intro):
    low = np.zeros((LOW_H, LOW_W, 3), dtype=np.float32)
    breathe = 0.72 + 0.28 * math.sin(t * 0.9 - 0.4)
    low += glows["warm"] * (0.20 * breathe)
    low += glows["cool"] * 0.10
    low += glows["warm2"] * (0.10 * (0.8 + 0.2 * math.sin(t * 0.6 + 1.0)))
    for p in parts:
        y = (p["y0"] - p["v"] * t) % (LOW_H + 80) - 40
        x = p["x"] + p["amp"] * math.sin(p["freq"] * t + p["phase"])
        s = p["sigma"]
        reach = s * 4.0
        x0, x1 = max(0, int(x - reach)), min(LOW_W, int(x + reach) + 1)
        y0, y1 = max(0, int(y - reach)), min(LOW_H, int(y + reach) + 1)
        if x1 <= x0 or y1 <= y0:
            continue
        dx = _lx[y0:y1, x0:x1] - x
        dy = _ly[y0:y1, x0:x1] - y
        g = np.exp(-(dx * dx + dy * dy) / (2 * s * s)) * p["gain"] * 255.0 * min(1.0, intro * 1.2)
        if p["warm"]:
            low[y0:y1, x0:x1, 0] += g
            low[y0:y1, x0:x1, 1] += g * 0.82
            low[y0:y1, x0:x1, 2] += g * 0.55
        else:
            low[y0:y1, x0:x1, 0] += g * 0.85
            low[y0:y1, x0:x1, 1] += g * 0.90
            low[y0:y1, x0:x1, 2] += g
    return lowres_upscale(np.clip(low, 0, 255))


def build_grain():
    rng = np.random.default_rng(7)
    layers = []
    for _ in range(6):
        n = rng.normal(0, 1, (DESIGN_H // 2, DESIGN_W // 2)).astype(np.float32)
        img = Image.fromarray(np.clip(128 + n * 22, 0, 255).astype(np.uint8), "L").resize(
            (DESIGN_W, DESIGN_H), Image.BILINEAR)
        a = (np.asarray(img, dtype=np.float32) - 128.0) * 0.055
        layers.append(a[..., None])
    return layers


# ---------- 头像 ----------
def build_avatar(avatar_path):
    size = AV_R * 2
    pad = 26
    L = size + pad * 2
    im = Image.open(avatar_path).convert("RGB")
    im = ImageOps.fit(im, (size, size), Image.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, size - 1, size - 1], fill=255)
    layer = Image.new("RGBA", (L, L), (0, 0, 0, 0))
    layer.paste(im, (pad, pad), mask)
    d = ImageDraw.Draw(layer)
    d.ellipse([pad - 4, pad - 4, pad + size + 3, pad + size + 3], outline=(250, 246, 238, 240), width=7)
    gs = 480
    yy, xx = np.mgrid[0:gs, 0:gs].astype(np.float32)
    dist = np.sqrt((xx - gs / 2) ** 2 + (yy - gs / 2) ** 2)
    ring = np.exp(-((dist - (AV_R + 7)) / 20.0) ** 2)
    ring *= np.clip((gs / 2 - dist) / 40.0, 0, 1)
    garr = np.zeros((gs, gs, 4), dtype=np.float32)
    garr[..., 0], garr[..., 1], garr[..., 2] = 255, 196, 110
    garr[..., 3] = np.clip(ring * 0.55, 0, 1) * 255
    glow = Image.fromarray(garr.astype(np.uint8), "RGBA")
    return layer, glow


# ---------- 徽章（纯红底 + 白色图标，无黑描边；2x 超采样矢量绘制） ----------
def draw_badge(t):
    logical = 260
    ss = 2
    px = logical * ss
    img = Image.new("RGBA", (px, px), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx = cy = px / 2
    r = 46 * ss
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=RED + (255,))
    d.ellipse([cx - r + 3 * ss, cy - r + 3 * ss, cx + r - 3 * ss, cy + r - 3 * ss],
              outline=(255, 130, 152, 70), width=2 * ss)

    u_plus = seg(t, T_FOLLOW, T_FOLLOW + 0.17)
    if u_plus < 1.0:
        e = ease_out_cubic(u_plus)
        ang = math.radians(45 * e)
        ps = 1.0 - 0.45 * e
        pa = 1.0 - e
        arm = 21 * ps * ss
        w = 9.5 * ps * ss
        col = WHITE + (int(255 * pa),)
        for a0 in (0.0, math.pi / 2):
            ca, sa = math.cos(ang + a0), math.sin(ang + a0)
            x0, y0 = cx - arm * ca, cy - arm * sa
            x1, y1 = cx + arm * ca, cy + arm * sa
            d.line([(x0, y0), (x1, y1)], fill=col, width=int(round(w)))
            for qx, qy in ((x0, y0), (x1, y1)):
                rr = w / 2
                d.ellipse([qx - rr, qy - rr, qx + rr, qy + rr], fill=col)

    cp = ease_out_cubic(seg(t, T_FOLLOW + 0.02, T_FOLLOW + 0.42))
    if cp > 0.001:
        pts = [(-20.0, 1.0), (-6.5, 15.0), (21.5, -14.0)]
        pts = [(cx + x * ss, cy + y * ss) for x, y in pts]
        l1 = math.hypot(pts[1][0] - pts[0][0], pts[1][1] - pts[0][1])
        l2 = math.hypot(pts[2][0] - pts[1][0], pts[2][1] - pts[1][1])
        target = cp * (l1 + l2)
        w = 10.0 * ss
        col = WHITE + (255,)

        def stroke(p0, p1):
            d.line([p0, p1], fill=col, width=int(round(w)))
            rr = w / 2
            for qx, qy in (p0, p1):
                d.ellipse([qx - rr, qy - rr, qx + rr, qy + rr], fill=col)

        if target <= l1:
            u = target / l1
            end = (pts[0][0] + (pts[1][0] - pts[0][0]) * u, pts[0][1] + (pts[1][1] - pts[0][1]) * u)
            stroke(pts[0], end)
        else:
            stroke(pts[0], pts[1])
            u = (target - l1) / l2
            end = (pts[1][0] + (pts[2][0] - pts[1][0]) * u, pts[1][1] + (pts[2][1] - pts[1][1]) * u)
            stroke(pts[1], end)
    return img.resize((logical, logical), Image.LANCZOS)


def badge_glow_layer():
    logical = 260
    arr = np.zeros((logical, logical, 4), dtype=np.float32)
    yy, xx = np.mgrid[0:logical, 0:logical].astype(np.float32)
    d = np.sqrt((xx - logical / 2) ** 2 + (yy - logical / 2) ** 2)
    g = np.exp(-((d - 47) / 26.0) ** 2) * 0.55
    arr[..., 0], arr[..., 1], arr[..., 2] = 255, 70, 100
    arr[..., 3] = np.clip(g, 0, 1) * 255
    return Image.fromarray(arr.astype(np.uint8), "RGBA")


def badge_scale(t):
    if t < T_BADGE_IN:
        return 0.0
    s = ease_out_back(seg(t, T_BADGE_IN, T_BADGE_IN + T_BADGE_DUR), 1.9)
    if 1.1 < t < TAP:
        s *= 1.0 + 0.022 * math.sin((t - 1.1) * 5.5)
    if t >= TAP:
        dt = t - TAP
        s *= 1.0 - 0.15 * math.exp(-5.5 * dt) * math.cos(15.0 * dt)
    return s


# ---------- 触控点 / 涟漪 / 星屑 ----------
def draw_touch(canvas, t):
    t0, t1 = TAP - 0.38, TAP
    if t < t0 - 0.01 or t > TAP + 0.45:
        return
    if t < t1:
        u = ease_in_out_cubic(seg(t, t0, t1))
        x = 710 + (BX + 6 - 710) * u
        y = 1160 + (BY + 10 - 1160) * u
        alpha = smoothstep(seg(t, t0, t0 + 0.12))
        sc = 1.0 - 0.16 * u
        size = 220
        layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        c = size / 2
        rr = 40 * sc
        d.ellipse([c - rr, c - rr, c + rr, c + rr], fill=(255, 255, 255, 50),
                  outline=(255, 255, 255, 220), width=3)
        r2 = rr * 0.28
        d.ellipse([c - r2, c - r2, c + r2, c + r2], fill=(255, 255, 255, 150))
        paste_center(canvas, layer, x, y, alpha=alpha)
    else:
        age = t - t1
        u = clamp01(age / 0.42)
        if u >= 1:
            return
        e = ease_out_cubic(u)
        size = 260
        layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        c = size / 2
        rr = 40 + 52 * e
        a = (1 - u) ** 2
        d.ellipse([c - rr, c - rr, c + rr, c + rr], outline=(255, 255, 255, int(230 * a)), width=4)
        r2 = 18 * (1 - u)
        if r2 > 1:
            d.ellipse([c - r2, c - r2, c + r2, c + r2], fill=(255, 255, 255, int(140 * (1 - u))))
        paste_center(canvas, layer, BX + 2, BY + 3)


def draw_ripples(canvas, t):
    for k, (t0, col, reach) in enumerate([(TAP, (255, 255, 255), 150),
                                           (TAP + 0.20, (255, 205, 130), 190),
                                           (TAP + 0.40, (255, 120, 145), 220)]):
        age = t - t0
        if age < 0 or age > 0.85:
            continue
        u = age / 0.85
        e = ease_out_cubic(u)
        rr = 46 + reach * e
        a = (1 - u) ** 2 * (0.75 if k == 0 else 0.5)
        size = 460
        layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        c = size / 2
        d.ellipse([c - rr, c - rr, c + rr, c + rr], outline=col + (int(255 * a),), width=4)
        paste_center(canvas, layer, BX, BY)


def build_sparks():
    rng = np.random.default_rng(4242)
    arr = []
    for i in range(14):
        ang = i * (math.tau / 14) + rng.uniform(-0.12, 0.12)
        dist = rng.uniform(95, 170)
        rad = rng.uniform(2.4, 5.2)
        warm = rng.random() < 0.65
        arr.append((ang, dist, rad, warm, rng.uniform(0.75, 1.0)))
    return arr


def draw_sparks(canvas, t, sparks):
    age = t - (T_FOLLOW + 0.04)
    if age < 0 or age > 0.75:
        return
    u = clamp01(age / 0.75)
    e = ease_out_cubic(u)
    a = (1 - u) ** 1.5
    size = 520
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    c = size / 2
    for ang, dist, rad, warm, k in sparks:
        r = 46 + dist * e * k
        x = c + r * math.cos(ang)
        y = c + r * math.sin(ang) * 0.92 - 18 * u
        rr = rad * (1 - 0.4 * u)
        col = (255, 214, 130) if warm else (255, 255, 255)
        d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=col + (int(235 * a),))
    paste_center(canvas, layer, BX, BY)


# ---------- 文字层 ----------
def build_name(nickname):
    if not nickname:
        return None
    font, track = fit_font(FONT_SERIF, 700, nickname, 60, 0.17, 880)
    m = text_mask(nickname, font, tracking=track)
    return to_img(white_fill(m, WARM_WHITE))


def build_cta_main(text):
    font, track = fit_font(FONT_SERIF, 900, text, 104, 0.173, 900)
    mask = text_mask(text, font, tracking=track)
    gold = gold_fill(mask)
    img = to_img(gold)
    glow = glow_from_mask(mask, color=(255, 196, 108), blur=26, strength=0.58, pad=90)
    return {"img": img, "gold": gold, "glow": glow}


def cta_main_with_sheen(cta, pos):
    if pos < -0.05 or pos > 1.05:
        return cta["img"]
    arr = cta["gold"].copy()
    h, w = arr.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    coord = (xx + (h - yy) * 0.35) / max(1, w + h * 0.35)
    center = -0.25 + pos * 1.5
    d = (coord - center) / 0.075
    sheen = np.exp(-d * d) * 0.9 + np.exp(-((coord - center + 0.14) / 0.02) ** 2) * 0.35
    s = np.clip(sheen, 0, 0.95)[..., None]
    arr[..., :3] = arr[..., :3] + (255 - arr[..., :3]) * s
    return to_img(arr)


def build_cta_sub(text):
    if not text:
        return None
    font, track = fit_font(FONT_SANS, 500, text, 48, 0.167, 860)
    m = text_mask(text, font, tracking=track)
    return to_img(white_fill(m, (228, 222, 212)))


# ---------- 场景渲染器 ----------
class FollowCardScene:
    def __init__(self, avatar_path, nickname, text_main, text_sub, bg_img_path):
        self.base = build_base(bg_img_path)
        self.parts = build_particles()
        self.glows = build_glows()
        self.av, self.av_glow = build_avatar(avatar_path)
        self.name_layer = build_name(nickname)
        self.cta = build_cta_main(text_main)
        self.sub_layer = build_cta_sub(text_sub)
        self.main_cy = CTA_MAIN_CY if text_sub else CTA_MAIN_CY_NO_SUB
        self.badge_glow = badge_glow_layer()
        self.sparks = build_sparks()
        self.grain = build_grain()
        self._badge_cache = {}

    def render(self, t, frame_idx):
        intro = smoothstep(seg(t, 0.0, 0.45))
        bg = self.base + background_frame(self.parts, self.glows, t, intro) * intro
        canvas = Image.fromarray(np.clip(bg, 0, 255).astype(np.uint8), "RGB").convert("RGBA")

        # 头像
        p_av = ease_out_expo(seg(t, T_AV_IN, T_AV_IN + 0.75))
        a_av = smoothstep(seg(t, T_AV_IN, T_AV_IN + 0.34))
        av_sc = 0.86 + 0.14 * p_av
        av_dy = (1 - p_av) * 34
        if a_av > 0:
            glow_pulse = 0.78 + 0.22 * math.sin(t * 1.5)
            follow_boost = 0.0
            if t >= T_FOLLOW:
                dt = t - T_FOLLOW
                follow_boost = 0.55 * math.exp(-dt * 2.4) * (0.6 + 0.4 * math.cos(dt * 6))
            gimg = scale_alpha(self.av_glow, a_av * clamp01(glow_pulse * 0.55 + follow_boost))
            paste_center(canvas, gimg, AV_CX, AV_CY, scale=av_sc * 1.02, dy=av_dy)
            av_img = self.av
            if abs(av_sc - 1) > 1e-3:
                av_img = self.av.resize((int(self.av.width * av_sc), int(self.av.height * av_sc)),
                                        Image.LANCZOS)
            av_img = scale_alpha(av_img, a_av)
            canvas.paste(av_img, (int(AV_CX - av_img.width / 2), int(AV_CY + av_dy - av_img.height / 2)),
                         av_img)

        # 涟漪（画在文字下方，避免细线压字）
        draw_ripples(canvas, t)

        # 昵称
        if self.name_layer is not None:
            pn = ease_out_cubic(seg(t, T_NAME_IN, T_NAME_IN + T_NAME_DUR))
            if pn > 0:
                paste_center(canvas, self.name_layer, AV_CX, NAME_CY, alpha=pn, dy=(1 - pn) * 24)

        # 主文案「关注我」（金色宋体，点击后文案不变，只做一次弹性脉冲）
        pm = ease_out_cubic(seg(t, T_MAIN_IN, T_MAIN_IN + T_MAIN_DUR))
        am = smoothstep(seg(t, T_MAIN_IN, T_MAIN_IN + 0.46))
        if am > 0:
            sc = 0.95 + 0.05 * pm
            mdy = (1 - pm) * 34
            if 1.30 < t < TAP:
                sc *= 1.0 + 0.012 * math.sin((t - 1.30) * 5.5)
            if t >= TAP:
                dt = t - TAP
                sc *= 1.0 + 0.055 * math.exp(-5.0 * dt) * math.sin(14.0 * dt)
            sheen = -1.0
            for s0, s1 in SHEEN_WINDOWS:
                if s0 <= t <= s1:
                    sheen = (t - s0) / (s1 - s0)
                    break
            main_img = cta_main_with_sheen(self.cta, sheen)
            glow_pulse = 0.80 + 0.20 * math.sin(t * 1.5)
            paste_center(canvas, scale_alpha(self.cta["glow"], am * glow_pulse), AV_CX, self.main_cy,
                         scale=sc, dy=mdy)
            paste_center(canvas, main_img, AV_CX, self.main_cy, alpha=am, scale=sc, dy=mdy)

        # 副文案
        if self.sub_layer is not None:
            ps = ease_out_cubic(seg(t, T_SUB_IN, T_SUB_IN + T_SUB_DUR))
            if ps > 0:
                paste_center(canvas, self.sub_layer, AV_CX, CTA_SUB_CY, alpha=ps * 0.95, dy=(1 - ps) * 22)

        # 触控点
        draw_touch(canvas, t)

        # 徽章（红底白＋ → ✓）
        bs = badge_scale(t)
        if bs > 0.01:
            glow_a = 0.30 + 0.12 * math.sin(t * 2.2)
            if t >= T_FOLLOW:
                dt = t - T_FOLLOW
                glow_a = min(1.0, glow_a + 0.7 * math.exp(-dt * 3.0))
            paste_center(canvas, self.badge_glow, BX, BY, alpha=clamp01(glow_a), scale=bs)
            badge = self._badge_cache.get(frame_idx)
            if badge is None:
                badge = draw_badge(t)
                self._badge_cache[frame_idx] = badge
            if abs(bs - 1) > 1e-3:
                badge = badge.resize((int(badge.width * bs), int(badge.height * bs)), Image.LANCZOS)
            canvas.paste(badge, (int(BX - badge.width / 2), int(BY - badge.height / 2)), badge)

        draw_sparks(canvas, t, self.sparks)

        out = np.asarray(canvas.convert("RGB"), dtype=np.float32)
        if intro < 1.0:
            out *= (0.15 + 0.85 * intro)
        out += self.grain[frame_idx % len(self.grain)]
        return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGB")


# ---------- 视频探测 / 取帧 / 合成 ----------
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


def extract_frame(src, t, out_png):
    cmd = ["ffmpeg", "-v", "error", "-y", "-ss", "%.3f" % float(t), "-i", src,
           "-frames:v", "1", out_png]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0 or not os.path.exists(out_png):
        raise SystemExit("背景取帧失败: %s t=%.3f %s" % (src, float(t), r.stderr[:300]))
    return out_png


def ensure_parent(path):
    d = os.path.dirname(os.path.abspath(path))
    if d:
        os.makedirs(d, exist_ok=True)


def fit_card_to_frame(frame_img, w, h):
    """把 1080x1920 设计稿等比放进目标 w x h（contain；背景用自身 cover 模糊铺满），避免横屏/非 9:16 拉伸变形。"""
    if frame_img.size == (w, h):
        return frame_img
    if (w, h) == (DESIGN_W, DESIGN_H):
        return frame_img
    # 背景：cover 裁切 + 模糊压暗，填满整幅
    if w / float(h) >= DESIGN_W / float(DESIGN_H):
        bw = w
        bh = int(round(w * DESIGN_H / float(DESIGN_W)))
    else:
        bh = h
        bw = int(round(h * DESIGN_W / float(DESIGN_H)))
    bg = frame_img.resize((bw, bh), Image.LANCZOS)
    left = (bw - w) // 2
    top = (bh - h) // 2
    bg = bg.crop((left, top, left + w, top + h)).filter(ImageFilter.GaussianBlur(24))
    bg = Image.fromarray((np.asarray(bg, dtype=np.float32) * 0.65).astype(np.uint8), "RGB")
    s = min(w / float(DESIGN_W), h / float(DESIGN_H))
    rw, rh = max(1, int(round(DESIGN_W * s))), max(1, int(round(DESIGN_H * s)))
    fg = frame_img.resize((rw, rh), Image.LANCZOS)
    bg.paste(fg, ((w - rw) // 2, (h - rh) // 2))
    return bg


def main():
    account = load_account_config(ROOT)
    ap = argparse.ArgumentParser(
        description="片尾关注动画 CTA 字卡（头像底红＋点击变✓，默认「关注我 / 看更多精彩短剧」，默认 6s 静音）")
    ap.add_argument("--input", required=True, help="正片视频（CTA 追加在其最后一句悬念之后）")
    ap.add_argument("--output", required=True, help="输出成片路径")
    ap.add_argument("--avatar", default=None, help="圆形头像图路径（默认取 账号配置.json avatar_circle）")
    ap.add_argument("--nickname", default=None, help="昵称（默认取 账号配置.json nickname；传空串不显示）")
    ap.add_argument("--text-main", default=None, help="主文案大字（默认取 账号配置.json cta_text_main 或 关注我）")
    ap.add_argument("--text-sub", default=None, help="副文案小字（默认取 账号配置.json cta_text_sub；传空串不显示）")
    ap.add_argument("--duration", type=float, default=None,
                    help="片尾卡段时长秒（默认取 账号配置.json cta_duration_s 或 6.0；规则21起底≥5s；>6 延长停留段，5–6 缩短停留段）")
    ap.add_argument("--bg-source", default=None, help="背景取帧来源视频，默认用 input")
    ap.add_argument("--bg-time", type=float, default=None, help="背景取帧时间秒，默认 源时长-0.6s")
    ap.add_argument("--bg-image", default=None, help="直接给背景图（优先于 --bg-source）")
    ap.add_argument("--card-out", default=None, help="预览帧 PNG 输出（默认 <output>_片尾字卡.png）")
    ap.add_argument("--report", default=None, help="自检 JSON 输出路径（默认 <output>_自检.json）")
    ap.add_argument("--encoder", choices=["x264", "nvenc"], default="x264")
    ap.add_argument("--keep-frames", action="store_true", help="保留渲染帧目录（默认编码后清理）")
    ap.add_argument("--force", action="store_true", help="允许覆盖已存在输出（默认拒绝，母版版本化）")
    args = ap.parse_args()
    if args.avatar is None:
        args.avatar = account_path(account, "avatar_circle", ROOT) or account_path(account, "avatar", ROOT)
        if not args.avatar:
            raise SystemExit("缺少头像：请传 --avatar 或在 账号配置.json 配置 avatar_circle")
    if args.nickname is None:
        args.nickname = account.get("nickname", "")
    if args.text_main is None:
        args.text_main = account.get("cta_text_main") or "关注我"
    if args.text_sub is None:
        args.text_sub = account.get("cta_text_sub") if "cta_text_sub" in account else "看更多精彩短剧"
    if args.duration is None:
        args.duration = float(account.get("cta_duration_s", DEFAULT_DURATION))
    if not os.path.isfile(args.input):
        raise SystemExit("输入不存在: " + args.input)
    if os.path.exists(args.output) and not args.force:
        raise SystemExit("输出已存在，拒绝覆盖（母版版本化；确需覆盖加 --force）: " + args.output)
    if not args.avatar or not os.path.isfile(args.avatar):
        raise SystemExit("头像不存在: " + str(args.avatar))
    if args.duration < 5.0 - 1e-6:
        print("WARN: CTA 时长 %.2fs < 5s（规则21默认起码5秒；任务页另有规定从其规定）" % args.duration, flush=True)
    if not args.text_main.strip():
        raise SystemExit("--text-main 不能为空")

    src = probe_video(args.input)
    w, h, fps = src["width"], src["height"], src["fps"]
    fps_str = src["fps_str"]
    src_frames = src["nb_frames"] if src["nb_frames"] else int(round(src["duration"] * fps))
    card_frames = max(1, int(round(args.duration * fps)))
    card_dur = card_frames / fps
    total_frames = src_frames + card_frames
    total_dur = total_frames / fps

    ensure_parent(args.output)
    card_png = args.card_out or os.path.splitext(args.output)[0] + "_片尾字卡.png"
    report_path = args.report or os.path.splitext(args.output)[0] + "_自检.json"
    ensure_parent(card_png)
    ensure_parent(report_path)

    work_dir = tempfile.mkdtemp(prefix="cta_follow_")
    frames_dir = os.path.join(work_dir, "frames")
    os.makedirs(frames_dir, exist_ok=True)

    # 背景帧
    bg_img_path = args.bg_image
    bg_time_used = None
    bg_source_used = args.bg_source or args.input
    if not bg_img_path:
        bg_time_used = args.bg_time if args.bg_time is not None else max(0.0, src["duration"] - 0.6)
        bg_img_path = os.path.join(work_dir, "bg_raw.png")
        extract_frame(bg_source_used, bg_time_used, bg_img_path)

    print("构建场景与图层...", flush=True)
    scene = FollowCardScene(args.avatar, args.nickname, args.text_main, args.text_sub, bg_img_path)

    poster_idx = min(card_frames - 1, max(0, int(round(min(POSTER_T, max(0.0, card_dur - 0.4)) * fps))))
    print("渲染 %d 帧（%.2fs @ %.2ffps）..." % (card_frames, card_dur, fps), flush=True)
    for i in range(card_frames):
        t = i / fps
        frame_img = fit_card_to_frame(scene.render(t, i), w, h)
        frame_img.save(os.path.join(frames_dir, "f_%04d.png" % i), compress_level=1)
        if i == poster_idx:
            frame_img.save(card_png)
        if i % 30 == 0:
            print("frame %d/%d" % (i, card_frames), flush=True)

    pattern = os.path.join(frames_dir, "f_%04d.png")
    cmd = ["ffmpeg", "-v", "error", "-y",
           "-i", args.input,
           "-framerate", fps_str, "-start_number", "0", "-i", pattern,
           "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    v_chain = ("[0:v]fps=%s,format=yuv420p[v0];"
               "[1:v]fps=%s,format=yuv420p,trim=end_frame=%d,setpts=PTS-STARTPTS[v1];"
               "[v0][v1]concat=n=2:v=1:a=0[v];" % (fps_str, fps_str, card_frames))
    if src["has_audio"]:
        a_chain = ("[0:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[a0];"
                   "[2:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                   "atrim=duration=%.6f[a1];"
                   "[a0][a1]concat=n=2:v=0:a=1[a]" % card_dur)
    else:
        a_chain = ("[2:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
                   "atrim=duration=%.6f[a]" % total_dur)
    cmd += ["-filter_complex", v_chain + a_chain, "-map", "[v]", "-map", "[a]"]
    if args.encoder == "nvenc":
        cmd += ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "19", "-rc", "vbr", "-b:v", "0"]
    else:
        cmd += ["-c:v", "libx264", "-crf", "17", "-preset", "fast"]
    cmd += ["-pix_fmt", "yuv420p", "-r", fps_str,
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-movflags", "+faststart", "-t", "%.6f" % total_dur, args.output]

    report = {
        "input": os.path.abspath(args.input), "output": os.path.abspath(args.output),
        "source_video": {"width": w, "height": h, "fps": fps_str, "nb_frames": src_frames,
                         "duration_s": round(src["duration"], 3), "has_audio": src["has_audio"]},
        "card": {"frames": card_frames, "duration_s": round(card_dur, 3),
                 "poster_png": os.path.abspath(card_png),
                 "duration_requested_s": args.duration, "rule21_min_5s": True,
                 "avatar": os.path.abspath(args.avatar), "nickname": args.nickname,
                 "text_main": args.text_main, "text_sub": args.text_sub,
                 "timeline_s": {"tap": TAP, "follow": T_FOLLOW, "sheen_windows": SHEEN_WINDOWS}},
        "bg_source": os.path.abspath(bg_source_used) if not args.bg_image else None,
        "bg_image": os.path.abspath(args.bg_image) if args.bg_image else None,
        "bg_time": bg_time_used,
        "encoder": args.encoder,
    }
    print("合成编码...", flush=True)
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        report["status"] = "FAIL"
        report["returncode"] = r.returncode
        report["error"] = r.stderr[:1200]
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)
        print("FAIL ffmpeg rc=%d: %s" % (r.returncode, r.stderr[:500]), flush=True)
        sys.exit(r.returncode if r.returncode else 3)

    out = probe_video(args.output)
    out_nb = out["nb_frames"] if out["nb_frames"] else int(round(out["duration"] * out["fps"]))
    report["out_video"] = {"width": out["width"], "height": out["height"], "fps": out["fps_str"],
                           "nb_frames": out_nb, "duration_s": round(out["duration"], 3),
                           "has_audio": out["has_audio"]}
    report["out_audio"] = {"codec": out["audio"].get("codec_name"), "sample_rate": out["audio"].get("sample_rate"),
                           "channels": out["audio"].get("channels"), "duration_s": out["audio"].get("duration")}
    report["expected_total_frames"] = total_frames
    report["expected_total_duration_s"] = round(total_dur, 3)
    report["frames_match"] = (out_nb == total_frames)
    report["duration_match"] = abs(out["duration"] - total_dur) <= 0.08
    report["size"] = os.path.getsize(args.output)
    report["status"] = "OK"
    if args.keep_frames:
        report["frames_dir"] = frames_dir
    else:
        shutil.rmtree(work_dir, ignore_errors=True)
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({k: report[k] for k in ["output", "card", "out_video", "frames_match",
                                             "duration_match", "status"]}, ensure_ascii=False, indent=2))
    print("报告: " + report_path + " ; 预览帧: " + card_png)
    return 0


if __name__ == "__main__":
    sys.exit(main())
