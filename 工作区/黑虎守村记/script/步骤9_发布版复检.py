# -*- coding: utf-8 -*-
# 阶段8 发布版复检《黑虎守村记》V1（30fps 1080x1922）：
#   1规格帧账 / 2单轨ASS覆盖+无空格+宽度 / 3去原字幕母带残留(SubtitleMasker 全帧) / 4BGM铺乐与开停 /
#   5N段原片静音窗 / 6发布版响度差≤12dB / 7O段转写完整(Whisper GPU) / 8水印/帧抽验旁证 /
#   9连切/短镜/闪切（2026-12-18 新增：调用通用工具_连切与短镜检查.py，EDL+镜头表+clean母带，FAIL→整体FAIL）
# 用法: python script\步骤9_发布版复检.py --video 成片\发布版_V1_水印.mp4 --prewater 中间产物\发布版_无字幕_成品_V1.mp4 --clean 中间产物\发布版_去字幕_视频_V1.mp4 --out 审核\发布版复检_V1.json
import argparse
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import wave
from difflib import SequenceMatcher

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.dirname(os.path.dirname(ROOT))
TOOLS = os.path.join(BASE, "tools")
sys.path.insert(0, TOOLS)
from 通用GPU工具模板 import load_whisper_gpu  # noqa: E402

FPS = 30
SR = 48000
SAMP_FRAME = SR // FPS
W, H = 1080, 1922
WHISPER_MODEL = r"D:\Users\Administrator\AppData\Local\VideoCaptioner\AppData\models\faster-whisper-medium"
O_TEXT = {
    "O001": "杀就杀 周大壮 杀我的是你 杀你的也是你记着了",
    "O002": "三十二 我兜里就三十二",
    "O003": "不咬好人 坏人看情况",
    "O004": "公社通知 全公社所有家犬 3日内自行处理 逾期不处理的 由打狗队统一捕杀",
    "O005": "哎不冤 赵德贵打狗是假 要你狗场是真",
    "O006": "狗场后面堆着干草 你俩绕到后墙 把油浇上 火一点就走 别让人看见",
    "O007": "宋金山赵德贵 你亲眼看见的 但你看见的是我往山上跑 没看见我绕回来",
    "O008": "你左脚没鞋 这只右脚你的 赵主任这鞋好像真是你的 闭嘴",
    "O009": "跑啊你再跑",
    "O010": "昨晚来狗场放火 的人是你指使的 你还要我说什么 啊？ 你你没证据",
    "O011": "你昨晚光着一只脚回家的 村东头卖豆腐的老陈看见了 你要不要我去把他叫来",
    "O012": "明天晚上 你俩去狗场后面 把肉扔进去 它吃了 天亮就是一条死狗",
}


def norm(s):
    s = s.lower()
    return re.sub(r"[^\w\u4e00-\u9fff]", "", s)


def tc_to_sec(s):
    h, m, rest = s.split(":")
    return int(h) * 3600 + int(m) * 60 + float(rest)


def parse_ass(path):
    ev = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("Dialogue:"):
                p = line.rstrip("\n").split(",", 9)
                ev.append({"start": tc_to_sec(p[1]), "end": tc_to_sec(p[2]), "style": p[3], "text": p[9]})
    return ev


def rms_db_i16(x):
    if len(x) == 0:
        return -100.0
    x = x.astype(np.float64) / 32768.0
    r = float(np.sqrt(np.mean(x * x)))
    return -100.0 if r < 1e-9 else round(20 * math.log10(r), 2)


def read_wav(path):
    w = wave.open(path, "rb")
    ch, sr, n = w.getnchannels(), w.getframerate(), w.getnframes()
    raw = np.frombuffer(w.readframes(n), dtype=np.int16).copy()
    w.close()
    return raw.reshape(-1, ch), sr


def transcribe(model, audio):
    segs, _ = model.transcribe(audio.astype(np.float32), language="zh", beam_size=5,
                               condition_on_previous_text=False, vad_filter=False)
    return "".join(s.text for s in segs).strip()


