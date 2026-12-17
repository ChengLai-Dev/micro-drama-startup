#!/usr/bin/env python
import os
from PIL import Image, ImageDraw, ImageFont

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ITEMS = [
    ("第一版D(FLUX)", "晚晚追剧日记_头像D_吉祥物仓鼠_seed11111_circle.png"),
    ("MOSS-A 塞满腮帮", "晚晚追剧日记_仓鼠MOSS-A_塞满腮帮_seed22222_circle.png"),
    ("MOSS-B 抱爆米花", "晚晚追剧日记_仓鼠MOSS-B_抱爆米花耳机_seed33333_circle.png"),
    ("MOSS-C Q版大头", "晚晚追剧日记_仓鼠MOSS-C_Q版大头_seed44444_circle.png"),
    ("MOSS-D 站姿抱种子", "晚晚追剧日记_仓鼠MOSS-D_站姿抱种子_seed55555_circle.png"),
]
CELL_W, CELL_H, IMG = 340, 430, 300
sheet = Image.new("RGB", (CELL_W * 5, CELL_H), (245, 242, 238))
draw = ImageDraw.Draw(sheet)
font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 34)
for i, (label, fn) in enumerate(ITEMS):
    im = Image.open(os.path.join(BASE, fn)).convert("RGBA").resize((IMG, IMG), Image.LANCZOS)
    x = i * CELL_W
    sheet.paste(im, (x + (CELL_W - IMG) // 2, 15), im)
    bbox = draw.textbbox((0, 0), label, font=font)
    draw.text((x + (CELL_W - (bbox[2] - bbox[0])) // 2, IMG + 35), label, font=font, fill=(30, 30, 30))
out = os.path.join(BASE, "仓鼠MOSS版_选择图.png")
sheet.save(out)
print("saved", out)
