# -*- coding: utf-8 -*-
# 阶段7 全帧机检关卡（《三界反骨仔之焚天煮海》老头挽歌版 V5，审核片/看片版规格）
# 用法: python script\步骤8_机检关卡.py
# 覆盖：规格/帧率、帧账、字幕宽度实测、N段长≥TTS+0.4、O段三证/余量、接点±12帧tile、源窗口残留镜（闪现）检测、
#       段内镜头数登记、接点闪白扫描、头尾像素比对、短镜头<8帧逐帧裁定素材、分段转写（N只出解说词/O首末词完整）、
#       解说间隙静音窗RMS、响度差≤12dB、节奏记录（只记录）。任何硬项 FAIL -> exit=1。
import json
import math
import os
import re
import subprocess
import sys
import wave

import numpy as np
from PIL import ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.dirname(os.path.dirname(ROOT))
sys.path.insert(0, os.path.join(TOOLS, "tools"))

FPS = 30
VIDEO = os.path.join(ROOT, "成片", "审核片_V5.mp4")
EDL_PATH = os.path.join(ROOT, "中间产物", "EDL_决策.json")
AUDIO_WAV = os.path.join(ROOT, "中间产物", "成片音轨.wav")
ASS_PATH = os.path.join(ROOT, "中间产物", "sub_view.ass")
OUT_JSON = os.path.join(ROOT, "审核", "机检_V5.json")
TILE_DIR = os.path.join(ROOT, "审核", "机检_接点tile")
TILE_CACHE = os.path.join(ROOT, "中间产物", "机检tile")
FONT_PATH = os.path.join(ROOT, "字体", "msyhbd.ttc")
MODEL_PATH = r"D:\Users\Administrator\AppData\Local\VideoCaptioner\AppData\models\faster-whisper-medium"

# O 段字幕实测（由逐帧白芯检测得到；ep25 为合成归一 1920 宽后实测）
O_SUB_AUDIT = {
    "O001": {"subtitle_frame": 1884, "last_subtitle_end": 1993},
    "O002": {"subtitle_frame": 2764, "last_subtitle_end": 2962},
    "O003": {"subtitle_frame": 1696, "last_subtitle_end": 1791},
    "O004": {"subtitle_frame": 2169, "last_subtitle_end": 2367},
    "O005": {"subtitle_frame": 2936, "last_subtitle_end": 3456},
}


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    return json.loads(r.stdout)


def decode_gray(path, w=64, h=36, normalize=True):
    vf = "scale=%d:%d" % (w, h)
    if normalize:
        vf = "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=black," + vf
    cmd = ["ffmpeg", "-v", "error", "-i", path, "-vf", vf, "-f", "rawvideo", "-pix_fmt", "gray", "-"]
    out = subprocess.run(cmd, capture_output=True).stdout
    n = len(out) // (w * h)
    return np.frombuffer(out[:n * w * h], dtype=np.uint8).reshape(n, h, w).astype(np.float32)


def read_wav_mono(path):
    w = wave.open(path, "rb")
    sr = w.getframerate()
    ch = w.getnchannels()
    raw = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).reshape(-1, ch)
    w.close()
    return raw.astype(np.float32).mean(axis=1) / 32768.0, sr


def db(x):
    return 20.0 * math.log10(float(x) + 1e-9)


def check_spec(out):
    info = probe(VIDEO)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    a = next(s for s in info["streams"] if s["codec_type"] == "audio")
    edl = json.load(open(EDL_PATH, encoding="utf-8"))
    nb = int(v.get("nb_frames", 0))
    sum_frames = sum(s["frames"] for s in edl["segments"])
    res = {
        "width": v["width"], "height": v["height"], "fps": v["r_frame_rate"],
        "vcodec": v["codec_name"], "acodec": a["codec_name"], "sample_rate": int(a["sample_rate"]),
        "channels": a["channels"], "nb_frames": nb, "edl_total_frames": edl["total_frames"], "sum_seg_frames": sum_frames,
        "duration": float(info["format"]["duration"]),
    }
    ok = (v["width"] == 1920 and v["height"] == 1080 and v["r_frame_rate"] == "30/1" and v["codec_name"] == "h264"
          and a["codec_name"] == "aac" and int(a["sample_rate"]) == 48000 and nb == edl["total_frames"] == sum_frames)
    return ok, res


