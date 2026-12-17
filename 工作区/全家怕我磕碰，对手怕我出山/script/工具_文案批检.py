# -*- coding: utf-8 -*-
# 解说词机械批检（定稿后安全网，只定位不修改）
import json, os, re, sys
md = sys.argv[1]
rows = []
in_sec = False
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
sents = [(n, t) for k, n, t in rows if k == 'N']
os_ = [(t) for k, n, t in rows if k == 'O']
names = ['婉宁', '陆辰', '陆沉', '陆骁', '陆啸', '陆振山', '卡森', '夜枭', '程野', '银鸦', '殷阳', '陆二少']
lens = [len(re.sub(r'\s+', '', t)) for _, t in sents]
punct = re.compile(r'[，。！？、；：,.!?;:"“”‘’（）()《》【】]')
punct_hits = [(n, t) for n, t in sents if punct.search(t)]
name_hits = {nm: [n for n, t in sents if nm in t] for nm in names}
name_hits = {k: v for k, v in name_hits.items() if v}
est_65 = sum(l for l in lens) / 6.5
est_70 = sum(l for l in lens) / 7.0
o_durs = []
for o in os_:
    m = re.search(r'(\d+(?:\.\d+)?)–(\d+(?:\.\d+)?)s', o)
    if m: o_durs.append(float(m.group(2)) - float(m.group(1)))
res = {
    'sentences': len(sents), 'chars': sum(lens),
    'avg_len': round(sum(lens) / len(lens), 2), 'max_len': max(lens),
    'over13': [{'num': n, 'len': l, 'text': t} for (n, t), l in zip(sents, lens) if l > 13],
    'punct_hits': punct_hits, 'name_hits': name_hits,
    'est_narration_s_6.5': round(est_65, 1), 'est_narration_s_7.0': round(est_70, 1),
    'o_count': len(os_), 'o_durs': o_durs, 'o_total_s': round(sum(o_durs), 1),
    'est_total_s_6.5': round(est_65 + sum(o_durs) + 0.14 * len(sents), 1),
    'est_total_s_7.0': round(est_70 + sum(o_durs) + 0.14 * len(sents), 1),
    'last_is_O': rows[-1][0] == 'O',
}
print(json.dumps(res, ensure_ascii=False, indent=2))
out = sys.argv[2] if len(sys.argv) > 2 else None
if out:
    json.dump(res, open(out, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
