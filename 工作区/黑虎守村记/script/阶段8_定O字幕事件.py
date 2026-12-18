# -*- coding: utf-8 -*-
# 阶段8-A 发布版 O 段台词 ASS 事件：锚原片烧录字幕显示区间（白芯阈值 min(rgb)>225；gap<=2 帧合并）
#   + OCR(2fps 缓存) 定每行文本 + 白芯列轮廓最大变化帧 snap 行边界 + 校正原文映射
# 用法: python script\阶段8_定O字幕事件.py
# 输出: 中间产物\发布版_O台词事件.json
import json
import os

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STUDY = r"D:\Code\temp\hh_ostudy"
EDL = os.path.join(ROOT, "中间产物", "EDL_决策.json")
OUT = os.path.join(ROOT, "中间产物", "发布版_O台词事件.json")

FA = {"O001": 1095, "O002": 1185, "O003": 1485, "O004": 1875, "O005": 315, "O006": 1455,
      "O007": 675, "O008": 1635, "O009": 1305, "O010": 1665, "O011": 525, "O012": 1875}
DIRS = {"O001": "O01_ep01", "O002": "O02_ep02", "O003": "O03_ep03", "O004": "O04_ep03",
        "O005": "O05_ep04", "O006": "O06_ep04", "O007": "O07_ep05", "O008": "O08_ep06",
        "O009": "O09_ep07", "O010": "O10_ep07", "O011": "O11_ep08", "O012": "O12_ep08"}
W, H = 270, 480
Y0, Y1 = int(1320 * H / 1922), int(1400 * H / 1922)

# OCR 原读文本（或去空白归一后） -> 校正原文
FIX = {
    "可爱就可爱": "杀就杀",
    "周大壮": "周大壮",
    "可爱我的是你": "杀我的是你",
    "可爱的也是你记着了": "杀你的也是你记着了",
    "32我兜里就32": "三十二我兜里就三十二",
    "不咬好人": "不咬好人",
    "坏人看情况": "坏人看情况",
    "公社通知": "公社通知",
    "全公社所有家犬": "全公社所有家犬",
    "3日内自行处理": "3日内自行处理",
    "逾期不处理的": "逾期不处理的",
    "由可爱统一可爱": "由打狗队统一捕杀",
    "哎不冤": "哎不冤",
    "赵德贵可爱是假": "赵德贵打狗是假",
    "要你狗场是真": "要你狗场是真",
    "狗场后面堆着干草": "狗场后面堆着干草",
    "你俩绕到后墙": "你俩绕到后墙",
    "把油浇上": "把油浇上",
    "火一点就走": "火一点就走",
    "别让人看见": "别让人看见",
    "宋金山赵德贵": "宋金山赵德贵",
    "你亲眼看见的": "你亲眼看见的",
    "但你看见的是我往山上跑": "但你看见的是我往山上跑",
    "没看见我绕回来": "没看见我绕回来",
    "你左脚没鞋": "你左脚没鞋",
    "这只右脚你的": "这只右脚你的",
    "赵主任这鞋好像真是你的": "赵主任这鞋好像真是你的",
    "闭嘴": "闭嘴",
    "跑啊你再跑": "跑啊你再跑",
    "昨晚来狗场可爱": "昨晚来狗场放火",
    "的人是你指使的": "的人是你指使的",
    "你还要我说什么": "你还要我说什么",
    "V|啊": "啊？",
    "啊": "啊？",
    "你你没证据你没证据": "你你没证据",
    "我还没说完": "我还没说完",
    "你昨晚光着一只脚回家的": "你昨晚光着一只脚回家的",
    "村东头卖豆腐的老陈看见了": "村东头卖豆腐的老陈看见了",
    "你要不要我去把他叫来": "你要不要我去把他叫来",
    "明天晚上你俩去": "明天晚上你俩去",
    "狗场后面把肉扔进去它吃了": "狗场后面把肉扔进去它吃了",
    "天亮就是一条可爱狗": "天亮就是一条死狗",
    "关你什么事": "关你什么事",
}


def norm(s):
    return "".join(ch for ch in s if not ch.isspace())