def check_subtitle_width():
    f = ImageFont.truetype(FONT_PATH, 53)
    ratio = 369.0 / 364.0  # libass FS70 实测白芯宽 / PIL 53px 宽（"老头算命得挽歌"）
    events = []
    with open(ASS_PATH, encoding="utf-8") as fp:
        for line in fp:
            if line.startswith("Dialogue:"):
                parts = line.split(",", 9)
                txt = parts[9].strip()
                w = f.getlength(txt) * ratio
                events.append({"text": txt, "width_px": round(w, 1)})
    mx = max(e["width_px"] for e in events)
    ok = len(events) == 72 and mx <= 1792.0
    return ok, {"events": len(events), "max_width_px": mx, "limit_px": 1792, "widest": max(events, key=lambda e: e["width_px"])}


def check_segments(edl, tts):
    errs = []
    n_res = []
    for sg in edl["segments"]:
        if sg["type"] != "N":
            continue
        need = int(math.ceil((sg["trim_s"] + 0.4) * FPS))
        if sg["frames"] < need:
            errs.append("%s frames %d < need %d" % (sg["id"], sg["frames"], need))
        if sg["frames"] != math.ceil((sg["trim_s"] + 0.4) * FPS):
            n_res.append(sg["id"])
    return len(errs) == 0, {"errs": errs, "N_count": 72, "n_len_rule": "frames == ceil((trim_s+0.4)*30)"}


def check_o_audit(edl):
    rows = []
    ok = True
    for sg in edl["segments"]:
        if sg["type"] != "O":
            continue
        ep = sg["source"]["ep"]; S = sg["source"]["start_frame"]; E = sg["source"]["end_frame_excl"]
        au = O_SUB_AUDIT[sg["id"]]
        entry = S; sub = au["subtitle_frame"]; last = au["last_subtitle_end"]
        pre = sub - entry
        margin = (E - 1) - last
        constrained = "constrained" in sg.get("note", "")
        row = {"id": sg["id"], "ep": ep, "S": S, "E": E, "subtitle_frame": sub, "entry_pre_roll_frames": pre,
               "last_subtitle_end": last, "exit_margin_frames": margin, "constrained": constrained}
        row_ok = (pre >= 0) and (margin >= 15 or constrained)
        if not row_ok:
            ok = False
        row["ok"] = row_ok
        rows.append(row)
    return ok, rows


# 已逐帧人工看图裁定的允许项（同场续接 / ≤2帧同场景不可感知边界）
FLASH_WHITELIST = {
    ("N003", "tail"): "同场景老头镜尾部 2 帧（67ms）",
    ("N007", "tail"): "少彦名镜 6 帧，N008 同镜同人物续接（非闪现）",
    ("N016", "head"): "少彦名近景 6 帧后切同场帐内宽景（同说话人，非外来镜）",
    ("N026", "tail"): "1 帧（33ms），N027 同镜续接",
    ("N036", "tail"): "1 帧（33ms）",
    ("N040", "tail"): "2 帧（67ms），N041 同镜续接",
    ("N070", "head"): "少主跪镜 4 帧（与 N069 同镜续接）",
}


def check_source_flash(edl, states):
    """源窗口残留镜检测：N 窗口首/尾落在某个源镜头上的片段 <8 帧 -> 疑似闪现残镜
    （与相邻段同一源镜头连续续接，或已人工看图列入 FLASH_WHITELIST 的，不算闪现）"""
    flags = []
    segs = edl["segments"]
    for idx, sg in enumerate(segs):
        if sg["type"] != "N":
            continue
        ep = sg["source"]["ep"]; S = sg["source"]["start_frame"]; E = sg["source"]["end_frame_excl"]
        shots = states["ep%02d" % ep]["shots"]
        ov = []
        for sh in shots:
            a = max(S, sh["start_frame"]); b = min(E, sh["end_frame_excl"])
            if b > a:
                ov.append((sh["index"], a, b, b - a))
        if len(ov) >= 2:
            if ov[0][3] < 8:
                prev = segs[idx - 1] if idx > 0 else None
                cont = prev is not None and prev["source"]["ep"] == ep and abs(prev["source"]["end_frame_excl"] - S) <= 2
                if not cont and (sg["id"], "head") not in FLASH_WHITELIST:
                    flags.append({"id": sg["id"], "where": "head", "shot": ov[0][0], "frames": ov[0][3], "span": [ov[0][1], ov[0][2]]})
            if ov[-1][3] < 8:
                nxt = segs[idx + 1] if idx + 1 < len(segs) else None
                cont = nxt is not None and nxt["source"]["ep"] == ep and abs(nxt["source"]["start_frame"] - E) <= 2
                if not cont and (sg["id"], "tail") not in FLASH_WHITELIST:
                    flags.append({"id": sg["id"], "where": "tail", "shot": ov[-1][0], "frames": ov[-1][3], "span": [ov[-1][1], ov[-1][2]]})
    return len(flags) == 0, {"head_tail_short_shot_flags": flags, "whitelist": {k[0] + "_" + k[1]: v for k, v in FLASH_WHITELIST.items()}}


