# -*- coding: utf-8 -*-
# 阶段4 生成 EDL V1：114 N（自动按窗口选源镜，无重叠/无 bright）+ 5 O（三证定帧）
import json, math, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = os.path.join(ROOT, '中间产物')
FPS = 25
VER = 'V4'

O_SEGS = [
    # id, ep, S, E(excl), subtitle_first, subtitle_last, entry_audit, exit_audit, text
    dict(id='O001', ep=82, S=3079, E=3214, sub_first=3091, sub_last=3199,
         entry_audit={'entry_frame': 3079, 'subtitle_frame': 3091, 'entry_le_subtitle': True, 'pre_roll_frames': 12,
                      'note': '同一镜 f3079 起（前景祖父 f3078→她 f3079 切镜）；口型约 f3086 起动；入点含同镜预卷 0.48s'},
         exit_audit={'last_frame': 3213, 'subtitle_last_frame': 3199, 'rms_tail_frame': 3211, 'margin_frames': 2,
                     'note': '末字气口后声落至 -25.6dB(f3211)；f3200-3213 为源片淡黑，f3214 起为字卡「寿宴当天 遇袭前」边界，余量回调至 2 帧防跨入字卡'},
         text='「谁给你的胆子？拿着我的枪，闯我的家，杀我的人！」',
         note='ep82 123.16–128.56；字幕亮帧 f3091「谁给你的胆子」、f3146 前后换「拿着我的枪」、f3158「闯我的家」、f3184「杀我的人」止 f3199；无闪烁'),
    dict(id='O002', ep=90, S=185, E=274, sub_first=189, sub_last=268,
         entry_audit={'entry_frame': 185, 'subtitle_frame': 189, 'entry_le_subtitle': True, 'pre_roll_frames': 4,
                      'note': '本句所在镜 f185 起（f184→f185 切镜），字幕亮帧 f189，同镜预卷 4 帧(0.16s)，受镜头边界限（前句字幕 f125 已落，无滞留）'},
         exit_audit={'last_frame': 273, 'subtitle_last_frame': 268, 'rms_tail_frame': 269, 'margin_frames': 4,
                     'note': '「代号银鸦」声落约 f268-269（RMS -18~-19），f274 切下一镜，出点取 f273（撞镜头边界回调至 0.16s）'},
         text='「黑月首席，代号银鸦。」',
         note='ep90 7.40–10.96；字幕 f189-f218「黑月首席」、f241-f268「代号银鸦」；反派喊破老底'),
    dict(id='O003', ep=95, S=994, E=1111, sub_first=994, sub_last=1110,
         entry_audit={'entry_frame': 994, 'subtitle_frame': 994, 'entry_le_subtitle': True, 'pre_roll_frames': 0,
                      'note': '前句字幕「你现在倒有了舍不得的人」止 f993，本句字幕亮帧 f994，入点取 f994（前句落幕后第一帧，防带前句字幕；受限预卷 0）'},
         exit_audit={'last_frame': 1110, 'subtitle_last_frame': 1110, 'rms_tail_frame': 1108, 'margin_frames': 3,
                     'note': '「你能护住几个」声落 f1108-1110（RMS -25 谷底），f1111 起为「先生没说过」下一句（不取），出点回调至 f1110'},
         text='「这回我先杀你珍惜的。丈夫，儿子，你能护住几个？」',
         note='ep95 39.76–44.40；末句「先生没说过」从 f1111 起切掉，保留完整问句'),
    dict(id='O004', ep=99, S=1716, E=1817, sub_first=1739, sub_last=1807,
         entry_audit={'entry_frame': 1716, 'subtitle_frame': 1739, 'entry_le_subtitle': True, 'pre_roll_frames': 23,
                      'note': '本镜 f1716 起（f1715 茶壶→f1716 老爷子，切镜）；字幕亮帧 f1739，含同镜准备 0.92s'},
         exit_audit={'last_frame': 1816, 'subtitle_last_frame': 1807, 'rms_tail_frame': 1807, 'margin_frames': 9,
                     'note': '「怎么不问怕不怕」字幕止 f1807、声落约 f1807；下一句「东西收好」字幕 f1817 起，出点取 f1816（距下一声约 9 帧，受限回调）'},
         text='「你回来救我们的时候，怎么不问怕不怕？」',
         note='ep99 68.64–72.68；老爷子反问'),
    dict(id='O005', ep=102, S=616, E=913, sub_first=624, sub_last=897,
         entry_audit={'entry_frame': 616, 'subtitle_frame': 624, 'entry_le_subtitle': True, 'pre_roll_frames': 8,
                      'note': '同镜（桌面/手）f616 起，字幕亮帧 f624，入点含 0.32s 预卷（电话画外音，声起 f624/25.0s）'},
         exit_audit={'last_frame': 912, 'subtitle_last_frame': 897, 'rms_tail_frame': 898, 'margin_frames': 15,
                     'note': '「寄回陆家」字幕止 f897、声落约 f898(35.9s)；出点 f912 留 15 帧余量，同镜稳定、无闪烁'},
         text='「午夜之前。一个人来西港七号码头。带上组织暗码和机密底册。否则，我就把陆二少一块一块寄回陆家。」',
         note='ep102 24.64–36.52；字幕 f624-649/f657-709/f732-790/f805-821/f832-897；片尾停点'),
]

