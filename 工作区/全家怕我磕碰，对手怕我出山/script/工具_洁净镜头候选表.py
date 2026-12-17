# -*- coding: utf-8 -*-
import json, os
from PIL import Image, ImageDraw, ImageFont
ROOT = r'D:\Code\opencode-workspace\短剧创业\工作区\全家怕我磕碰，对手怕我出山'
OUT = r'D:\Code\temp\qjpk_clean_sheets'
os.makedirs(OUT, exist_ok=True)
st = json.load(open(os.path.join(ROOT, '索引', '镜头字幕状态.json'), encoding='utf-8'))
font = ImageFont.truetype(r'C:\Windows\Fonts\msyh.ttc', 18)
COLS, ROWS = 6, 5
for ep in range(82, 103):
    items = []
    for s in st['ep%02d' % ep]['shots']:
        if (not s['sub_any']) and (not s['bright_any']) and s['len_frames'] >= 16:
            p = os.path.join(ROOT, '中间产物', '镜头中帧', 'ep%02d' % ep, 'shot%03d.jpg' % (s['index'] + 1))
            if os.path.exists(p):
                items.append((s, p))
    for pg in range(0, len(items), COLS * ROWS):
        page = items[pg:pg + COLS * ROWS]
        rows = (len(page) + COLS - 1) // COLS
        cw, ch, lh = 270, 480, 30
        sheet = Image.new('RGB', (COLS * cw, rows * (ch + lh)), (235, 232, 228))
        d = ImageDraw.Draw(sheet)
        for i, (s, p) in enumerate(page):
            x = (i % COLS) * cw; y = (i // COLS) * (ch + lh)
            im = Image.open(p).convert('RGB').resize((cw, ch), Image.LANCZOS)
            sheet.paste(im, (x, y))
            d.text((x + 4, y + ch + 3), '#%03d f%d %.1fs L%d' % (s['index'], s['start_frame'], s['start_frame'] / 25, s['len_frames']), font=font, fill=(10, 10, 10))
        out = os.path.join(OUT, 'ep%02d_%02d.jpg' % (ep, pg // (COLS * ROWS)))
        sheet.save(out, quality=88)
        print(out, len(page))