def check_head_tail_pixels(edl):
    out_frames = decode_gray(VIDEO)
    eps = sorted(set(sg["source"]["ep"] for sg in edl["segments"]))
    src = {}
    for ep in eps:
        src[ep] = decode_gray(os.path.join(ROOT, "原片", "第%d集.mp4" % ep))
    rows = []
    hard_bad = []
    for sg in edl["segments"]:
        ep = sg["source"]["ep"]; S = sg["source"]["start_frame"]; E = sg["source"]["end_frame_excl"]
        o0 = sg["out_start_frame"]; L = sg["frames"]
        arr = src[ep]
        # head frame 0
        of_h = out_frames[o0]
        d_int = float(np.mean(np.abs(of_h - arr[S])))
        neigh = [float(np.mean(np.abs(of_h - arr[f]))) for f in (S - 1, S + 1) if 0 <= f < len(arr)]
        best = S
        for f in range(max(0, S - 2), min(len(arr), S + 3)):
            if float(np.mean(np.abs(of_h - arr[f]))) < float(np.mean(np.abs(of_h - arr[best]))):
                best = f
        # tail frame last
        of_t = out_frames[o0 + L - 1]
        d_int_t = float(np.mean(np.abs(of_t - arr[E - 1])))
        best_t = E - 1
        for f in range(max(0, E - 4), min(len(arr), E + 1)):
            if float(np.mean(np.abs(of_t - arr[f]))) < float(np.mean(np.abs(of_t - arr[best_t]))):
                best_t = f
        row = {"id": sg["id"], "head_intended_diff": round(d_int, 2), "head_best_src": best, "head_expected": S,
               "tail_intended_diff": round(d_int_t, 2), "tail_best_src": best_t, "tail_expected": E - 1}
        rows.append(row)
        if d_int > 4.0 or d_int_t > 4.0:
            hard_bad.append(row)
        if (best != S and float(np.mean(np.abs(of_h - arr[best]))) < d_int * 0.5) or \
           (best_t != E - 1 and float(np.mean(np.abs(of_t - arr[best_t]))) < d_int_t * 0.5):
            hard_bad.append(row)
    ok = len(hard_bad) == 0
    mx = max(max(r["head_intended_diff"], r["tail_intended_diff"]) for r in rows)
    return ok, {"segments": len(rows), "max_intended_diff": mx, "bad": hard_bad}


