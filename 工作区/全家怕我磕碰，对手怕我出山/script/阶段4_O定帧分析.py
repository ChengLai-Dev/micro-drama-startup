# -*- coding: utf-8 -*-
# 阶段4 O 段三证候选分析：逐帧字幕白芯/亮度（270x480）+ 50ms RMS + ±12帧 tile
# 用法: python script\阶段4_O定帧分析.py --ep 82 --t0 118 --t1 130 --tag O1
import json, math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT, '原片')
FPS = 25
W, H = 270, 480
SUB_Y0, SUB_Y1 = int(1230 * H / 1920), int(1370 * H / 1920)
WHITE_MIN = 225
TMP = r'D:\Code\temp\qjpk_ostudy'
FONT = r'C:\Windows\Fonts\msyh.ttc'


def analyze(ep, t0, t1, tag):
    fa = max(0, int(math.floor(t0 * FPS)))
    fb = min(int(math.ceil(t1 * FPS)), int(round(t1 * FPS)) + 1)
    src = os.path.join(SRC_DIR, '第%d集.mp4' % ep)
    out_dir = os.path.join(TMP, '%s_ep%02d' % (tag, ep))
    os.makedirs(out_dir, exist_ok=True)
    for f in os.listdir(out_dir):
        os.remove(os.path.join(out_dir, f))
    ss = (fa - 0.5) / FPS
    cmd = ['ffmpeg', '-v', 'error', '-ss', '%.4f' % ss, '-i', src,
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
        # 底部 1/3 亮度/最亮像素做闪白候选
        rows.append((fr, px, round(luma, 1)))
    feat = json.load(open(os.path.join(ROOT, '索引', '音画特征', 'ep%02d.json' % ep), encoding='utf-8'))
    rms = feat['rms50_db']
    # 字幕存在：px>=12（270x480 下白芯）合并 gap<=2 帧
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
           'frames': [{'f': r[0], 't': round(r[0] / FPS, 2), 'sub_px': r[1], 'luma': r[2],
                       'rms_db': rms[int(round(r[0] * 0.05 * 2))] if int(round(r[0] * 0.05)) < len(rms) else None,
                       'rms_db_05': rms[int(round(r[0] * 0.05))] if int(round(r[0] * 0.05)) < len(rms) else None} for r in rows]}
    outj = os.path.join(out_dir, 'analysis.json')
    json.dump(res, open(outj, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('== %s ep%02d f%d-%d subtitle intervals (frame):' % (tag, ep, fa, fb))
    for s, e in intervals:
        print('   f%d-f%d  %.2f-%.2f s' % (s, e, s / FPS, e / FPS))
    # 50ms RMS 表（按时间从 t0 到 t1，步长 0.05s）
    print('-- RMS 50ms (dB) rows of 20 windows = 1s:')
    for f in range(fa, fb, 25):
        vals = []
        for k in range(25):
            fr = f + k
            idx = int(round(fr / FPS * 20))
            vals.append(rms[idx] if idx < len(rms) else -99)
        print('f%4d %6.2fs: %s' % (f, f / FPS, ' '.join('%4.0f' % v for v in vals[:25])))
    # per-frame sub_px around transitions
    print('-- subtitle white-core per frame (only px>=2 shown):')
    for r in rows:
        if r[1] >= 2:
            print('f%d %.2f px=%d luma=%.1f' % (r[0], r[0] / FPS, r[1], r[2]))
    return res, out_dir


if __name__ == '__main__':
    args = sys.argv[1:]
    ep = int(args[args.index('--ep') + 1]); t0 = float(args[args.index('--t0') + 1]); t1 = float(args[args.index('--t1') + 1])
    tag = args[args.index('--tag') + 1] if '--tag' in args else 'O'
    analyze(ep, t0, t1, tag)
