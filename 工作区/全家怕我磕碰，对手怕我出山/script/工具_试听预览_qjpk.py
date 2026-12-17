# -*- coding: utf-8 -*-
# 阶段 3.6 全篇试听粗剪（解说 TTS 修剪音 + 原声点粗切）＋原声点清单
# 用法: python script\工具_试听预览_qjpk.py --ver V3
import json, math, os, re, subprocess, sys, wave
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FPS = 25
SR = 48000
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from importlib import import_module
gen = import_module('阶段5_TTS生成')
ap = os.path.splitext(os.path.basename(sys.argv[0]))[0]


def read_wav(path):
    w = wave.open(path, 'rb')
    ch, sr, n = w.getnchannels(), w.getframerate(), w.getnframes()
    a = np.frombuffer(w.readframes(n), dtype=np.int16).reshape(-1, ch)
    w.close()
    if sr != SR or ch != 2:
        raise RuntimeError('unexpected wav format %s sr=%d ch=%d' % (path, sr, ch))
    return a.copy()


def o_audio(ep, t0, t1):
    src = os.path.join(ROOT, '原片', '第%d集.mp4' % ep)
    i0 = int(round(t0 * 44100)); i1 = int(round(t1 * 44100))
    dur = (i1 - i0) / 44100.0
    out = os.path.join(ROOT, '中间产物', '_preview_o_ep%d_%.1f_%.1f.wav' % (ep, t0, t1))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    af = ('atrim=start_sample=%d:end_sample=%d,asetpts=PTS-STARTPTS,'
          'afade=t=in:st=0:d=0.05,afade=t=out:st=%.3f:d=0.05,aresample=%d' % (i0, i1, max(0.0, dur - 0.05), SR))
    subprocess.run(['ffmpeg', '-v', 'error', '-i', src, '-af', af, '-ac', '2', '-c:a', 'pcm_s16le', '-y', out], check=True)
    return read_wav(out)


def main():
    args = sys.argv[1:]
    ver = args[args.index('--ver') + 1] if '--ver' in args else 'V3'
    md = os.path.join(ROOT, '解说词', '解说词定稿_%s.md' % ver)
    tts_path = os.path.join(ROOT, '解说配音', 'tts_裁剪_%s.json' % ver)
    tts = {s['id']: s for s in json.load(open(tts_path, encoding='utf-8'))['sentences']}
    # parse rows from md section 3
    rows = []; in_sec = False
    for line in open(md, encoding='utf-8'):
        s = line.strip()
        if s.startswith('## 3'):
            in_sec = True; continue
        if in_sec and s.startswith('## '):
            break
        if not in_sec or not s.startswith('|'):
            continue
        cells = [c.strip() for c in s.strip('|').split('|')]
        if len(cells) < 2: continue
        if re.fullmatch(r'\d{1,3}', cells[0]):
            rows.append(('N', int(cells[0]), cells[1]))
        elif cells[0] in ('—', '-') and '[O]' in cells[1]:
            rows.append(('O', None, cells[1]))
    track = []
    o_list = []
    for typ, num, text in rows:
        if typ == 'N':
            sid = 'N%03d' % num
            t = tts[sid]
            a = read_wav(os.path.join(ROOT, '解说配音', t['trim_wav']))
            # N 段：TTS 0.05 入场，段长 ceil((trim+0.12)*25)/25
            seg_frames = math.ceil((t['trim_s'] + 0.12) * FPS)
            seg_samples = int(round(seg_frames / FPS * SR))
            lead = int(0.05 * SR)
            buf = np.zeros((seg_samples, 2), dtype=np.int16)
            end = min(seg_samples, lead + len(a))
            buf[lead:end] = a[:end - lead]
            track.append(buf)
        else:
            m = re.search(r'ep(\d+)\s+(\d+(?:\.\d+)?)–(\d+(?:\.\d+)?)s', text)
            om = re.search(r'｜(.+)$', text)
            ep = int(m.group(1)); t0 = float(m.group(2)); t1 = float(m.group(3))
            a = o_audio(ep, t0, t1)
            # 固定到 25fps 帧边界长度（四舍五入）
            nf = int(round((t1 - t0) * FPS)); ns = nf * (SR // FPS)
            if len(a) < ns:
                a = np.vstack([a, np.zeros((ns - len(a), 2), dtype=np.int16)])
            else:
                a = a[:ns]
            track.append(a)
            o_list.append({'order': len(o_list) + 1, 'ep': ep, 't0': t0, 't1': t1, 'frames': nf,
                           'frames_range': [int(round(t0 * FPS)), int(round(t1 * FPS))], 'text': om.group(1) if om else text})
    all_a = np.vstack(track)
    out_wav = os.path.join(ROOT, '解说配音', '试听_%s_含原声粗剪.wav' % ver)
    out_mp3 = os.path.join(ROOT, '解说配音', '试听_%s_含原声粗剪.mp3' % ver)
    w = wave.open(out_wav, 'wb'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(all_a.tobytes()); w.close()
    subprocess.run(['ffmpeg', '-v', 'error', '-i', out_wav, '-c:a', 'libmp3lame', '-b:a', '160k', '-y', out_mp3], check=True)
    dur = len(all_a) / SR
    # 原声点清单
    lines = ['# 原声点清单 %s（%d 段，粗剪预估）' % (ver, len(o_list)), '',
             '| # | 集 | 时间(s) | 源帧 | 时长(s) | 原声台词原文 |', '|---|---|---|---|---|---|']
    for o in o_list:
        lines.append('| O%03d | ep%02d | %.1f–%.1f | f%d–f%d | %.2f | %s |' % (
            o['order'], o['ep'], o['t0'], o['t1'], o['frames_range'][0], o['frames_range'][1], o['frames'] / FPS, o['text']))
    lines += ['', '- 粗剪总时长 %.2fs（%.2f 分）；N 段 0.05s 入场/尾部 ≥0.07s；O 段按定稿标注时间粗切，最终以阶段 4 三证定帧为准。' % (dur, dur / 60)]
    open(os.path.join(ROOT, '解说词', '原声点清单_%s.md' % ver), 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
    # TTS 实际预算（N 段帧求和）
    n_frames = sum(math.ceil((tts['N%03d' % num]['trim_s'] + 0.12) * FPS) for typ, num, text in rows if typ == 'N')
    print(json.dumps({'ver': ver, 'n_sentences': sum(1 for r in rows if r[0] == 'N'), 'o_count': len(o_list),
                      'chars': sum(tts['N%03d' % num]['chars'] for typ, num, text in rows if typ == 'N'),
                      'n_frames': n_frames, 'n_dur_s': round(n_frames / FPS, 2), 'o_dur_s': round(sum(o['frames'] for o in o_list) / FPS, 2),
                      'total_edl_s': round(n_frames / FPS + sum(o['frames'] for o in o_list) / FPS, 2),
                      'preview_dur_s': round(dur, 2),
                      'overall_cps_by_edl': round(sum(tts['N%03d' % num]['chars'] for typ, num, text in rows if typ == 'N') / (n_frames / FPS), 2),
                      'wav': out_wav, 'mp3': out_mp3}, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