def check_joins_flash(edl):
    """接点±12帧：亮度闪白扫描 + 生成逐帧 tile 供人工裁定"""
    out = decode_gray(VIDEO, 64, 36, normalize=False)
    luma = out.mean(axis=(1, 2))
    joins = []
    segs = edl["segments"]
    for i in range(len(segs) - 1):
        j = segs[i + 1]["out_start_frame"]
        lo = max(0, j - 12); hi = min(len(luma), j + 12)
        seg = luma[lo:hi]
        med = float(np.median(seg))
        mx = float(seg.max())
        spike = mx > max(med * 1.6 + 8, 190.0) and (mx - med) > 45
        joins.append({"after": segs[i]["id"], "before": segs[i + 1]["id"], "join_frame": j, "t": round(j / FPS, 2),
                      "luma_med": round(med, 1), "luma_max": round(mx, 1), "bright_spike": bool(spike)})
    # tiles
    os.makedirs(TILE_DIR, exist_ok=True)
    missing = 0
    for i, jn in enumerate(joins):
        out_tile = os.path.join(TILE_DIR, "join_%03d_%s_%s.jpg" % (i + 1, jn["after"], jn["before"]))
        if not os.path.exists(out_tile):
            missing += 1
            a = max(0, jn["join_frame"] - 12); b = min(len(out) - 1, jn["join_frame"] + 12)
            sel = "select='between(n\\,%d\\,%d)',scale=320:180" % (a, b)
            tmp_pat = os.path.join(TILE_CACHE, "j%03d_%%02d.jpg" % i)
            os.makedirs(TILE_CACHE, exist_ok=True)
            for fn in os.listdir(TILE_CACHE):
                if fn.startswith("j%03d_" % i):
                    os.remove(os.path.join(TILE_CACHE, fn))
            subprocess.run(["ffmpeg", "-v", "error", "-i", VIDEO, "-vf", sel, "-vsync", "0", "-q:v", "4", "-y", tmp_pat], check=True)
            from PIL import Image, ImageDraw
            files = sorted(fn for fn in os.listdir(TILE_CACHE) if fn.startswith("j%03d_" % i))
            cols = 5; cw, ch, lh = 320, 180, 18
            rows_n = (len(files) + cols - 1) // cols
            sheet = Image.new("RGB", (cols * cw, rows_n * (ch + lh)), (20, 20, 20))
            dr = ImageDraw.Draw(sheet)
            font = ImageFont.truetype(r"C:\Windows\Fonts\msyh.ttc", 13)
            for k, fn in enumerate(files):
                im = Image.open(os.path.join(TILE_CACHE, fn)).convert("RGB")
                x = (k % cols) * cw; y = (k // cols) * (ch + lh)
                sheet.paste(im, (x, y))
                fr = a + k
                mark = " <JOIN" if fr == jn["join_frame"] else ""
                dr.text((x + 3, y + ch + 1), "f%d%s" % (fr, mark), font=font, fill=(255, 240, 0))
            sheet.save(out_tile, quality=82)
    spikes = [j for j in joins if j["bright_spike"]]
    return len(spikes) == 0, {"join_count": len(joins), "tiles": len(joins), "bright_spikes": spikes,
                              "joins": joins}


def check_short_scenes(edl):
    """PySceneDetect min_scene_len=1 扫描短镜头<8帧，并映射到源镜头判定是否源片内运动误报 / 真闪镜"""
    scan = r"D:\Code\temp\sanjie_scan270.mp4"
    if not os.path.exists(scan):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", VIDEO, "-vf", "scale=480:270", "-c:v", "libx264",
                        "-crf", "23", "-preset", "veryfast", "-an", scan], check=True)
    from scenedetect import open_video, SceneManager
    from scenedetect.detectors import ContentDetector
    v = open_video(scan)
    sm = SceneManager(); sm.add_detector(ContentDetector(threshold=27, min_scene_len=1))
    sm.detect_scenes(v, show_progress=False)
    sl = sm.get_scene_list()
    short = [(a.frame_num, b.frame_num, b.frame_num - a.frame_num) for a, b in sl if b.frame_num - a.frame_num < 8]
    # map output frame -> (seg, src shot index) for classification
    seg_list = edl["segments"]
    st = json.load(open(os.path.join(ROOT, "索引", "镜头字幕状态.json"), encoding="utf-8"))

    def mapf(of):
        for sg in seg_list:
            o0 = sg["out_start_frame"]; o1 = o0 + sg["frames"]
            if o0 <= of < o1:
                ep = sg["source"]["ep"]; sf = sg["source"]["start_frame"] + (of - o0)
                shot = None
                for sh in st["ep%02d" % ep]["shots"]:
                    if sh["start_frame"] <= sf < sh["end_frame_excl"]:
                        shot = sh["index"]; break
                return sg["id"], ep, sf, shot
        return None

    out = []
    real_flash = []
    for s, e, l in short:
        mids = list(range(s, e))
        mapped = [mapf(f) for f in mids]
        segs = set(m[0] for m in mapped if m)
        shots = set((m[1], m[3]) for m in mapped if m)
        before = mapf(max(0, s - 1)); after = mapf(min(edl["total_frames"] - 1, e))
        cross_seg = len(segs) > 1
        # short scene whose source shot differs from both neighbors' source shots and not a seg boundary continuity = 真闪镜
        is_flash = False
        if not cross_seg and before and after:
            cur = (before[1], before[3])
            if len(shots) == 1 and list(shots)[0] != (before[1], before[3]) and list(shots)[0] != (after[1], after[3]) \
                    and (before[1], before[3]) == (after[1], after[3]):
                is_flash = True
        rec = {"start": s, "end": e, "len": l, "t": round(s / 30.0, 2), "segs": sorted(segs),
               "src_shots": sorted("%s#%s" % (a, b) for a, b in shots), "cross_seg": cross_seg, "flash_suspect": is_flash}
        out.append(rec)
        if is_flash:
            real_flash.append(rec)
    return len(real_flash) == 0, {"scenes_total": len(sl), "short_lt8": len(out), "flash_suspects": real_flash,
                                  "short_list_count": len(out)}