# N 句窗口：num -> (ep, t0_s, t1_s)
W = {
1:(82, 96, 113), 2:(82, 96, 113), 3:(82, 113, 123.2), 4:(82, 128, 136), 5:(82, 130, 136),
6:(82, 136, 150), 7:(82, 143, 156), 8:(82, 150, 175), 9:(82, 155, 176), 10:(82, 70, 96),
11:(82, 96, 104), 12:(82, 119.0, 123.2), 13:(82, 112.6, 119.0),
14:(83, 52, 70), 15:(83, 62, 77), 16:(83, 48, 62), 17:(83, 52, 65), 18:(83, 55, 70),
19:(84, 0, 26), 20:(84, 10, 30), 21:(84, 18, 35), 22:(84, 28, 46), 23:(84, 40, 58), 24:(84, 40, 58),
25:(84, 58, 70), 26:(84, 58, 74), 27:(84, 60, 76), 28:(84, 58, 76), 29:(84, 58, 72),
30:(84, 72, 78), 31:(84, 76, 86), 32:(84, 86, 96), 33:(84, 86, 100), 34:(84, 76, 96),
35:(84, 86, 100), 36:(84, 88, 106), 37:(84, 86, 106), 38:(84, 105, 116), 39:(84, 104, 120),
40:(84, 108, 120), 41:(84, 116, 129.5), 42:(85, 0, 25),
43:(85, 25, 46), 44:(85, 44, 62), 45:(86, 24, 47), 46:(86, 18, 44), 47:(85, 50, 68),
48:(86, 8, 22), 49:(86, 16, 32), 50:(86, 16, 46), 51:(87, 68, 86), 52:(87, 82, 94), 53:(87, 86, 100),
54:(88, 0, 16), 55:(88, 12, 26), 56:(88, 24, 34), 57:(88, 30, 38), 58:(88, 35, 44),
59:(88, 38, 52), 60:(89, 36, 66),
61:(90, 10, 22), 62:(90, 10, 26), 63:(90, 12, 28), 64:(90, 14, 30), 65:(91, 0, 14),
66:(91, 18, 34), 67:(91, 30, 46), 68:(91, 12, 32),
69:(95, 0, 10), 70:(95, 3, 15), 71:(95, 0, 16), 72:(95, 44, 55), 73:(97, 0, 12), 74:(97, 8, 22),
75:(97, 18, 34), 76:(97, 28, 42), 77:(97, 34, 46), 78:(97, 40, 52), 79:(97, 40, 55),
80:(97, 48, 66), 81:(97, 48, 66), 82:(97, 44, 60), 83:(97, 48, 64), 84:(97, 58, 67),
85:(98, 32, 46), 86:(98, 32, 46), 87:(98, 32, 48), 88:(98, 56, 68), 89:(98, 58, 70), 90:(98, 58, 70),
91:(99, 33, 47), 92:(99, 33, 47), 93:(98, 6, 16), 94:(98, 44, 58), 95:(98, 62, 76),
96:(98, 66, 82), 97:(98, 70, 84), 98:(98, 66, 80), 99:(99, 0, 14), 100:(99, 12, 32),
101:(99, 45, 62), 102:(99, 62, 68.6), 103:(99, 72.7, 81),
104:(100, 0, 10), 105:(100, 6, 24), 106:(100, 8, 22), 107:(100, 16, 30), 108:(100, 20, 34), 109:(102, 0, 17),
110:(102, 6, 20), 111:(102, 14, 24.6), 112:(102, 8, 16), 113:(102, 8, 18), 114:(102, 16, 24.6),
}