def main():
    edl = json.load(open(EDL, encoding="utf-8"))
    caches = {}

    def ocr(ep):
        if ep not in caches:
            p = os.path.join(ROOT, "观看笔记", "_ocr", "ep%02d_roi_0.68-0.74.json" % ep)
            caches[ep] = json.load(open(p, encoding="utf-8"))["samples"]
        return caches[ep]

    out = []
    for sg in edl["segments"]:
        if sg["type"] != "O":
            continue
        oid = sg["id"]; ep = sg["source"]["ep"]; S = sg["source"]["start_frame"]; E = sg["source"]["end_frame_excl"]
        out0 = sg["out_start_frame"]
        fa = FA[oid]; d = os.path.join(STUDY, DIRS[oid])
        files = sorted(f for f in os.listdir(d) if f.endswith(".jpg"))
        px = {}; prof = {}
        for k, fn in enumerate(files):
            fr = fa + k
            if fr < S - 20 or fr > E + 20:
                continue
            a = np.asarray(Image.open(os.path.join(d, fn)).convert("RGB"))
            band = a[Y0:Y1]
            mask = (band.min(axis=2) > 225)
            px[fr] = int(mask.sum())
            prof[fr] = mask.sum(axis=0).astype(np.int32)
        # on 区间（gap<=2 帧合并：帧差 <=3）；从前 60 帧起算，便于找首行真实边界（不把上一句尾显示算进来）
        RS = max(fa, S - 60)
        on = [f for f in range(RS, E) if px.get(f, 0) >= 12]
        intervals = []
        if on:
            st = p = on[0]
            for f in on[1:]:
                if f - p <= 3:
                    p = f
                else:
                    intervals.append((st, p)); st = p = f
            intervals.append((st, p))
        cache = ocr(ep)
        samples = []
        for k, v in cache.items():
            fr = int(k)
            items = v.get("items") or []
            if isinstance(items, str):
                txt = items
            else:
                txt = "|".join(x["text"] for x in items)
            samples.append((fr, norm(txt)))
        samples.sort()

        def text_at(fr):
            # 最近的 OCR 样本（±)
            best = min(samples, key=lambda x: abs(x[0] - fr))
            return best[1] if best[1] else ""

        for (a, b) in intervals:
            ss = [(f, t) for (f, t) in samples if a <= f <= b]
            # 空文本填补
            cleaned = []
            last = ""
            for f, t in ss:
                if not t:
                    t = last
                else:
                    last = t
                cleaned.append((f, t))
            if not cleaned:
                cleaned = [(a, text_at(a))]
            # 去首尾空
            cleaned = [(f, t) for (f, t) in cleaned if t] or [(a, text_at(a))]
            # 连续同文 run
            runs = []
            for f, t in cleaned:
                if runs and runs[-1][2] == t:
                    runs[-1][1] = f
                else:
                    runs.append([f, f, t])
            # 边界
            bounds = []
            for k in range(1, len(runs)):
                lo = runs[k - 1][1] + 1
                hi = runs[k][0]
                bestf = hi; bestd = -1
                for f in range(max(lo, a), min(hi, b) + 1):
                    if f - 1 in prof and f in prof:
                        dd = int(np.abs(prof[f] - prof[f - 1]).sum())
                        if dd > bestd:
                            bestd = dd; bestf = f
                bounds.append(bestf)
            # 组合事件
            starts = [a] + bounds
            ends = [bnd - 1 for bnd in bounds] + [b]
            for (st, en, (_, _, raw)) in zip(starts, ends, runs):
                if en < S or st >= E:
                    continue
                was_head_clipped = st < S
                if st < S:
                    st = S
                if en >= E:
                    en = E - 1
                if was_head_clipped and (en + 1 - st) < 15:  # 被 O 入点裁剩的上一句残尾（<0.5s）不显示
                    continue
                txt = FIX.get(raw, FIX.get(norm(raw), raw))
                out.append({
                    "oid": oid, "ep": ep, "raw": raw, "text": txt,
                    "src_start": int(st), "src_end_excl": int(en) + 1,
                    "out_start": int(out0 + st - S), "out_end_excl": int(out0 + en + 1 - S),
                    "t_start": round((out0 + st - S) / 30.0, 3), "t_end": round((out0 + en + 1 - S) / 30.0, 3),
                    "interval_on": [a, b],
                })
                print("%s %-22s src[%d-%d] out[%d-%d] %.2f-%.2f" % (
                    oid, txt, st, en + 1, out0 + st - S, out0 + en + 1 - S,
                    (out0 + st - S) / 30.0, (out0 + en + 1 - S) / 30.0))
    json.dump({"events": out, "count": len(out), "fix_map": FIX}, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("TOTAL", len(out), "->", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
