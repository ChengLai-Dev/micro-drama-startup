# -*- coding: utf-8 -*-
# 字幕带逐帧 tile：裁剪原片下部字幕带（全分辨率 y1150-1400，缩 0.5）逐帧拼图，读字幕原文/亮落帧
# 用法: python script\工具_字幕带tile.py --ep 5 --f0 220 --f1 260 --out D:\Code\temp\dh_strip\o1_in.jpg [--step 1]
import argparse, os, subprocess
from PIL import Image, ImageDraw, ImageFont
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, '原片')
FPS = 24
TMP = r'D:\Code\temp\dh_stripframes'
FONT = r'C:\Windows\Fonts\msyh.ttc'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--ep', type=int, required=True)
    ap.add_argument('--f0', type=int, required=True)
    ap.add_argument('--f1', type=int, required=True)
    ap.add_argument('--step', type=int, default=1)
    ap.add_argument('--out', required=True)
    ap.add_argument('--y0', type=int, default=1150)
    ap.add_argument('--y1', type=int, default=1400)
    ap.add_argument('--half', type=int, default=1, help='1=缩半宽 540, 0=全宽 1080')
    a = ap.parse_args()
    os.makedirs(TMP, exist_ok=True)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    src = os.path.join(SRC, '第%d集.mp4' % a.ep)
    frames = list(range(a.f0, a.f1 + 1, a.step))
    d = os.path.join(TMP, 'ep%02d_%d_%d' % (a.ep, a.f0, a.f1))
    os.makedirs(d, exist_ok=True)
    for f in os.listdir(d):
        os.remove(os.path.join(d, f))
    # 精确抽帧：select 按帧号
    expr = '+'.join('eq(n\\,%d)' % f for f in frames)
    cmd = ['ffmpeg', '-v', 'error', '-i', src, '-vf', "select='%s',crop=1080:%d:0:%d%s" % (expr, a.y1 - a.y0, a.y0, ',scale=540:-2' if a.half else ''), '-vsync', '0', '-q:v', '2', '-y', os.path.join(d, 'c%04d.jpg')]
    subprocess.run(cmd, check=True)
    files = sorted(x for x in os.listdir(d) if x.endswith('.jpg'))
    cw = 540 if a.half else 1080
    ch = (a.y1 - a.y0) // 2 if a.half else (a.y1 - a.y0)
    lh = 22
    font = ImageFont.truetype(FONT, 16)
    cols = 2
    per_page = 20
    base, ext = os.path.splitext(a.out)
    for pg in range(0, len(files), per_page):
        page = files[pg:pg + per_page]
        rows_n = (len(page) + cols - 1) // cols
        sheet = Image.new('RGB', (cols * cw, rows_n * (ch + lh)), (235, 232, 228))
        dr = ImageDraw.Draw(sheet)
        for i, fn in enumerate(page):
            im = Image.open(os.path.join(d, fn)).convert('RGB')
            x = (i % cols) * cw; y = (i // cols) * (ch + lh)
            sheet.paste(im, (x, y))
            fr = frames[pg + i]
            dr.text((x + 4, y + ch + 2), 'ep%02d f%d t=%.3fs' % (a.ep, fr, fr / FPS), font=font, fill=(10, 10, 10))
        outp = a.out if len(files) <= per_page else '%s_%02d%s' % (base, pg // per_page, ext)
        sheet.save(outp, quality=88)
        print('saved', outp, len(page), 'frames')


if __name__ == '__main__':
    main()
