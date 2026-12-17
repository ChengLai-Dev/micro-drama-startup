#!/usr/bin/env python
import os
from PIL import Image, ImageDraw, ImageFont

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ITEMS = [
    ("原图MOSS-B坐姿", "晚晚追剧日记_仓鼠MOSS-B_抱爆米花耳机_seed33333_circle.png"),
    ("参考编辑1001", "晚晚追剧日记_仓鼠MOSS-B站姿参考编辑_seed1001_circle.png"),
    ("参考编辑1002", "晚晚追剧日记_仓鼠MOSS-B站姿参考编辑_seed1002_circle.png"),
    ("文生图站姿77777", "晚晚追剧日记_仓鼠MOSS-B站姿_seed77777_circle.png"),
]
CELL_W, CELL_H, IMG = 340, 430, 300
sheet = Image.new("RGB", (CELL_W * 4, CELL_H), (245, 242, 238))
draw = ImageDraw.Draw(sheet)
font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 34)
for i, (label, fn) in enumerate(ITEMS):
    im = Image.open(os.path.join(BASE, fn)).convert("RGBA").resize((IMG, IMG), Image.LANCZOS)
    x = i * CELL_W
    sheet.paste(im, (x + (CELL_W - IMG) // 2, 15), im)
    bbox = draw.textbbox((0, 0), label, font=font)
    draw.text((x + (CELL_W - (bbox[2] - bbox[0])) // 2, IMG + 35), label, font=font, fill=(30, 30, 30))
out = os.path.join(BASE, "MOSS-B改站姿_参考编辑对比图.png")
sheet.save(out)
print("saved", out)