OVERRIDES = {
    # num: (ep, start_frame, end_frame_excl, why)
    1: (82, 2705, 2741, 'manual：枪抵丈夫太阳穴（源字幕同场，审核片双字幕注明）'),
    5: (82, 3323, 3360, 'manual：切草莓刀+草莓特写 #071+#072 连续'),
    44: (85, 1220, 1262, 'manual：公馆大厅黑衣人接人（「公馆里埋了十二处炸药」同场）'),
}


def pick(shots, ep, t0, t1, need, used):
    a = int(round(t0 * FPS)); b = int(round(t1 * FPS))
    mid = (a + b) / 2
    cands = []
    # single shot
    for s in shots:
        if s['bright_any']:
            continue
        if s['end_frame_excl'] <= a or s['start_frame'] >= b:
            continue
        if s['len_frames'] < need:
            continue
        lo = max(s['start_frame'], a); hi = min(s['end_frame_excl'], b) - need
        if hi < lo:
            continue
        # choose start closest to window center
        st = min(max(int(round(mid - need / 2)), lo), hi)
        en = st + need
        if any(st < u1 and en > u0 for (u0, u1) in used):
            # try other valid starts inside shot
            opts = []
            for u0, u1 in used:
                pass
            # brute scan a few starts
            found = False
            for cand_st in range(lo, hi + 1, 2):
                if not any(cand_st < u1 and cand_st + need > u0 for (u0, u1) in used):
                    st = cand_st; en = st + need; found = True; break
            if not found:
                continue
        score = s['sub_frac'] * 1000.0 + (30.0 if s['sub_any'] else 0.0) + abs((st + need / 2) - mid) * 0.05 + s['luma_max'] * 0.02
        cands.append((score, st, en, 'single shot#%03d f%d-%d len%d subfrac%.2f luma%.0f' % (
            s['index'], s['start_frame'], s['end_frame_excl'], s['len_frames'], s['sub_frac'], s['luma_max'])))
    if cands:
        cands.sort(key=lambda x: x[0])
        return cands[0]
    # multi-shot contiguous within window: build ranges from non-bright shots
    segs = [s for s in shots if (not s['bright_any']) and s['end_frame_excl'] > a and s['start_frame'] < b]
    segs.sort(key=lambda s: s['start_frame'])
    best = None
    for i in range(len(segs)):
        st = max(segs[i]['start_frame'], a)
        total = 0; j = i; cur = st; shots_used = []
        while j < len(segs) and total < need:
            s = segs[j]
            if s['start_frame'] > cur + 1:
                break
            take_s = max(cur, s['start_frame'])
            take_e = min(s['end_frame_excl'], b)
            if take_e > take_s:
                shots_used.append((s, take_s, take_e)); total += take_e - take_s; cur = take_e
            if s['end_frame_excl'] >= b:
                break
            j += 1
        if total >= need:
            en = st + need
            if not any(st < u1 and en > u0 for (u0, u1) in used):
                sf = sum(s['sub_frac'] for s, _, _ in shots_used) / max(1, len(shots_used))
                score = sf * 1000 + 100 + abs((st + need / 2) - mid) * 0.05
                desc = 'multi-shot ' + ','.join('#%03d' % s['index'] for s, _, _ in shots_used) + ' f%d-%d' % (st, en)
                if best is None or score < best[0]:
                    best = (score, st, en, desc)
    if best:
        return best
    raise RuntimeError('no shot for ep%d window %.1f-%.1f need %d' % (ep, t0, t1, need))