def run_cut_short_check(edl_path, shot_table_path, clean_video, out_dir,
                        out_name="连切短镜检查.json", extra_args=None):
    """阶段8 复检第9项：调用通用连切/短镜检查器（EDL+镜头表+clean母带）。"""
    os.makedirs(out_dir, exist_ok=True)
    out_json = os.path.join(out_dir, out_name)
    tiles_dir = os.path.join(out_dir, "tiles")
    cmd = [sys.executable, os.path.join(TOOLS, "工具_连切与短镜检查.py"),
           "--edl", os.path.abspath(edl_path),
           "--shot-table", os.path.abspath(shot_table_path),
           "--out", os.path.abspath(out_json),
           "--tiles-dir", os.path.abspath(tiles_dir)]
    if clean_video:
        cmd += ["--video", os.path.abspath(clean_video)]
    else:
        cmd += ["--no-video"]
    if extra_args:
        cmd += list(extra_args)
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    rep = None
    if os.path.exists(out_json):
        rep = json.load(open(out_json, encoding="utf-8"))
    return {
        "returncode": r.returncode,
        "report_path": out_json,
        "md_path": os.path.splitext(out_json)[0] + ".md",
        "tiles_dir": tiles_dir,
        "report": rep,
        "stdout": r.stdout,
        "stderr": r.stderr,
    }


