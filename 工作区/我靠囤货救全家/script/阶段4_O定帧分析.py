# -*- coding: utf-8 -*-
# 阶段4 O 段三证候选分析：逐帧字幕白芯/亮度（270x480）+ 50ms RMS + 口型/字幕变化定位
# 用法: python script\阶段4_O定帧分析.py --ep 5 --t0 9.0 --t1 18.0 --tag O1
# 口径：囤货原片 24fps；原字幕白芯带实测 y1250–1320（全分辨率），检测带 y1224..1348
import json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT, '原片')
FPS = 24
W, H = 270, 480
SUB_Y0, SUB_Y1 = int(1224 * H / 1920), int(1348 * H / 1920)
WHITE_MIN = 225
TMP = r'D:\Code\temp\dh_ostudy'
FONT = r'C:\Windows\Fonts\msyh.ttc'


def analyze(ep, t0, t1, tag, make_tile=True):
    fa = max(0, int(math.floor(t0 * FPS)))
    fb = min(int(math.ceil(t1 * FPS)), int(round(t1 * FPS)) + 1)
    src = os.path.join(SRC_DIR, '第%d集.mp4' % ep)
    out_dir = os.path.join(TMP, '%s_ep%02d' % (tag, ep))
    os.makedirs(out_dir, exist_ok=True)
    for f in os.listdir(out_dir):
        os.remove(os.path.join(out_dir, f))
    ss = max(0.0, (fa - 0.5) / FPS)
    # 逐帧精确抽取：用 select 按帧号更稳，但 -ss 预卷 + trim 已足够；这里用 -ss + 帧数近似（fa 可能前移 1 帧，靠 f%05d 序号反推）
    cmd = ['ffmpeg', '-v', 'error', '-ss', '%.4f' % (fa / FPS), '-i', src,
           '-vf', 'scale=%d:%d' % (W, H), '-frames:v', str(fb - fa + 1),
           '-pix_fmt', 'yuvj420p', '-q:v', '2', '-y', os.path.join(out_dir, 'f%05d.jpg')]
    subprocess.run(cmd, check=True)
    files = sorted(os.listdir(out_dir))
    rows = []
    for i, fn in enumerate(files):
        fr = fa + i
        a = np.asarray(Image.open(os.path.join(out_dir, fn)).convert('RGB'))
        band = a[SUB_Y0:SUB_Y1, :, :]
        mn = band.min(axis=2)
        px = int((mn > WHITE_MIN).sum())
        luma = float(a.mean())
        rows.append((fr, px, round(luma, 1)))
    feat = json.load(open(os.path.join(ROOT, '索引', '音画特征', 'ep%02d.json' % ep), encoding='utf-8'))
    rms = feat['rms50_db']
    def rms_at(fr):
        idx = int(round(fr / FPS * 20))
        return rms[idx] if 0 <= idx < len(rms) else None
    on = [r[0] for r in rows if r[1] >= 12]
    intervals = []
    if on:
        s = p = on[0]
        for f in on[1:]:
            if f - p <= 2:
                p = f
            else:
                intervals.append((s, p)); s = p = f
        intervals.append((s, p))
    res = {'tag': tag, 'ep': ep, 'range_frames': [fa, fb], 'sub_intervals': intervals,
           'frames': [{'f': r[0], 't': round(r[0] / FPS, 3), 'sub_px': r[1], 'luma': r[2],
                       'rms_db': rms_at(r[0])} for r in rows]}
    outj = os.path.join(out_dir, 'analysis.json')
    json.dump(res, open(outj, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('== %s ep%02d f%d-%d subtitle intervals (frame):' % (tag, ep, fa, fb))
    for s, e in intervals:
        print('   f%d-f%d  %.2f-%.2f s' % (s, e, s / FPS, e / FPS))
    print('-- per-frame (f, t, sub_px, luma, rms50):')
    for r in res['frames']:
        print('f%d %.2f px=%d luma=%.1f rms=%s' % (r['f'], r['t'], r['sub_px'], r['luma'], r['rms_db']))
    if make_tile:
        # 270px 逐帧 tile：每行 8 帧，标 f/t/px/rms
        font = ImageFont.truetype(FONT, 14)
        cw, ch, lh = W, H, 30
        cols = 8
        items = list(res['frames'])
        pages = [items[i:i + cols * 3] for i in range(0, len(items), cols * 3)]
        for pi, page in enumerate(pages):
            rows_n = (len(page) + cols - 1) // cols
            sheet = Image.new('RGB', (cols * cw, rows_n * (ch + lh)), (235, 232, 228))
            d = ImageDraw.Draw(sheet)
            for i, r in enumerate(page):
                p = os.path.join(out_dir, 'f%05d.jpg' % (i + 1 + pi * cols * 3))
                if not os.path.exists(p):
                    continue
                im = Image.open(p).convert('RGB')
                x = (i % cols) * cw; y = (i // cols) * (ch + lh)
                sheet.paste(im, (x, y))
                d.text((x + 3, y + ch + 2), 'f%d t%.2f px%d r%s' % (r['f'], r['t'], r['sub_px'], r['rms_db']), font=font, fill=(10, 10, 10))
            tp = os.path.join(out_dir, 'tile_%02d.jpg' % pi)
            sheet.save(tp, quality=88)
            print('TILE', tp)
    return res, out_dir


if __name__ == '__main__':
    args = sys.argv[1:]
    ep = int(args[args.index('--ep') + 1]); t0 = float(args[args.index('--t0') + 1]); t1 = float(args[args.index('--t1') + 1])
    tag = args[args.index('--tag') + 1] if '--tag' in args else 'O'
    analyze(ep, t0, t1, tag)
