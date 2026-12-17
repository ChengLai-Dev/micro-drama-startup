# -*- coding: utf-8 -*-
"""把 _ocr_epNN.json 压成紧凑摘要：对白行 / 名条 / 其他文本。"""
import json
import re
import sys
from pathlib import Path

NOTE_DIR = Path(__file__).resolve().parents[1] / "观看笔记"
JUNK = re.compile(r"^[A-Za-z0-9·\.\-/\s]{1,6}$")


def is_junk(text):
    return bool(JUNK.match(text))


def main(eps):
    for ep in eps:
        data = json.loads((NOTE_DIR / f"_ocr_ep{ep:02d}.json").read_text(encoding="utf-8"))
        print(f"== ep{ep:02d}  duration={data['duration']}s ==")
        print("-- 对白（底部字幕带）--")
        for r in data["subtitles"]:
            if r["box"][1] < 1400:
                continue
            if is_junk(r["text"]):
                continue
            print(f"{r['start']:6.2f}-{r['end']:6.2f}  {r['text']}")
        print("-- 名条/其他（y<1400，去噪）--")
        for r in data["subtitles"] + data["other_text"]:
            if r["box"][1] >= 1400:
                continue
            if is_junk(r["text"]) or r["score"] < 0.8:
                continue
            print(f"{r['start']:6.2f}-{r['end']:6.2f}  y={r['box'][1]:4d}  {r['text']}")
        print()


if __name__ == "__main__":
    main([int(x) for x in sys.argv[1:]] or [1, 2, 3])
