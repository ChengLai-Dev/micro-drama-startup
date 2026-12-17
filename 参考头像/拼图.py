#!/usr/bin/env python
# 把同类号头像拼成一张对比图(仅供参考学习, 不可直接用作自己头像)
import os
from PIL import Image, ImageDraw, ImageFont, ImageOps

BASE = os.path.dirname(os.path.abspath(__file__))
NAMES = ["牛哥看剧", "剧荒不慌", "随心追剧", "剧星来咯", "偷点闲蛋黄追剧", "文姬追剧", "梨大谱追剧"]
CELL_W, CELL_H, IMG = 340, 430, 300
COLS = 4
ROWS = 2
sheet = Image.new("RGB", (COLS * CELL_W, ROWS * CELL_H), (245, 242, 238))
draw = ImageDraw.Draw(sheet)
try:
    font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 40)
    font_small = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 28)
except Exception:
    font = ImageFont.load_default()
    font_small = font

for i, name in enumerate(NAMES):
    path = os.path.join(BASE, "%s_头像.jpg" % name)
    col, row = i % COLS, i // COLS
    x, y = col * CELL_W, row * CELL_H
    im = Image.open(path).convert("RGB")
    im = ImageOps.fit(im, (IMG, IMG), Image.LANCZOS)
    mask = Image.new("L", (IMG, IMG), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, IMG, IMG), fill=255)
    canvas = Image.new("RGB", (IMG, IMG), (245, 242, 238))
    canvas.paste(im, (0, 0), mask)
    sheet.paste(canvas, (x + (CELL_W - IMG) // 2, y + 15))
    label = name
    bbox = draw.textbbox((0, 0), label, font=font)
    tw = bbox[2] - bbox[0]
    draw.text((x + (CELL_W - tw) // 2, y + IMG + 30), label, font=font, fill=(30, 30, 30))

out = os.path.join(BASE, "同类追剧号头像对比图.png")
sheet.save(out)
print("saved", out, sheet.size)
