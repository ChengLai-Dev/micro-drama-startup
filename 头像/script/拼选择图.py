#!/usr/bin/env python
import os
from PIL import Image, ImageDraw, ImageFont, ImageOps

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ITEMS = [
    ("A 动漫看手机低头", "晚晚追剧日记_头像A_动漫看手机_seed70707_circle.png"),
    ("B 生活自拍淡笑", "晚晚追剧日记_头像B_生活自拍淡笑_seed80808_circle.png"),
    ("C 背影氛围", "晚晚追剧日记_头像C_背影氛围_seed90909_circle.png"),
    ("D 吉祥物仓鼠", "晚晚追剧日记_头像D_吉祥物仓鼠_seed11111_circle.png"),
    ("E 文字logo", "晚晚追剧日记_头像E_文字logo_circle.png"),
]
CELL_W, CELL_H, IMG = 340, 430, 300
sheet = Image.new("RGB", (CELL_W * 5, CELL_H), (245, 242, 238))
draw = ImageDraw.Draw(sheet)
font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 38)
for i, (label, fn) in enumerate(ITEMS):
    p = os.path.join(BASE, fn)
    im = Image.open(p).convert("RGBA").resize((IMG, IMG), Image.LANCZOS)
    x = i * CELL_W
    sheet.paste(im, (x + (CELL_W - IMG) // 2, 15), im)
    bbox = draw.textbbox((0, 0), label, font=font)
    tw = bbox[2] - bbox[0]
    draw.text((x + (CELL_W - tw) // 2, IMG + 35), label, font=font, fill=(30, 30, 30))
out = os.path.join(BASE, "头像候选V3_选择图.png")
sheet.save(out)
print("saved", out)
