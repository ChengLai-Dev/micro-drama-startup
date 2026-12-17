# -*- coding: utf-8 -*-
# 阶段4 EDL 生成：读 中间产物\EDL_源段.json（每段 N/O 的源集与起止帧）→ 计算 frames/out_start_frame → 校验 → 写 中间产物\EDL_决策.json
# 用法: python script\阶段4_生成EDL.py [--src 中间产物\EDL_源段.json] [--out 中间产物\EDL_决策.json] [--ver V1]
# 口径（references/06 §6，24fps）：
#   N 段 frames = ceil((trim_s + 0.12) * 24)，源段长必须 >= frames（不足报错）
#   O 段 frames = end_frame_excl - start_frame（源段长即帧数）
#   N 段相邻：gap = frames/24 - 0.05 - trim_s，须在 [0.07, 0.18]（入场 0.05s + 尾气口 ≥0.07s，句间静音 ≤0.18s）
import json
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FPS = 24
VOICE_DIR = os.path.join(ROOT, "解说配音")
SHOT_DIR = os.path.join(ROOT, "索引", "镜头表")


def load_shots(ep):
    p = os.path.join(SHOT_DIR, "ep%02d.json" % ep)
    if os.path.exists(p):
        return json.load(open(p, encoding="utf-8"))
    return None


def main():
    args = sys.argv[1:]
    src_path = os.path.join(ROOT, args[args.index("--src") + 1]) if "--src" in args else os.path.join(ROOT, "中间产物", "EDL_源段.json")
    out_path = os.path.join(ROOT, args[args.index("--out") + 1]) if "--out" in args else os.path.join(ROOT, "中间产物", "EDL_决策.json")
    ver = args[args.index("--ver") + 1] if "--ver" in args else "V1"
    raw = json.load(open(src_path, encoding="utf-8"))
    segs = raw["segments"]
    # 载入 TTS 裁剪实测
    tts = {}
    tpaths = [p for p in os.listdir(VOICE_DIR) if p.startswith("tts_裁剪_") and p.endswith(".json")]
    for p in tpaths:
        d = json.load(open(os.path.join(VOICE_DIR, p), encoding="utf-8"))
        for s in d["sentences"]:
            tts[s["id"]] = s
    out = []
    cur = 0
    errors = []
    for sg in segs:
        s = dict(sg)
        ep = int(s["source"]["ep"])
        a = int(s["source"]["start_frame"])
        b = int(s["source"]["end_frame_excl"])
        if s["type"] == "N":
            tid = s.get("tts_id", s["id"])
            if tid not in tts:
                errors.append("%s: TTS 未找到 %s" % (s["id"], tid))
                continue
            t = tts[tid]
            trim_s = t["trim_s"]
            need = int(math.ceil((trim_s + 0.12) * FPS - 1e-9))
            srclen = b - a
            if srclen < need:
                errors.append("%s: 源段长 %d < 需要 %d (trim=%.3f)" % (s["id"], srclen, need, trim_s))
            # 画面取 need 帧（end 独占）
            b = a + need
            frames = need
            s["trim_wav"] = t["trim_wav"]
            s["trim_s"] = trim_s
            s["tts_id"] = tid
            s["source"]["start_frame"] = a
            s["source"]["end_frame_excl"] = b
        elif s["type"] == "O":
            frames = b - a
        else:
            errors.append("%s: 未知 type %s" % (s["id"], s["type"]))
            continue
        s["frames"] = frames
        s["out_start_frame"] = cur
        cur += frames
        s["exit_frame_excl"] = cur
        # 镜头归属
        st = load_shots(ep)
        if st:
            inside = [x for x in st["shots"] if x["start_frame"] < b and x["end_frame_excl"] > a]
            s["shot_count"] = len(inside)
            s["shot_frames"] = [[x["index"], max(a, x["start_frame"]), min(b, x["end_frame_excl"])] for x in inside]
        out.append(s)
    # N 段间隙检查
    gaps = []
    for i in range(1, len(out)):
        p, c = out[i - 1], out[i]
        if p["type"] == "N" and c["type"] == "N":
            gap_frames = c["out_start_frame"] - (p["out_start_frame"] + (p["frames"]))
            # 实际静音：前句语音尾 = p.out_start + 0.05 + trim_s；下句语音起 = c.out_start + 0.05
            sil = gap_frames / FPS + p["frames"] / FPS - p["trim_s"]
            gaps.append({"from": p["id"], "to": c["id"], "gap_frames": gap_frames, "silence_s": round(sil, 3)})
            if not (0.07 - 1e-6 <= sil <= 0.18 + 1e-6):
                errors.append("%s->%s N->N 静音 %.3fs 不在 [0.07,0.18]" % (p["id"], c["id"], sil))
    # 覆盖/重复检查（同集源帧重叠）
    seen = []
    for s in out:
        ep = s["source"]["ep"]
        a, b = s["source"]["start_frame"], s["source"]["end_frame_excl"]
        for (p_id, pep, pa, pb) in seen:
            if pep == ep and not (b <= pa or a >= pb):
                errors.append("%s 与 %s 源帧重叠 ep%02d [%d,%d) vs [%d,%d)" % (s["id"], p_id, ep, a, b, pa, pb))
        seen.append((s["id"], ep, a, b))
    n_segs = [s for s in out if s["type"] == "N"]
    o_segs = [s for s in out if s["type"] == "O"]
    n_chars = sum(len([c for c in s["text"] if not c.isspace()]) for s in n_segs)
    tts_total = sum(s["trim_s"] for s in n_segs)
    total_frames = cur
    ledger = {
        "N_count": len(n_segs), "O_count": len(o_segs),
        "N_frames": sum(s["frames"] for s in n_segs), "O_frames": sum(s["frames"] for s in o_segs),
        "total_frames": total_frames, "total_s": round(total_frames / FPS, 2),
        "tts_trim_total_s": round(tts_total, 2), "O_total_s": round(sum(s["frames"] for s in o_segs) / FPS, 2),
        "O_share": round(sum(s["frames"] for s in o_segs) / max(1, total_frames), 4),
        "narration_chars": n_chars,
        "narration_speed_cps": round(n_chars / max(0.001, (sum(s["frames"] for s in n_segs) / FPS)), 2) if n_segs else None,
        "n_to_n_gaps": gaps,
    }
    res = {
        "version": ver, "fps": FPS, "total_frames": total_frames,
        "total_s": round(total_frames / FPS, 2), "segment_count": len(out),
        "spec": raw.get("spec", ""),
        "segments": out,
        "deletion_registry": raw.get("deletion_registry", []),
        "frame_ledger": ledger,
        "errors": errors,
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print("segs=%d total_frames=%d total_s=%.2f N=%d O=%d N_chars=%d cps=%.2f errors=%d" % (
        len(out), total_frames, total_frames / FPS, len(n_segs), len(o_segs), n_chars,
        ledger["narration_speed_cps"] or 0, len(errors)))
    for e in errors:
        print("ERR:", e)
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
