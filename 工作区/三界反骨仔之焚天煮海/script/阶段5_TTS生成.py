# -*- coding: utf-8 -*-
# 阶段5-TTS 逐句生成（edge-tts 云溪 zh-CN-YunxiNeural，rate +10%）+ loudnorm + 实测时长
# 用法: python script\阶段5_TTS生成.py [--ver V2] [--para 4]
# 输入: 解说词\解说词定稿_<ver>.md 第 3 节逐句表（跳过 [O] 行）
# 输出:
#   解说词\解说词句子_<ver>.json   [{id, text, chars}]
#   解说配音\N01.mp3               逐句 TTS 缓存（manifest 按文本+voice+rate 判定失效）
#   解说配音\N01_norm.wav          loudnorm I=-13:TP=-2:LRA=11（48k 立体声）
#   解说配音\tts_实测_<ver>.json   [{id,text,chars,mp3,norm_wav,dur_s}]
import asyncio
import hashlib
import json
import os
import re
import subprocess
import sys

import edge_tts

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT_DIR = os.path.join(ROOT, "解说词")
VOICE_DIR = os.path.join(ROOT, "解说配音")
VOICE = "zh-CN-YunxiNeural"
RATE = "+10%"
LOUDNORM = "loudnorm=I=-13:TP=-2:LRA=11"


def parse_md(md_path):
    rows = []
    in_sec = False
    with open(md_path, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if s.startswith("## 3.") or s.startswith("## 3、"):
                in_sec = True
                continue
            if in_sec and s.startswith("## "):
                break
            if not in_sec or not s.startswith("|"):
                continue
            cells = [c.strip() for c in s.strip("|").split("|")]
            if len(cells) < 2 or not re.fullmatch(r"\d{1,3}", cells[0]):
                continue
            num = int(cells[0])
            text = cells[1].strip()
            rows.append({"id": "N%03d" % num, "num": num, "text": text})
    return rows


async def gen_one(sem, sid, text, mp3, manifest_path, manifest, force):
    key = {"text": text, "voice": VOICE, "rate": RATE}
    if not force and os.path.exists(mp3) and manifest.get(sid) == key:
        return
    async with sem:
        for attempt in range(4):
            try:
                comm = edge_tts.Communicate(text, voice=VOICE, rate=RATE)
                await comm.save(mp3)
                if os.path.exists(mp3) and os.path.getsize(mp3) > 800:
                    manifest[sid] = key
                    with open(manifest_path, "w", encoding="utf-8") as f:
                        json.dump(manifest, f, ensure_ascii=False, indent=2)
                    print("tts ok", sid, text, flush=True)
                    return
            except Exception as e:  # 工具脚本允许异常处理（重试）
                print("tts retry", sid, attempt, repr(e)[:120], flush=True)
                await asyncio.sleep(1.5 * (attempt + 1))
        raise RuntimeError("edge-tts failed for %s: %s" % (sid, text))


def probe_dur(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "csv=p=0", path], capture_output=True, text=True)
    return round(float(r.stdout.strip()), 3)


def loudnorm_to_wav(mp3, wav):
    cmd = ["ffmpeg", "-v", "error", "-i", mp3, "-af", LOUDNORM,
           "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", "-y", wav]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise RuntimeError("loudnorm failed: %s\n%s" % (mp3, r.stderr[:400]))


async def main_async(args):
    ver = args[args.index("--ver") + 1] if "--ver" in args else "V2"
    para = int(args[args.index("--para") + 1]) if "--para" in args else 4
    force = "--force" in args
    md = os.path.join(SCRIPT_DIR, "解说词定稿_%s.md" % ver)
    rows = parse_md(md)
    print("parsed sentences:", len(rows), flush=True)
    with open(os.path.join(SCRIPT_DIR, "解说词句子_%s.json" % ver), "w", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=2)
    os.makedirs(VOICE_DIR, exist_ok=True)
    manifest_path = os.path.join(VOICE_DIR, "_tts_manifest.json")
    manifest = {}
    if os.path.exists(manifest_path):
        with open(manifest_path, encoding="utf-8") as f:
            manifest = json.load(f)
    sem = asyncio.Semaphore(para)
    await asyncio.gather(*[gen_one(sem, r["id"], r["text"], os.path.join(VOICE_DIR, r["id"] + ".mp3"),
                                   manifest_path, manifest, force) for r in rows])

    out = []
    for r in rows:
        mp3 = os.path.join(VOICE_DIR, r["id"] + ".mp3")
        wav = os.path.join(VOICE_DIR, r["id"] + "_norm.wav")
        loudnorm_to_wav(mp3, wav)
        dur = probe_dur(wav)
        chars = len([c for c in r["text"] if not c.isspace()])
        out.append({"id": r["id"], "num": r["num"], "text": r["text"], "chars": chars,
                    "mp3": r["id"] + ".mp3", "norm_wav": r["id"] + "_norm.wav", "dur_s": dur})
        print("%s %5.2fs %s" % (r["id"], dur, r["text"]), flush=True)
    total = round(sum(x["dur_s"] for x in out), 2)
    res = {"ver": ver, "voice": VOICE, "rate": RATE, "loudnorm": LOUDNORM,
           "count": len(out), "total_dur_s": total, "sentences": out}
    with open(os.path.join(VOICE_DIR, "tts_实测_%s.json" % ver), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print("TOTAL %.2fs  count=%d  avg=%.2fs" % (total, len(out), total / max(1, len(out))))
    return 0


def main():
    return asyncio.run(main_async(sys.argv[1:]))


if __name__ == "__main__":
    sys.exit(main())