def main():
    states = json.load(open(os.path.join(ROOT, '索引', '镜头字幕状态.json'), encoding='utf-8'))
    tts = {s['id']: s for s in json.load(open(os.path.join(ROOT, '解说配音', 'tts_裁剪_%s.json' % VER), encoding='utf-8'))['sentences']}
    # parse rows
    md = os.path.join(ROOT, '解说词', '解说词定稿_%s.md' % VER)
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
    # V4 与 V3 文本对齐（删句/最小顺句后按相似度映射回 V3 的窗口编号）
    from difflib import SequenceMatcher
    v3_rows = []; ins = False
    for line in open(os.path.join(ROOT, '解说词', '解说词定稿_V3.md'), encoding='utf-8'):
        s = line.strip()
        if s.startswith('## 3'):
            ins = True; continue
        if ins and s.startswith('## '):
            break
        if not ins or not s.startswith('|'):
            continue
        cells = [c.strip() for c in s.strip('|').split('|')]
        if len(cells) >= 2 and re.fullmatch(r'\d{1,3}', cells[0]):
            v3_rows.append((int(cells[0]), cells[1]))
    new_to_old = {}
    last_old = 0
    for typ, num, text in rows:
        if typ != 'N':
            continue
        cands = [(k, SequenceMatcher(None, text, ot).ratio()) for k, ot in v3_rows if k > last_old]
        cands.sort(key=lambda x: -x[1])
        if not cands or cands[0][1] < 0.72:
            raise RuntimeError('cannot map V4 N%d to V3: %s' % (num, text))
        new_to_old[num] = cands[0][0]; last_old = cands[0][0]
    print('V4->V3 N mapping:', json.dumps(new_to_old, ensure_ascii=False))
    used = {}  # ep -> list ranges
    for o in O_SEGS:
        used.setdefault(o['ep'], []).append((o['S'], o['E']))
    o_by_order = [o for o in O_SEGS]
    segs = []; out_frame = 0; oi = 0
    for typ, num, text in rows:
        if typ == 'N':
            t = tts['N%03d' % num]
            need = int(math.ceil((t['trim_s'] + 0.12) * FPS))
            oldnum = new_to_old[num]
            ep, t0, t1 = W[oldnum]
            if oldnum in OVERRIDES:
                ep, st, en0, desc = OVERRIDES[oldnum]
                en = st + need
                if any(st < u1 and en > u0 for (u0, u1) in used.get(ep, [])):
                    raise RuntimeError('override overlaps N%d' % num)
                desc = desc + '（起点固定 %d，长度按 need=%d）' % (st, need)
            else:
                score, st, en, desc = pick(states['ep%02d' % ep]['shots'], ep, t0, t1, need, used.get(ep, []))
            if en - st != need:
                raise RuntimeError('span mismatch N%d' % num)
            used.setdefault(ep, []).append((st, en))
            # shot frames detail
            shots_in = [s for s in states['ep%02d' % ep]['shots'] if s['end_frame_excl'] > st and s['start_frame'] < en]
            shot_frames = [[s['index'], max(st, s['start_frame']), min(en, s['end_frame_excl'])] for s in shots_in]
            if any(s['bright_any'] for s in shots_in):
                raise RuntimeError('bright shot hit N%d' % num)
            wsum = sum(s['sub_frac'] * (min(en, s['end_frame_excl']) - max(st, s['start_frame'])) for s in shots_in)
            luma = max(s['luma_max'] for s in shots_in)
            seg = {
                'id': 'N%03d' % num, 'type': 'N', 'text': text, 'trim_wav': t['trim_wav'], 'trim_s': t['trim_s'],
                'frames': need, 'out_start_frame': out_frame,
                'source': {'ep': ep, 'start_frame': st, 'end_frame_excl': en},
                'shot_count': len(shots_in), 'shot_frames': shot_frames,
                'sub_frac': round(wsum / need, 2), 'luma_max': round(luma, 1),
                'selected_reason': '窗口 ep%d %.1f-%.1fs；%s；need=%d 帧' % (ep, t0, t1, desc, need),
                'reason': '先词后画：%s' % text,
                'entry_frame': st, 'entry_time_s': round(st / FPS, 2), 'exit_frame_excl': en, 'exit_time_s': round(en / FPS, 2),
            }
            segs.append(seg); out_frame += need
            if oldnum == 3:
                # 唯一字卡：源片 ep82 f3220-3250（黑底竖排「寿宴当天 遇袭前」，1.2s，静音）
                tf = 30
                segs.append({
                    'id': 'T001', 'type': 'T', 'text': '字卡「寿宴当天 遇袭前」（源片黑底竖排字卡）', 'frames': tf,
                    'out_start_frame': out_frame,
                    'source': {'ep': 82, 'start_frame': 3220, 'end_frame_excl': 3250},
                    'entry_frame': 3220, 'entry_time_s': round(3220 / FPS, 2), 'exit_frame_excl': 3250, 'exit_time_s': 3250 / FPS,
                    'selected_reason': '全片唯一字卡（规则3，≤2处）：冷开钩子 N001-N003 共 104 帧=4.16s≤5s、无对白 teaser，紧接源片字卡「寿宴当天 遇袭前」回锚顺叙；静音',
                })
                out_frame += tf
        else:
            o = o_by_order[oi]; oi += 1
            # verify text matches o['text'] loosely
            if o['text'] not in text:
                raise RuntimeError('O text mismatch: %s vs %s' % (o['id'], text))
            frames = o['E'] - o['S']
            seg = {
                'id': o['id'], 'type': 'O', 'text': o['text'], 'frames': frames, 'out_start_frame': out_frame,
                'source': {'ep': o['ep'], 'start_frame': o['S'], 'end_frame_excl': o['E']},
                'entry_frame': o['S'], 'entry_time_s': round(o['S'] / FPS, 2),
                'exit_frame_excl': o['E'], 'exit_time_s': round(o['E'] / FPS, 2),
                'entry_audit': o['entry_audit'], 'exit_audit': o['exit_audit'], 'note': o['note'],
                'selected_reason': '原声三证定帧 %s' % o['note'],
            }
            segs.append(seg); out_frame += frames
    if oi != len(o_by_order):
        raise RuntimeError('O count mismatch %d/%d' % (oi, len(o_by_order)))
    n_segs = [s for s in segs if s['type'] == 'N']; o_segs = [s for s in segs if s['type'] == 'O']
    t_segs = [s for s in segs if s['type'] == 'T']
    edl = {
        'version': 'V1（审核片）', 'fps': FPS, 'total_frames': out_frame, 'total_s': round(out_frame / FPS, 2),
        'segment_count': len(segs), 'generated_by': 'script/阶段4_生成EDL_V1.py',
        'spec': '《全家怕我磕碰，对手怕我出山》解说版审核片：114 N + 5 O + 1 T(字卡) = 120 段；N 段长=ceil((trim+0.12)*25)；O 段三证定帧；单轨 ASS 双字幕（解说在原字幕带上方，保留原烧录字幕）；1 处字卡「寿宴当天 遇袭前」源片 ep82 f3220-3250 插在句3与句4之间（1.2s静音）；片尾停点 O005 ep102 勒索原声',
        'segments': segs,
        'deletion_registry': [
            {'candidate': 'ep82 狙击玻璃/开场旁白长段', 'type': '原片回合', 'reason': '与主线「娇气太太遇袭露一手→全家送走→返馆反杀→身份揭露→交家底→绑子勒索」无关的补充细节，删'},
            {'candidate': 'ep83 狙击玻璃 14–48s、寿宴取消安排', 'type': '原片回合', 'reason': '解说两句带过；画面不截；保时长 3 分钟内'},
            {'candidate': 'ep86 签字换人与交印章戒指、陆骁自荐换母', 'type': '原片回合', 'reason': '解说两句带过（句43-49），不单独留原声'},
            {'candidate': 'ep88–90 榴弹/十二处炸药/断电反攻细节', 'type': '原片回合', 'reason': '解说两三句带过；保留 O002 揭破身份'},
            {'candidate': 'ep92–96 旧通道枪战、程野、「先生」线', 'type': '原片支线', 'reason': '删支线；保时长与主线清晰；ep95 仅取 O003 旧搭档威胁'},
            {'candidate': 'ep100–101 假车队钓鱼、神秘来电「殷阳」', 'type': '原片回合', 'reason': '并入句104-108两句；停点改 ep102 电话勒索更具体'},
            {'candidate': 'ep103–106 发报悬赏、独闯七号仓库救子', 'type': '原片大回合', 'reason': '整段留给观众点链接；片尾停在 O005 勒索条件未展开'},
        ],
        'frame_ledger': {
            'N_count': len(n_segs), 'O_count': len(o_segs), 'T_count': len(t_segs), 'total_frames': out_frame, 'total_s': round(out_frame / FPS, 2),
            'N_frames': sum(s['frames'] for s in n_segs), 'O_frames': sum(s['frames'] for s in o_segs), 'T_frames': sum(s['frames'] for s in t_segs),
            'N_s': round(sum(s['frames'] for s in n_segs) / FPS, 2), 'O_s': round(sum(s['frames'] for s in o_segs) / FPS, 2),
            'O_share': round(sum(s['frames'] for s in o_segs) / out_frame, 4),
            'tts_trim_total_s': round(sum(s['trim_s'] for s in n_segs), 2),
            'chars_total': sum(len(re.sub(r'\s+', '', s['text'])) for s in n_segs),
        },
    }
    # checks
    cur = 0
    for s in segs:
        assert s['out_start_frame'] == cur; cur += s['frames']
        sp = s['source']; assert sp['end_frame_excl'] - sp['start_frame'] == s['frames']
    assert cur == out_frame
    # overlaps check
    by_ep = {}
    for s in segs:
        by_ep.setdefault(s['source']['ep'], []).append((s['source']['start_frame'], s['source']['end_frame_excl'], s['id']))
    for ep, arr in by_ep.items():
        arr.sort()
        for i in range(1, len(arr)):
            if arr[i][0] < arr[i-1][1]:
                raise RuntimeError('overlap ep%d %s' % (ep, arr[i-1:i+1]))
    outj = os.path.join(TMP, 'EDL_决策.json')
    json.dump(edl, open(outj, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
    print('EDL ->', outj)
    print(json.dumps(edl['frame_ledger'], ensure_ascii=False))
    for s in segs:
        src = s['source']
        print('%s %s ep%02d f%4d-%4d L%3d out%4d %s' % (s['id'], s['type'], src['ep'], src['start_frame'], src['end_frame_excl'], s['frames'], s['out_start_frame'], s['text'][:26]))


if __name__ == '__main__':
    main()