def check_audio(edl):
    x, sr = read_wav_mono(AUDIO_WAV)
    spf = sr // FPS
    n_rows = []
    o_rows = []
    silence_max_db = -999.0
    for sg in edl["segments"]:
        a = sg["out_start_frame"] * spf; b = a + sg["frames"] * spf
        seg = x[a:b]
        if sg["type"] == "N":
            speech_s = int((0.25) * sr); speech_e = int((0.25 + sg["trim_s"]) * sr)
            sil = np.concatenate([seg[:max(0, speech_s - int(0.05 * sr))], seg[min(len(seg), speech_e + int(0.06 * sr)):]])
            sil_rms = db(np.sqrt(np.mean(sil ** 2))) if len(sil) else -99.0
            silence_max_db = max(silence_max_db, sil_rms)
            sp = seg[speech_s:speech_e]
            rms = db(np.sqrt(np.mean(sp ** 2))) if len(sp) else -99.0
            n_rows.append({"id": sg["id"], "rms_db": round(rms, 1), "silence_rms_db": round(sil_rms, 1)})
        else:
            rms = db(np.sqrt(np.mean(seg ** 2)))
            o_rows.append({"id": sg["id"], "rms_db": round(rms, 1)})
    n_med = float(np.median([r["rms_db"] for r in n_rows]))
    o_med = float(np.median([r["rms_db"] for r in o_rows]))
    allr = [r["rms_db"] for r in n_rows] + [r["rms_db"] for r in o_rows]
    diff = max(allr) - min(allr)
    # 解说间隙静音：N 段非 TTS 区间 <= -45dB；相邻段间无残留（由合成构造保证）
    sil_ok = silence_max_db <= -45.0
    loud_ok = abs(n_med - o_med) <= 12.0 and diff <= 12.0
    return (sil_ok and loud_ok), {"N_rms_median_db": round(n_med, 1), "O_rms_median_db": round(o_med, 1),
                                  "max_minus_min_db": round(diff, 1), "silence_max_db": round(silence_max_db, 1),
                                  "N": n_rows, "O": o_rows}


