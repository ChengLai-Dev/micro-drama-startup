# -*- coding: utf-8 -*-
# 从已抽好的 270x480 帧目录生成字幕带校核 tile（裁 y280-370，6列）
# 用法: python script\工具_字幕带校核tile.py --dir D:\...\O3_ep95 --fa 900 --f0 940 --f1 1140 --step 4 --out x.jpg
import argparse, os
from PIL import Image, ImageDraw, ImageFont
ap = argparse.ArgumentParser()
ap.add_argument('--dir', required=True); ap.add_argument('--fa', type=int, required=True)
ap.add_argument('--f0', type=int, required=True); ap.add_argument('--f1', type=int, required=True)
ap.add_argument('--step', type=int, default=4); ap.add_argument('--out', required=True)
ap.add_argument('--y0', type=int, default=280); ap.add_argument('--y1', type=int, default=370)
a = ap.parse_args()
items = []
for fr in range(a.f0, a.f1 + 1, a.step):
    idx = fr - a.fa + 1
    p = os.path.join(a.dir, 'f%05d.jpg' % idx)
    if os.path.exists(p): items.append((fr, p))
cols = 6; ch = a.y1 - a.y0; label_h = 22; cell_h = ch + label_h; cw = 270
rows = (len(items) + cols - 1) // cols
sheet = Image.new('RGB', (cols * cw, rows * cell_h), (30, 30, 30))
d = ImageDraw.Draw(sheet); f = ImageFont.truetype(r'C:\Windows\Fonts\msyh.ttc', 16)
for i, (fr, p) in enumerate(items):
    im = Image.open(p).convert('RGB').crop((0, a.y0, 270, a.y1))
    x = (i % cols) * cw; y = (i // cols) * cell_h
    sheet.paste(im, (x, y))
    d.text((x + 4, y + ch + 2), 'f%d %.2fs' % (fr, fr / 25.0), font=f, fill=(255, 255, 60))
sheet.save(a.out, quality=90)
print('saved', a.out, sheet.size, 'items', len(items))