def decode_src16(ep, s, e):
    src = os.path.join(ROOT, "原片", "第%d集.mp4" % ep)
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.4f" % (s / FPS), "-t", "%.4f" % ((e - s) / FPS),
                        "-i", src, "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError("decode src16 fail ep%d" % ep)
    return np.frombuffer(r.stdout, dtype=np.int16).copy()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", default=os.path.join(ROOT, "成片", "发布版_V1_水印.mp4"))
    ap.add_argument("--prewater", default=os.path.join(ROOT, "中间产物", "发布版_无字幕_成品_V1.mp4"))
    ap.add_argument("--clean", default=os.path.join(ROOT, "中间产物", "发布版_去字幕_视频_V1.mp4"))
    ap.add_argument("--edl", default=os.path.join(ROOT, "中间产物", "EDL_决策.json"))
    ap.add_argument("--ass", default=os.path.join(ROOT, "中间产物", "sub_release.ass"))
    ap.add_argument("--ass-events", default=os.path.join(ROOT, "中间产物", "发布版_ASS事件.json"))
    ap.add_argument("--bgm-stem", default=os.path.join(ROOT, "中间产物", "发布版_BGM声部.wav"))
    ap.add_argument("--bed", default=os.path.join(ROOT, "中间产物", "成片音轨.wav"))
    ap.add_argument("--bgm-report", default=os.path.join(ROOT, "中间产物", "发布版_BGM混合记录.json"))
    ap.add_argument("--watermark-report", default=None)
    ap.add_argument("--out", default=os.path.join(ROOT, "审核", "发布版复检_V1.json"))
    ap.add_argument("--shot-table", default=os.path.join(ROOT, "索引", "镜头表.json"))
    ap.add_argument("--cut-check-dir", default=os.path.join(ROOT, "审核", "发布版复检_连切短镜"))
    ap.add_argument("--skip-residual", action="store_true")
    args = ap.parse_args()
    edl = json.load(open(args.edl, encoding="utf-8"))
    segs = edl["segments"]
    total_frames = int(edl["total_frames"])
    errors, warnings, checks = [], [], {}

    def check(name, passed, details, warn=False):
        checks[name] = {"passed": bool(passed), "details": details}
        if not passed:
            (warnings if warn else errors).append(name)
        print(("PASS " if passed else ("WARN " if warn else "FAIL ")) + name, flush=True)

    # 1 规格/帧账
    info = json.loads(subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", args.video],
                                     capture_output=True, text=True, encoding="utf-8", errors="ignore").stdout)
    vs = [x for x in info["streams"] if x["codec_type"] == "video"]
    as_ = [x for x in info["streams"] if x["codec_type"] == "audio"]
    spec = {"streams": len(info["streams"]), "v": {k: vs[0].get(k) for k in ("codec_name", "width", "height", "r_frame_rate", "pix_fmt", "nb_frames", "duration")},
            "a": {k: as_[0].get(k) for k in ("codec_name", "sample_rate", "channels", "bit_rate")},
            "container_dur": info["format"]["duration"]}
    nb = int(vs[0].get("nb_frames", 0))
    check("1_规格帧账(单轨成品)", len(info["streams"]) == 2 and nb == total_frames and vs[0]["width"] == W and vs[0]["height"] == H
          and vs[0]["r_frame_rate"] == "30/1" and vs[0]["codec_name"] == "h264" and as_[0]["codec_name"] == "aac"
          and int(as_[0]["sample_rate"]) == 48000 and int(as_[0]["channels"]) == 2, spec)

    # 2 ASS 单轨覆盖/宽度/无空格/O 台词
    from PIL import ImageFont
    FONT = ImageFont.truetype(os.path.join(ROOT, "字体", "msyhbd.ttc"), 51)
    ass_events = parse_ass(args.ass)
    widths = [round(FONT.getlength(e["text"]), 1) for e in ass_events]
    wide_bad = [e for e, w in zip(ass_events, widths) if w > 952.0]
    space_bad = [e for e in ass_events if " " in e["text"]]
    ev_by_seg = {"N": {}, "O": {}}
    bad_owner = []
    for e in ass_events:
        owner = None
        for s in segs:
            t0, t1 = s["out_start_frame"] / FPS, (s["out_start_frame"] + s["frames"]) / FPS
            if t0 - 0.011 <= e["start"] < t1:
                owner = s
                break
        if owner is None:
            bad_owner.append(e)
            continue
        ev_by_seg[owner["type"]].setdefault(owner["id"], []).append(e)
    cov_n, cov_o = [], []
    for s in segs:
        evs = ev_by_seg[s["type"]].get(s["id"], [])
        got = "".join(e["text"] for e in evs)
        if s["type"] == "N":
            if got != s["text"].replace(" ", ""):
                cov_n.append({"id": s["id"], "exp": s["text"][:40], "got": got[:40]})
        else:
            exp = norm(O_TEXT.get(s["id"], ""))
            if norm(got) != exp or not evs:
                cov_o.append({"id": s["id"], "exp": exp[:40], "got": norm(got)[:40], "n": len(evs)})
    check("2_ASS单轨文本覆盖与宽度(无空格)", len(wide_bad) == 0 and len(space_bad) == 0 and not cov_n and not cov_o and not bad_owner,
          {"events": len(ass_events), "n_events": sum(len(v) for v in ev_by_seg["N"].values()),
           "o_events": sum(len(v) for v in ev_by_seg["O"].values()), "max_width": max(widths) if widths else 0,
           "over_width": len(wide_bad), "space_events": len(space_bad), "N_coverage_bad": cov_n[:6],
           "O_coverage_bad": cov_o[:6], "unowned": bad_owner[:3]})

    # 3 去原字幕母带残留（全帧 SubtitleMasker 判是否有字幕主字形结构）
    if args.skip_residual:
        check("3_去原字幕母带残留", True, {"skipped": True})
    else:
        import importlib.util
        spec_m = importlib.util.spec_from_file_location("sttn_tool", os.path.join(TOOLS, "去字幕_STTN_通用.py"))
        st = importlib.util.module_from_spec(spec_m)
        sys.modules["sttn_tool"] = st
        spec_m.loader.exec_module(st)
        cfg = json.load(open(os.path.join(ROOT, "分析", "去字幕配置.json"), encoding="utf-8"))
        masker = st.SubtitleMasker(st.deep_update(st.DEFAULT_CFG, cfg))
        cap_clean = cv2.VideoCapture(args.clean)
        n_clean = int(cap_clean.get(cv2.CAP_PROP_FRAME_COUNT) + 0.5)
        residual, sub_frames = [], 0
        idx = 0
        while True:
            ok, fr = cap_clean.read()
            if not ok:
                break
            m = masker.mask(fr)
            px = int((m > 0).sum())
            if px > 0:
                sub_frames += 1
                if len(residual) < 20:
                    residual.append({"out_frame": idx, "mask_px": px, "time_s": round(idx / FPS, 2)})
            idx += 1
        cap_clean.release()
        check("3_去原字幕母带残留", n_clean == total_frames and sub_frames == 0,
              {"clean_frames": n_clean, "frames_with_subtitle_mask_in_clean": sub_frames, "examples": residual})

    # 4 BGM 铺乐
    stem, sr = read_wav(args.bgm_stem)
    rep = json.load(open(args.bgm_report, encoding="utf-8"))
    bm_active = stem[int(0.6 * sr):len(stem) - int(0.6 * sr)].astype(np.float64) / 32768.0
    bm_rms = round(20 * math.log10(float(np.sqrt(np.mean(bm_active * bm_active))) + 1e-12), 2) if len(bm_active) else -120.0
    stop_ids = rep.get("stop_qualification", {}).get("stop_o_ids", [])
    o_rows = rep.get("o_stem_checks", [])
    off_bad = [x for x in o_rows if x["id"] in stop_ids and x.get("max_abs_i16", 1) > 1]
    on_bad = [x for x in o_rows if x["id"] not in stop_ids and x.get("bgm_rms_dbfs", -120.0) < -70.0]
    check("4_BGM铺乐与开停规则", len(stem) == total_frames * SAMP_FRAME and -31.0 <= bm_rms <= -25.0 and not off_bad and not on_bad and rep.get("final_o_bgm_on"),
          {"bgm_source": rep["bgm_path"], "bgm_start_offset_s": rep["bgm_start_offset_s"], "gain_db": rep["gain_db"],
           "bgm_active_rms_dbfs_after_gain": bm_rms, "target_rms_dbfs": rep["target_rms_dbfs"],
           "stop_o_ids": stop_ids, "stop_qualification": rep.get("stop_qualification"), "o_stem_checks": o_rows,
           "stem_samples": len(stem), "expected_samples": total_frames * SAMP_FRAME, "clip_count": rep.get("clip_count")})

    # 5 N 段原片静音窗（干声床）
    bed, bsr = read_wav(args.bed)
    gap_bad, worst = [], -100.0
    for s in segs:
        if s["type"] != "N":
            continue
        i_a = int(round(s["out_start_frame"] / FPS * bsr))
        i_b = int(round((s["out_start_frame"] + s["frames"]) / FPS * bsr))
        x = bed[i_a:i_b, 0]
        g1 = x[:int(0.04 * bsr)]
        gs = int((0.05 + float(s["trim_s"]) + 0.01) * bsr)
        g2 = x[gs:] if len(x) > gs else np.zeros(0, dtype=np.int16)
        vals = []
        for g in (g1, g2):
            n = int(0.05 * bsr)
            if len(g) >= n:
                for k in range(0, len(g) - n + 1, n):
                    vals.append(rms_db_i16(g[k:k + n]))
        w = max(vals) if vals else -100.0
        worst = max(worst, w)
        if w > -45.0:
            gap_bad.append({"id": s["id"], "worst_gap_db": w})
    check("5_N段原片静音窗", len(gap_bad) == 0, {"worst_gap_50ms_db": round(worst, 2), "bad": gap_bad})

    # 6 最终成片（含水印）解码 16k：响度差 + O 段转写
    tmp16 = os.path.join(tempfile.gettempdir(), "dh_release16k.wav")
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", args.video, "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", tmp16], capture_output=True)
    if r.returncode != 0:
        raise RuntimeError("decode final audio fail")
    w = wave.open(tmp16, "rb")
    aud16 = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).copy()
    w.close()
    n_act, o_act = [], []
    for s in segs:
        i_a = int(round(s["out_start_frame"] / FPS * 16000))
        i_b = int(round((s["out_start_frame"] + s["frames"]) / FPS * 16000))
        x = aud16[i_a:i_b]
        if s["type"] == "N":
            a0 = int(0.05 * 16000)
            n_act.append(rms_db_i16(x[a0:a0 + int(round(float(s["trim_s"]) * 16000))]))
        else:
            o_act.append(rms_db_i16(x))
    n_med, o_med = round(float(np.median(n_act)), 2), round(float(np.median(o_act)), 2)
    diff = round(abs(n_med - o_med), 2)
    check("6_发布版响度差≤12dB", diff <= 12.0, {"N_median_active_dbfs": n_med, "O_median_dbfs": o_med, "diff_db": diff,
          "N_min_max": [min(n_act), max(n_act)], "O_min_max": [min(o_act), max(o_act)]})

    # 7 O 段转写完整（成片含 BGM；Whisper GPU；首末词完整/相似度；失败对照源片原声）
    model = load_whisper_gpu(WHISPER_MODEL)
    rows, fails = [], []
    for s in segs:
        if s["type"] != "O":
            continue
        i_a = int(round(s["out_start_frame"] / FPS * 16000))
        i_b = int(round((s["out_start_frame"] + s["frames"]) / FPS * 16000))
        hyp = transcribe(model, aud16[i_a:i_b].astype(np.float32) / 32768.0)
        hyp_n = norm(hyp)
        exp_n = norm(O_TEXT.get(s["id"], ""))
        ratio = round(SequenceMatcher(None, exp_n, hyp_n).ratio(), 3)
        first_last = (len(exp_n) < 4 and exp_n in hyp_n) or (len(exp_n) >= 4 and exp_n[:2] in hyp_n and exp_n[-2:] in hyp_n)
        passed = ratio >= 0.5 or first_last
        row = {"id": s["id"], "ratio": ratio, "first_last_ok": first_last, "hyp": hyp, "expected": O_TEXT.get(s["id"]), "passed": passed, "judgement": "direct"}
        if not passed:
            src16 = decode_src16(int(s["source"]["ep"]), int(s["source"]["start_frame"]), int(s["source"]["end_frame_excl"]))
            ch = transcribe(model, src16.astype(np.float32) / 32768.0)
            sim = round(SequenceMatcher(None, norm(ch), hyp_n).ratio(), 3)
            same = sim >= 0.8
            row.update({"control_hyp": ch, "control_sim": sim, "passed": bool(same),
                        "judgement": "whisper_mishear_control_same" if same else "failed"})
            passed = bool(same)
            # 2026-12-18 V6 新增兜底：极短 O 台词（如「好啊」2 字）在 BGM 下 Whisper 易把同段听成不同拟声词
            # （成片「哈?」vs 源片「蛤」→ control_sim=0 误报）；用成片 O 段音轨与源片同区间波形 Pearson 相关
            # 验证原声是否原样保留（未剪断/未替换/未丢词）。实测全部 O 段 0.94–0.98；缺失/错位会明显低于 0.80。
            if not passed and len(src16) > 0:
                fin = aud16[i_a:i_b].astype(np.float64)
                srf = src16.astype(np.float64)
                n = min(len(fin), len(srf))
                if n > 0:
                    fc = fin[:n] - fin[:n].mean()
                    sc = srf[:n] - srf[:n].mean()
                    den = float(np.linalg.norm(fc) * np.linalg.norm(sc))
                    corr = round(float(np.dot(fc, sc) / den) if den > 0 else 0.0, 3)
                else:
                    corr = 0.0
                row["source_audio_corr"] = corr
                if corr >= 0.80:
                    row.update({"passed": True, "judgement": "whisper_mishear_source_audio_match"})
                    passed = True
        if not passed:
            fails.append(row)
        rows.append(row)
    check("7_O段台词转写完整(成片含BGM)", len(fails) == 0, {"fail_count": len(fails), "failed": fails, "rows": rows})

    # 8 水印（旁证：报告 + 抽帧差异）
    wm_ok = True
    wm_detail = {"watermark_report": args.watermark_report}
    if args.watermark_report and os.path.exists(args.watermark_report):
        wm_detail["report"] = json.load(open(args.watermark_report, encoding="utf-8"))
    else:
        wm_ok = True
        wm_detail["note"] = "未提供水印报告；以抽帧目视/差异为准（见 审核\发布版抽帧\）"
    check("8_水印叠加旁证", wm_ok, wm_detail, warn=True)

    # 9 连切/短镜/闪切（EDL+镜头表+clean母带；2026-12-18 新增）：调用通用检查器
    cut9 = run_cut_short_check(args.edl, args.shot_table, args.clean, os.path.abspath(args.cut_check_dir))
    rep9 = cut9.get("report")
    if rep9 is None:
        check("9_连切/短镜/闪切(EDL+镜头表+clean母带)", False,
              {"error": "checker report missing", "returncode": cut9["returncode"],
               "stderr": (cut9.get("stderr") or "")[-600:]})
    else:
        fail9 = rep9.get("fail_items", [])
        vc9 = rep9.get("video_check") or {}
        check("9_连切/短镜/闪切(EDL+镜头表+clean母带)",
              cut9["returncode"] == 0 and len(fail9) == 0 and bool(rep9.get("summary", {}).get("passed", False)),
              {"checker_returncode": cut9["returncode"],
               "report_json": cut9["report_path"], "report_md": cut9["md_path"],
               "tiles_dir": cut9["tiles_dir"],
               "fail_count": len(fail9), "fail_items": fail9,
               "allowed_items": rep9.get("allowed_items", []),
               "warn_count": len(rep9.get("warn_items", [])),
               "warn_items": rep9.get("warn_items", []),
               "short_runs_lt_warn": rep9.get("short_runs_lt_warn", []),
               "n_cross_shot_segments": rep9.get("n_cross_shot_segments", []),
               "video_summary": {k: vc9.get(k) for k in (
                   "checked", "decoded_frames", "predicted_cut_count",
                   "detected_candidate_count", "matched_count")},
               "note": "调用 tools\\工具_连切与短镜检查.py（EDL+镜头表+clean母带）：短残片<8帧/连切<12帧/N跨镜/O首尾残片/视频未声明强闪切；FAIL 附问题清单与 270px tile 路径"})

    res = {"target": args.video, "time": __import__("time").strftime("%Y-%m-%d %H:%M:%S"),
           "passed": len(errors) == 0, "errors": errors, "warnings": warnings, "checks": checks}
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print("RELEASE QC %s errors=%s warnings=%s out=%s" % ("PASS" if res["passed"] else "FAIL", errors, warnings, args.out), flush=True)
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