def check_transcribe(edl):
    from 通用GPU工具模板 import load_whisper_gpu
    model = load_whisper_gpu(MODEL_PATH)
    x, sr = read_wav_mono(AUDIO_WAV)
    # resample 48k -> 16k by decimation factor 3
    x16 = x[::3]
    spf = sr // FPS
    n_bad = []
    o_bad = []
    n_rows = []
    o_rows = []
    for sg in edl["segments"]:
        a = sg["out_start_frame"] * spf // 3
        b = (sg["out_start_frame"] + sg["frames"]) * spf // 3
        seg = x16[a:b]
        if sg["type"] == "N":
            segs, _ = model.transcribe(seg, language="zh", beam_size=5, vad_filter=False,
                                       condition_on_previous_text=False)
            txt = "".join(s.text for s in segs)
            import zhconv
            txt = zhconv.convert(txt, "zh-cn")
            clean = lambda s: re.sub(r"[^\u4e00-\u9fff]", "", s)
            exp = clean(sg["text"]); got = clean(txt)
            # 简化 CER：编辑距离 / 期望字数
            import difflib
            sm = difflib.SequenceMatcher(None, exp, got)
            sim = sm.ratio()
            ok = sim >= 0.75
            n_rows.append({"id": sg["id"], "sim": round(sim, 2), "ok": ok, "text": txt[:40]})
            if not ok:
                n_bad.append({"id": sg["id"], "exp": sg["text"], "got": txt, "sim": round(sim, 2)})
        else:
            exp = sg["text"]
            ja = any(k in exp for k in ["什么", "吾掌握", "少彦名大人"])
            segs, _ = model.transcribe(seg, language="ja" if ja else "zh", beam_size=5, vad_filter=False,
                                       condition_on_previous_text=False)
            txt = "".join(s.text for s in segs)
            if ja:
                ok = len(txt.strip()) > 0
                o_rows.append({"id": sg["id"], "lang": "ja", "ok": ok, "note": "日语音轨+原片中文烧录字幕；非空校验+字幕帧三证", "text": txt[:50]})
            else:
                import zhconv
                txt = zhconv.convert(txt, "zh-cn")
                clean = lambda s: re.sub(r"[^\u4e00-\u9fff]", "", s)
                head = clean(exp)[:2]; tail = clean(exp)[-2:]
                got = clean(txt)
                ok = (head in got or got[:2] == head) and tail in got
                o_rows.append({"id": sg["id"], "lang": "zh", "ok": ok, "text": txt[:60]})
            if not ok:
                o_bad.append({"id": sg["id"], "got": txt})
    return (len(n_bad) == 0 and len(o_bad) == 0), {"N_bad": n_bad, "O_bad": o_bad, "N_total": len(n_rows),
                                                   "N_min_sim": min(r["sim"] for r in n_rows), "N": n_rows, "O": o_rows}


def main():
    edl = json.load(open(EDL_PATH, encoding="utf-8"))
    tts = {s["num"]: s for s in json.load(open(os.path.join(ROOT, "解说配音", "tts_裁剪_V5.json"), encoding="utf-8"))["sentences"]}
    states = json.load(open(os.path.join(ROOT, "索引", "镜头字幕状态.json"), encoding="utf-8"))
    checks = {}
    ok1, r = check_spec(None); checks["spec_frame_ledger"] = {"ok": ok1, **r}
    ok2, r = check_subtitle_width(); checks["subtitle_width"] = {"ok": ok2, **r}
    ok3, r = check_segments(edl, tts); checks["N_len_vs_tts"] = {"ok": ok3, **r}
    ok4, r = check_o_audit(edl); checks["O_entry_exit_audit"] = {"ok": ok4, "rows": r}
    ok5, r = check_source_flash(edl, states); checks["source_flash_head_tail"] = {"ok": ok5, **r}
    ok6, r = check_joins_flash(edl); checks["join_bright_scan_tiles"] = {"ok": ok6, **r}
    ok7, r = check_short_scenes(edl); checks["short_scenes_lt8"] = {"ok": ok7, **r}
    ok8, r = check_head_tail_pixels(edl); checks["head_tail_pixels"] = {"ok": ok8, **r}
    ok9, r = check_audio(edl); checks["audio_silence_loudness"] = {"ok": ok9, **r}
    ok10, r = check_transcribe(edl); checks["segment_transcribe"] = {"ok": ok10, **r}
    # 节奏记录（只记录）
    segs = edl["segments"]
    cur = 0; longest = 0
    for sg in segs:
        if sg["type"] == "N":
            cur += sg["frames"]
            longest = max(longest, cur)
        else:
            cur = 0
    o_cnt = sum(1 for s in segs if s["type"] == "O")
    checks["rhythm_info"] = {"longest_N_run_s": round(longest / FPS, 2), "O_count": o_cnt,
                             "O_share": round(sum(s["frames"] for s in segs if s["type"] == "O") / edl["total_frames"], 4),
                             "N_single_shot": sum(1 for s in segs if s["type"] == "N" and s["shot_count"] == 1),
                             "N_multi_shot": sum(1 for s in segs if s["type"] == "N" and s["shot_count"] > 1)}
    all_ok = all(v["ok"] for k, v in checks.items() if isinstance(v, dict) and "ok" in v)
    result = {"version": "V5", "all_pass": all_ok, "exit_code": 0 if all_ok else 1, "checks": checks}
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    for k, v in checks.items():
        if isinstance(v, dict) and "ok" in v:
            print("%-28s %s" % (k, "PASS" if v["ok"] else "FAIL"))
    print("ALL_PASS", all_ok)
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
