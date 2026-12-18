# -*- coding: utf-8 -*-
"""
工具_去字幕一键.py —— 短剧发布版去原片字幕一键流水线（2026-12-18，固化《我靠囤货救全家》V5 实战）
==============================================================================================
用法（在仓库根目录执行；路径相对 cwd 或仓库根）：
  python tools\\工具_去字幕一键.py --drama-dir 工作区\\<剧名> --step all
  python tools\\工具_去字幕一键.py --drama-dir 工作区\\<剧名> --step calibrate
  python tools\\工具_去字幕一键.py --drama-dir 工作区\\<剧名> --step sample [--sample-out-dir 独立目录] [--extra-sample 13:930,13:950]
  python tools\\工具_去字幕一键.py --drama-dir 工作区\\<剧名> --step run [--out 中间产物\\发布版_去字幕_视频_V1.mp4]
  python tools\\工具_去字幕一键.py --drama-dir 工作区\\<剧名> --step qa [--clean 中间产物\\发布版_去字幕_视频_V5.mp4]
  python tools\\工具_去字幕一键.py --drama-dir 工作区\\<剧名> --step patch [--clean ...] [--out ...] [--dry-run]
  python tools\\工具_去字幕一键.py --drama-dir 工作区\\<剧名> --step suggest [--top 6]
  python tools\\工具_去字幕一键.py --selftest

流水线（每步可独立重入；母带版本化不覆盖旧母带；CUDA/NVENC 强制，不回退）：
  calibrate : 复用 分析\\去字幕配置.json；不存在/缺关键参数时调用 tools\\字幕带标定.py 自动样本标定（fps 从 EDL/原片自动取，
              不硬编码；写 分析\\去字幕配置.json + 字幕带标定_preview.jpg），打印白芯带/建议值。
  sample    : 自动按「字幕带亮度高、白/低饱和像素占比高（疑似白衣/白底/亮景）」从 EDL 各段字幕活跃帧排序挑
              hard_sample.count(默认16, 12–20 可配) 个最高风险帧（每段最多 max_per_seg）+ 支持 --extra-sample；
              用稳健掩码跑 STTN 出 源/掩码/去字 对比图（独立版本化目录，manifest json）。
  run       : 复用 去字幕_STTN_通用.py 的切块/进度/NVENC 口径，用 去字幕_稳健掩码.RobustMasker 从原片按 EDL 整片去字幕；
              输出 中间产物\\发布版_去字幕_视频_V{N}.mp4（已存在自动取下一个版本；显式 --out 已存在需 --force）。
  qa        : 独立验收（tools\\去字幕_独立验收.py）：原片 vs 母带独立差异残字检测 + GPU RapidOCR（显式 CUDA provider 自检）
              抽帧扫字幕带逐条分类 + 全段字幕带抽检拼页 → 审核\\发布版抽检\\<母带名>_qa.json/.md + 字幕带抽检_<母带名>\\page_*.jpg。
  patch     : 自动二遍残字修补：按独立残字判据定位残字像素 → STTN-det 宽掩码再 inpaint（整段连续残字帧+上下文同块处理）
              → 拼回母带输出新版本；--dry-run 只看清单不写文件。
  suggest   : 换镜建议（不改 EDL）：对字幕带高亮/白衣高风险 N 段，用 索引\\镜头表.json + 索引\\镜头字幕状态.json 列同长度、
              无 bright、未与同 EDL 其他段重叠、单镜连续、低亮度的候选源镜（集+帧范围）。

配置：tools\\去字幕_STTN_通用_配置模板.json（旧字段向后兼容；新增 robust_mask / qa / hard_sample 三块，参考默认值来自囤货 V5）。
强制段 forced_rects 示例（填进 剧/分析/去字幕配置.json 的 robust_mask.forced_rects，或命令行 --forced-rect 5:7-11 临时追加）：
  "forced_rects": [{"ep": 5, "start_frame": 7, "end_frame_excl": 11, "note": "「爸」单字"}]
  说明：区间为源帧 [start_frame, end_frame_excl)；整段连续帧都做整行矩形掩码（避免 STTN 参考邻帧抄字）。
  先用 --step sample 或 qa 报告里的 forced 候选提示（基础掩码=0 但白芯/字形几何像字幕）确认后再填；自动发现默认只报告不自动套用
  （robust_mask.auto_forced_apply=true 才自动并入，宁保守、不乱掩人物白衬衫）。
"""
import argparse
import glob
import importlib.util
import json
import os
import re
import subprocess
import sys
import time

import cv2
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def _load_mod(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


rm_mod = _load_mod("subtitlerobust", os.path.join(HERE, "去字幕_稳健掩码.py"))
qa_mod = _load_mod("subtitleqa", os.path.join(HERE, "去字幕_独立验收.py"))
_st = _load_mod("sttn_tool_main", os.path.join(HERE, "去字幕_STTN_通用.py"))
import 剧配置 as jc  # noqa: E402
from GPU队列 import gpu_slot  # noqa: E402
TEMPLATE_PATH = os.path.join(HERE, "去字幕_STTN_通用_配置模板.json")
CALIB_TOOL = os.path.join(HERE, "字幕带标定.py")
MASTER_PREFIX = "发布版_去字幕_视频_V"


def src_path(ctx, cfg, ep):
    """按配置里的源命名模板定位真实文件（保留补零宽度；找不到就报错，不静默跳过该集）。"""
    return jc.resolve_source_path(ctx["source_dir"], cfg.get("source_pattern", "第{ep}集.mp4"), ep)
MASTER_RE = re.compile(r"^发布版_去字幕_视频_V(\d+)\.mp4$")


def imwrite_u(path, img, quality=94):
    rm_mod.imwrite_u(path, img, quality)


def resolve_dir(p, base=None):
    if os.path.isabs(p):
        return os.path.abspath(p)
    cand = os.path.abspath(os.path.join(os.getcwd(), p))
    if os.path.exists(cand):
        return cand
    cand2 = os.path.abspath(os.path.join(base or ROOT, p))
    return cand2


def load_base_cfg():
    """算法默认 + 通用模板（模板不含任何剧的像素标定；标定值只来自该剧 分析\\去字幕配置.json）。"""
    cfg = dict(_st.DEFAULT_CFG)
    if os.path.exists(TEMPLATE_PATH):
        try:
            tpl = json.load(open(TEMPLATE_PATH, encoding="utf-8"))
            for k, v in tpl.items():
                if str(k).startswith("_"):
                    continue
                if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                    merged = dict(cfg[k])
                    merged.update(v)
                    cfg[k] = merged
                else:
                    cfg[k] = v
        except Exception as ex:
            raise SystemExit("[去字幕] 通用模板读取失败 %s: %s" % (TEMPLATE_PATH, ex))
    return cfg


def load_cfg(drama_dir, config_path=None):
    cfg = load_base_cfg()
    cpath = config_path or os.path.join(drama_dir, "分析", "去字幕配置.json")
    drama_cfg = {}
    if os.path.exists(cpath):
        try:
            drama_cfg = json.load(open(cpath, encoding="utf-8"))
        except Exception as ex:
            raise SystemExit("配置 JSON 解析失败 %s: %s" % (cpath, ex))
    for k, v in drama_cfg.items():
        if str(k).startswith("_"):
            continue
        if isinstance(v, dict) and isinstance(cfg.get(k), dict):
            merged = dict(cfg[k])
            merged.update(v)
            cfg[k] = merged
        else:
            cfg[k] = v
    return cfg, cpath, bool(drama_cfg)


# 兼容旧名：现在检查的是「该剧标定配置」里的字幕带/几何键（模板不再提供）
REQUIRED_CFG_KEYS = list(_st.REQUIRED_CALIB_KEYS)


def missing_cfg_keys(cfg):
    return _st.missing_calib_keys(cfg)


def calibration_issues(cfg, cfg_path, profile):
    """返回该剧是否已完成可用标定的问题清单（空=已标定且规格与源一致）。"""
    issues = []
    if not cfg_path or not os.path.isfile(cfg_path):
        issues.append("缺该剧标定配置 %s" % cfg_path)
    miss = missing_cfg_keys(cfg)
    if miss:
        issues.append("配置缺标定键 %s" % ", ".join(miss[:8]))
    prof = profile or {}
    if prof.get("width") and cfg.get("width") and cfg.get("height"):
        if int(cfg["width"]) != int(prof["width"]) or int(cfg["height"]) != int(prof["height"]):
            issues.append("分辨率不符 cfg=%sx%s 源=%sx%s" % (
                cfg.get("width"), cfg.get("height"), prof.get("width"), prof.get("height")))
    if prof.get("fps") and cfg.get("fps"):
        if abs(float(cfg["fps"]) - float(prof["fps"])) > 0.02:
            issues.append("fps 不符 cfg=%s 源=%s" % (cfg.get("fps"), prof.get("fps")))
    return issues


def require_calibrated(ctx):
    issues = calibration_issues(ctx.get("cfg") or {}, ctx.get("config_path"), ctx.get("profile"))
    if issues:
        raise SystemExit(
            "[去字幕] 当前剧尚未完成可用标定（%s）。\n"
            "  先跑：python tools\\工具_去字幕一键.py --drama-dir 工作区\\<剧名> --step calibrate（或 --recalibrate）\n"
            "  说明：通用模板不再携带任何剧的像素标定值，不会自动套用别剧参数。"
            % "；".join(issues))


def detect_fps(edl_path, source_dir, pattern):
    """兼容旧调用：EDL > 原片探测；拿不到帧率明确报错（不再默认 25）。"""
    edl = None
    if edl_path and os.path.exists(edl_path):
        try:
            edl = json.load(open(edl_path, encoding="utf-8"))
        except Exception:
            edl = None
    src = _st._first_source(source_dir, pattern) if source_dir and os.path.isdir(source_dir) else None
    return jc.resolve_fps(edl=edl, video_path=src), ("EDL" if edl and edl.get("fps") else "原片探测")


def first_source_info(source_dir, pattern):
    files = sorted(glob.glob(os.path.join(source_dir, jc.pattern_glob(pattern))))
    if not files:
        return None, None, None, None
    cap = cv2.VideoCapture(files[0])
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    cap.release()
    return files[0], w, h, fps


# ------------------------------ steps ------------------------------
def step_calibrate(ctx, args):
    drama = ctx["drama_dir"]
    cfg_path = ctx["config_path"]
    prof = ctx.get("profile") or {}
    cfg, _, _ = load_cfg(drama, cfg_path)
    issues = calibration_issues(cfg, cfg_path, prof)
    need = bool(getattr(args, "recalibrate", False)) or bool(issues)
    if need:
        if issues:
            print("[calibrate] 需（重新）标定：%s" % "；".join(issues), flush=True)
        old_blocks = {}
        if os.path.isfile(cfg_path):
            try:
                old = json.load(open(cfg_path, encoding="utf-8"))
                for blk in ("robust_mask", "qa", "hard_sample"):
                    if isinstance(old.get(blk), dict):
                        old_blocks[blk] = old[blk]
            except Exception:
                pass
        src_dir = ctx["source_dir"]
        pattern = prof.get("source_pattern") or "第{ep}集.mp4"
        w, h, fps = prof.get("width"), prof.get("height"), prof.get("fps")
        if not (w and h and fps):
            first = _st._first_source(src_dir, pattern)
            if not first:
                raise SystemExit("[calibrate] 原片目录找不到匹配 %s 的视频: %s" % (pattern, src_dir))
            pr = jc.probe_video(first)
            w, h, fps = pr["width"], pr["height"], pr["fps"]
        out_dir = os.path.join(drama, "分析")
        os.makedirs(out_dir, exist_ok=True)
        cmd = [sys.executable, CALIB_TOOL, "--source", src_dir, "--pattern", pattern,
               "--out-dir", out_dir, "--out-config", cfg_path, "--template", TEMPLATE_PATH,
               "--width", str(w), "--height", str(h), "--fps", str(fps)]
        print("[calibrate] 自动标定：", " ".join(cmd), flush=True)
        r = subprocess.run(cmd, cwd=drama)
        if r.returncode != 0:
            raise SystemExit("[calibrate] 字幕带标定失败 rc=%d（详见上方输出；可调白芯阈值/region-frac 后重试）" % r.returncode)
        newcfg = json.load(open(cfg_path, encoding="utf-8"))
        newcfg["width"], newcfg["height"] = int(w), int(h)
        newcfg["fps"] = round(float(fps), 4)
        newcfg["source_pattern"] = pattern
        newcfg["_calibrated"] = True
        newcfg["_calibrated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        for blk, ob in old_blocks.items():
            cur = newcfg.get(blk) if isinstance(newcfg.get(blk), dict) else {}
            merged = dict(cur)
            merged.update({k: v for k, v in ob.items() if not str(k).startswith("_")})
            newcfg[blk] = merged
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump(newcfg, f, ensure_ascii=False, indent=2)
        cfg, _, _ = load_cfg(drama, cfg_path)
        _st.validate_calibrated(cfg, cfg_path)
        post_issues = calibration_issues(cfg, cfg_path, prof)
        if post_issues:
            raise SystemExit("[calibrate] 标定后仍存在问题：%s（检查 字幕带标定.py 产出与源规格）" % "；".join(post_issues))
        print("[calibrate] 配置已写出（fps=%s，源 %sx%s，pattern=%s）：%s" % (fps, w, h, pattern, cfg_path), flush=True)
    else:
        print("[calibrate] 复用已有标定配置（不修改）：%s" % cfg_path, flush=True)
    ctx["cfg"] = cfg
    # 打印摘要（复用路径只打印）
    calib_json = os.path.join(drama, "分析", "字幕带标定.json")
    measured = None
    if os.path.exists(calib_json):
        try:
            cj = json.load(open(calib_json, encoding="utf-8"))
            measured = cj.get("height_px", {}).get("median")
        except Exception:
            pass
    print("[calibrate] 帧率 fps=%s；分辨率 %sx%s；原字幕白芯带 band_y=%s..%s（字高参考 %s px）；"
          "行包围盒 row_y=%s..%s；模型窗口 window_y0=%s h=%s；白芯阈值 white_thresh=%s sat_max=%s；"
          "稳健掩码=%s（seed dark<%s/%sx%s, forced_rects=%d 段）；OCR 间隔=%s 帧" % (
              cfg.get("fps"), cfg.get("width"), cfg.get("height"), cfg.get("band_y0"), cfg.get("band_y1"),
              measured if measured is not None else "-", cfg.get("row_y0"), cfg.get("row_y1"),
              cfg.get("window_y0"), cfg.get("window_h"), cfg.get("white_thresh"), cfg.get("sat_max"),
              "开" if rm_mod.get_robust_cfg(cfg).get("enabled", True) else "关",
              rm_mod.get_robust_cfg(cfg).get("seed_dark_thresh"), rm_mod.get_robust_cfg(cfg).get("seed_near_dark_kernel"),
              rm_mod.get_robust_cfg(cfg).get("seed_near_dark_kernel"),
              len(rm_mod.normalize_forced_rects(cfg)), qa_mod.get_qa_cfg(cfg).get("ocr_interval")), flush=True)
    prev = os.path.join(drama, "分析", "字幕带标定_preview.jpg")
    print("[calibrate] 目检 preview（绿框应正好框住字幕行）：%s" % prev, flush=True)
    if rm_mod.get_robust_cfg(cfg).get("forced_rects"):
        for e in rm_mod.normalize_forced_rects(cfg):
            print("[calibrate] forced_rect ep%02d f%d–%d %s" % (e["ep"], e["start_frame"], e["end_frame_excl"], e["note"]), flush=True)
    return 0


def _risk_score(fr, cfg):
    y0 = max(0, int(cfg["row_y0"]) - 8)
    y1 = min(int(cfg["height"]), int(cfg["row_y1"]) + 8)
    band = fr[y0:y1].astype(np.int16)
    mn = band.min(axis=2)
    mx = band.max(axis=2)
    white = (mn > 200) & ((mx - mn) < 75)
    bright = mn > 190
    wr = float(white.mean())
    br = float(bright.mean())
    luma = float(mn.mean()) / 255.0
    return 0.55 * wr + 0.25 * br + 0.20 * luma, {"white_ratio": round(wr, 3), "bright_ratio": round(br, 3), "luma": round(luma * 255.0, 1)}


def select_hard_samples(ctx, cfg, args):
    """按字幕带亮度/白低饱和占比自动挑最高风险的字幕活跃帧（12–20 可配）+ 用户额外样本。"""
    hs = cfg.get("hard_sample") or {}
    count = int(hs.get("count", 16))
    max_per_seg = int(hs.get("max_per_seg", 2))
    extra_raw = (getattr(args, "extra_sample", None) or hs.get("extra_samples") or "").strip()
    extra = []
    for tok in extra_raw.replace("，", ",").split(","):
        tok = tok.strip()
        if not tok:
            continue
        ep, fr = tok.split(":")
        extra.append({"ep": int(ep), "src_frame": int(fr), "seg_id": None, "manual": True})
    base = _st.SubtitleMasker(cfg)
    edl = ctx["edl"]
    pool_n = max(count * 4, 40)
    pool = []  # (score, ep, src_frame, seg_id, metrics)
    skipped = 0
    caps = {}
    if edl:
        scan_iter = []
        for s in edl["segments"]:
            scan_iter.append((s["id"], int(s["source"]["ep"]), int(s["source"]["start_frame"]), int(s["source"]["end_frame_excl"])))
    else:
        scan_iter = []
        files = sorted(glob.glob(os.path.join(ctx["source_dir"],
                                               jc.pattern_glob(cfg.get("source_pattern", "第{ep}集.mp4")))))
        for fp in files:
            m = re.search(r"第(\d+)集|ep(\d+)", os.path.basename(fp))
            if not m:
                continue
            ep = int(m.group(1) or m.group(2))
            cap = cv2.VideoCapture(fp)
            tot = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) + 0.5)
            cap.release()
            scan_iter.append((None, ep, 0, tot))
    for sid, ep, sf0, sf1 in scan_iter:
        path = src_path(ctx, cfg, ep)
        if ep not in caps:
            caps[ep] = cv2.VideoCapture(path)
        cs = caps[ep]
        cs.set(cv2.CAP_PROP_POS_FRAMES, sf0)
        step = 1 if edl else 2
        for k in range(0, sf1 - sf0, step):
            f = sf0 + k
            if k > 0:
                cs.set(cv2.CAP_PROP_POS_FRAMES, f)
            ok, fr = cs.read()
            if not ok:
                break
            score, met = _risk_score(fr, cfg)
            if len(pool) >= pool_n and score <= pool[-1][0]:
                continue
            active = base.mask(fr).any() or (rm_mod.forced_range_hit(ep, f, cfg) is not None)
            if not active:
                skipped += 1
                continue
            pool.append((score, ep, f, sid, met))
            pool.sort(key=lambda x: -x[0])
            if len(pool) > pool_n:
                pool = pool[:pool_n]
    for c in caps.values():
        c.release()
    # 多样性：每段最多 max_per_seg，再按分数补齐
    picked = []
    seg_count = {}
    for item in pool:
        if len(picked) >= count:
            break
        sid = item[3]
        if sid is not None and seg_count.get(sid, 0) >= max_per_seg:
            continue
        picked.append(item)
        seg_count[sid] = seg_count.get(sid, 0) + 1
    if len(picked) < count:
        have = {(p[1], p[2]) for p in picked}
        for item in pool:
            if len(picked) >= count:
                break
            if (item[1], item[2]) not in have:
                picked.append(item)
                have.add((item[1], item[2]))
    samples = []
    for score, ep, f, sid, met in picked:
        samples.append({"ep": ep, "src_frame": f, "seg_id": sid, "risk_score": round(float(score), 4),
                        "metrics": met, "manual": False})
    for e in extra:
        sid = None
        if edl:
            for s in edl["segments"]:
                if int(s["source"]["ep"]) == e["ep"] and int(s["source"]["start_frame"]) <= e["src_frame"] < int(s["source"]["end_frame_excl"]):
                    sid = s["id"]; break
        samples.insert(0, {"ep": e["ep"], "src_frame": e["src_frame"], "seg_id": sid, "risk_score": None,
                           "metrics": {}, "manual": True})
    return samples, skipped


def next_sample_dir(drama, explicit=None, force=False):
    if explicit:
        p = os.path.abspath(explicit)
        if os.path.exists(p) and os.listdir(p) and not force:
            raise SystemExit("sample 输出目录已存在且非空（拒绝覆盖；加 --force 或换目录）: " + p)
        return p
    base = os.path.join(drama, "中间产物", "去字幕小样_自动")
    if not os.path.exists(base) or not os.listdir(base):
        return base
    v = 2
    while os.path.exists("%s_V%d" % (base, v)):
        v += 1
    return "%s_V%d" % (base, v)


def step_sample(ctx, args):
    cfg = ctx["cfg"]
    require_calibrated(ctx)
    # 强制段临时追加（命令行）
    for tok in getattr(args, "forced_rect", None) or []:
        m = re.match(r"^(\d+):(\d+)-(\d+)(?::(.*))?$", tok.strip())
        if not m:
            raise SystemExit("--forced-rect 格式应为 ep:start-end_excl，如 5:7-11；收到 %r" % tok)
        fr0 = rm_mod.normalize_forced_rects(cfg)
        fr0.append({"ep": int(m.group(1)), "start_frame": int(m.group(2)), "end_frame_excl": int(m.group(3)),
                    "note": m.group(4) or "cli"})
        cfg["robust_mask"]["forced_rects"] = fr0
    ctx["cfg"] = cfg
    out_dir = next_sample_dir(ctx["drama_dir"], getattr(args, "sample_out_dir", None), getattr(args, "force", False))
    os.makedirs(out_dir, exist_ok=True)
    t0 = time.time()
    print("[sample] 自动选高风险硬样本（字幕带亮度/白低饱和占比排序）...", flush=True)
    samples, skipped = select_hard_samples(ctx, cfg, args)
    if not samples:
        raise SystemExit("[sample] 未找到字幕活跃帧（检查 EDL/原片/配置）")
    print("[sample] 选中 %d 帧（跳过 %d 个无字幕亮帧）：" % (len(samples), skipped), flush=True)
    for i, s in enumerate(samples, 1):
        m = s.get("metrics") or {}
        print("  %2d) ep%02d f%-5d seg=%-5s risk=%s white=%s bright=%s luma=%s%s" % (
            i, s["ep"], s["src_frame"], s.get("seg_id"), s.get("risk_score"),
            m.get("white_ratio", "-"), m.get("bright_ratio", "-"), m.get("luma", "-"), " [manual]" if s.get("manual") else ""), flush=True)
    # 稳健掩码候选提示（报告到 sample 目录，不改原配置）
    cand_report = None
    if rm_mod.get_robust_cfg(cfg).get("auto_discover_forced", True) and ctx["edl"]:
        base = _st.SubtitleMasker(cfg)
        print("[sample] 扫描 forced 候选（基础掩码=0 但白芯/字形几何像字幕）...", flush=True)
        cand_report = rm_mod.discover_missed_subtitle_candidates(cfg, base, ctx["edl"], ctx["source_dir"],
                                                               source_pattern=cfg.get("source_pattern", "第{ep}集.mp4"))
        with open(os.path.join(out_dir, "forced候选.json"), "w", encoding="utf-8") as f:
            json.dump(cand_report, f, ensure_ascii=False, indent=1)
        if cand_report["candidate_ranges"]:
            print("[sample] forced 候选（请目检后填入 robust_mask.forced_rects；auto_forced_apply 默认关）：", flush=True)
            for c in cand_report["candidate_ranges"]:
                print("   ep%02d f%d–%d（%d 帧，白芯 %d–%d，字形候选 %d）" % (
                    c["ep"], c["start_frame"], c["end_frame_excl"], c["frames"], c["white_px_min"],
                    c["white_px_max"], c["glyph_comps_max"]), flush=True)
        else:
            print("[sample] forced 候选：无", flush=True)
    # 生成对比图
    _st.require_cuda()
    inp = _st.STTNInpainter(cfg)
    base = _st.SubtitleMasker(cfg)
    robust = rm_mod.RobustMasker(cfg, base)
    ctx_span = max(0, int(cfg.get("selective_context", 3)))
    wy0, wh = int(cfg["window_y0"]), int(cfg["window_h"])
    manifest = {"out_dir": out_dir, "samples": [], "forced_candidates": cand_report}
    caps = {}
    for s in samples:
        ep, f = int(s["ep"]), int(s["src_frame"])
        path = src_path(ctx, cfg, ep)
        if ep not in caps:
            caps[ep] = cv2.VideoCapture(path)
        cs = caps[ep]
        total = int(cs.get(cv2.CAP_PROP_FRAME_COUNT) + 0.5)
        s0, s1 = max(0, f - ctx_span), min(total, f + ctx_span + 1)
        cs.set(cv2.CAP_PROP_POS_FRAMES, s0)
        frames = []
        for k in range(s1 - s0):
            ok, fr = cs.read()
            if not ok:
                break
            frames.append(fr)
        mid = f - s0
        if mid < 0 or mid >= len(frames):
            continue
        masks = [robust.mask(fr, ep=ep, src_frame=s0 + k) for k, fr in enumerate(frames)]
        if masks[mid].any():
            comps = inp.det_chunk(frames, masks)
            clean = inp.apply(frames[mid], comps[mid], masks[mid])
        else:
            clean = frames[mid].copy()
        mpx = int((masks[mid] > 0).sum())
        src_crop = frames[mid][wy0:wy0 + wh].copy()
        m_crop = cv2.cvtColor(masks[mid][wy0:wy0 + wh], cv2.COLOR_GRAY2BGR)
        cl_crop = clean[wy0:wy0 + wh].copy()
        cmp_img = np.vstack([src_crop, m_crop, cl_crop])
        tag = "ep%02d_f%05d" % (ep, f)
        cmp_path = os.path.join(out_dir, tag + "_compare.jpg")
        clean_path = os.path.join(out_dir, tag + "_clean.jpg")
        imwrite_u(cmp_path, cmp_img, 92)
        imwrite_u(clean_path, clean, 92)
        rec = {"ep": ep, "src_frame": f, "seg_id": s.get("seg_id"), "risk_score": s.get("risk_score"),
               "metrics": s.get("metrics"), "manual": s.get("manual"), "mask_active": bool(masks[mid].any()),
               "mask_px": mpx, "compare": cmp_path, "clean_full": clean_path}
        manifest["samples"].append(rec)
        print("[sample] %s mask_active=%s mask_px=%d -> %s" % (tag, rec["mask_active"], mpx, cmp_path), flush=True)
    for c in caps.values():
        c.release()
    with open(os.path.join(out_dir, "sample_manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    print("[sample] DONE n=%d dir=%s elapsed=%.0fs；请逐张看 *_compare.jpg（上=源/中=掩码/下=去字）" % (
        len(manifest["samples"]), out_dir, time.time() - t0), flush=True)
    return 0


def build_blocks(edl, shot_tables, max_t):
    blocks = []
    for seg in edl["segments"]:
        ep = int(seg["source"]["ep"])
        seg_s, seg_e = int(seg["source"]["start_frame"]), int(seg["source"]["end_frame_excl"])
        cuts = [seg_s]
        if shot_tables:
            for sh in shot_tables.get("ep%02d" % ep, {}).get("shots", []):
                sf = int(sh["start_frame"])
                if seg_s < sf < seg_e:
                    cuts.append(sf)
        cuts.append(seg_e)
        cuts = sorted(set(cuts))
        for a, b in zip(cuts[:-1], cuts[1:]):
            cur = a
            while cur < b:
                ce = min(b, cur + max_t)
                blocks.append((ep, cur, ce))
                cur = ce
    return blocks


def next_master_path(drama):
    mdir = os.path.join(drama, "中间产物")
    mx = 0
    if os.path.isdir(mdir):
        for n in os.listdir(mdir):
            m = MASTER_RE.match(n)
            if m:
                mx = max(mx, int(m.group(1)))
    return os.path.join(mdir, "%s%d.mp4" % (MASTER_PREFIX, mx + 1)), mx + 1


def latest_master(drama):
    mdir = os.path.join(drama, "中间产物")
    best = None
    mx = 0
    if os.path.isdir(mdir):
        for n in os.listdir(mdir):
            m = MASTER_RE.match(n)
            if m and int(m.group(1)) >= mx:
                mx = int(m.group(1)); best = os.path.join(mdir, n)
    return best


def probe_video(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams", path],
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    info = json.loads(r.stdout)
    v = next(x for x in info["streams"] if x["codec_type"] == "video")
    return {"codec": v.get("codec_name"), "width": int(v.get("width", 0)), "height": int(v.get("height", 0)),
            "fps": v.get("r_frame_rate"), "pix_fmt": v.get("pix_fmt"), "nb_frames": int(v.get("nb_frames", 0) or 0),
            "duration": info["format"].get("duration"), "size": int(info["format"].get("size", 0)),
            "streams": len(info["streams"])}


def step_run(ctx, args):
    cfg = ctx["cfg"]
    require_calibrated(ctx)
    edl = ctx["edl"]
    if not edl:
        raise SystemExit("[run] 需要 EDL（--edl 或 中间产物\\EDL_决策.json）")
    for tok in getattr(args, "forced_rect", None) or []:
        m = re.match(r"^(\d+):(\d+)-(\d+)(?::(.*))?$", tok.strip())
        if not m:
            raise SystemExit("--forced-rect 格式应为 ep:start-end_excl，如 5:7-11；收到 %r" % tok)
        fr0 = rm_mod.normalize_forced_rects(cfg)
        fr0.append({"ep": int(m.group(1)), "start_frame": int(m.group(2)), "end_frame_excl": int(m.group(3)),
                    "note": m.group(4) or "cli"})
        cfg["robust_mask"]["forced_rects"] = fr0
    # 自动候选（默认只报告；auto_forced_apply=true 才并入掩码）
    cand_report = None
    if rm_mod.get_robust_cfg(cfg).get("auto_discover_forced", True):
        print("[run] 扫描 forced 候选（基础掩码=0 但白芯/字形几何像字幕）...", flush=True)
        base0 = _st.SubtitleMasker(cfg)
        cand_report = rm_mod.discover_missed_subtitle_candidates(cfg, base0, edl, ctx["source_dir"],
                                                               source_pattern=cfg.get("source_pattern", "第{ep}集.mp4"))
        if cand_report["candidate_ranges"]:
            print("[run] forced 候选 %d 段（默认只报告；需人工确认后填 robust_mask.forced_rects）：" % len(cand_report["candidate_ranges"]), flush=True)
            for c in cand_report["candidate_ranges"]:
                print("   ep%02d f%d–%d（%d 帧，白芯 %d–%d）" % (c["ep"], c["start_frame"], c["end_frame_excl"],
                                                       c["frames"], c["white_px_min"], c["white_px_max"]), flush=True)
            if rm_mod.get_robust_cfg(cfg).get("auto_forced_apply", False):
                cfg = rm_mod.append_auto_forced(cfg, cand_report)
                print("[run] auto_forced_apply=true：已把 %d 段候选并入 forced_rects" % len(cand_report["candidate_ranges"]), flush=True)
        else:
            print("[run] forced 候选：无", flush=True)
    if getattr(args, "out", None):
        out = os.path.abspath(args.out)
        if os.path.exists(out) and not getattr(args, "force", False):
            raise SystemExit("输出已存在，拒绝覆盖（母带版本化；加 --force 或换路径）: " + out)
    else:
        out, _ = next_master_path(ctx["drama_dir"])
    if os.path.exists(out) and not getattr(args, "force", False):
        raise SystemExit("输出已存在，拒绝覆盖（母带版本化）: " + out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    shot_tables = ctx["shot_tables"]
    max_t = int(cfg.get("max_task_frames", 420))
    blocks = build_blocks(edl, shot_tables, max_t)
    total_expected = sum(e - s for _, s, e in blocks)
    if total_expected != int(edl["total_frames"]):
        raise SystemExit("[run] blocks total %d != edl total_frames %d" % (total_expected, int(edl["total_frames"])))
    _st.require_cuda()
    probe_tmp = os.path.join(os.path.dirname(out), "_nvenc_probe.mp4")
    _st.check_nvenc(cfg, probe_tmp)
    robust = rm_mod.RobustMasker(cfg, _st.SubtitleMasker(cfg))
    inp = _st.STTNInpainter(cfg)
    W, H, FPS = int(cfg["width"]), int(cfg["height"]), float(cfg["fps"])
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "%dx%d" % (W, H),
           "-r", str(FPS), "-i", "-", "-an",
           "-c:v", "h264_nvenc", "-preset", str(cfg.get("nvenc_preset", "p4")), "-cq", str(cfg.get("nvenc_cq", 19)),
           "-pix_fmt", "yuv420p", "-r", str(FPS), out]
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    progress_path = os.path.join(os.path.dirname(out), "进度_去字幕_%s.json" % os.path.splitext(os.path.basename(out))[0])
    t0 = time.time()
    _st.write_progress(progress_path, "running", 0, total_expected, {"output": out}, t0)
    done = 0
    active_total = 0
    for bi, (ep, s, e) in enumerate(blocks):
        frames = _st.load_frames_from_source(ctx["source_dir"], cfg.get("source_pattern", "第{ep}集.mp4"), ep, s, e)
        if len(frames) != e - s:
            raise SystemExit("[run] decode fail block ep%d %d-%d got %d" % (ep, s, e, len(frames)))
        masks = [robust.mask(fr, ep=ep, src_frame=s + k) for k, fr in enumerate(frames)]
        active_total += sum(1 for m in masks if m.any())
        outs = _st.process_block(frames, masks, robust, inp)
        for fr in outs:
            enc.stdin.write(fr.tobytes())
        done += len(frames)
        _st.write_progress(progress_path, "running", done, total_expected,
                           {"block_index": bi + 1, "block_total": len(blocks), "active_frames": active_total,
                            "current": "ep%d %d-%d" % (ep, s, e), "output": out}, t0)
        if bi % 4 == 0:
            print("[run] block %d/%d ep%d %d-%d done=%d/%d active=%d elapsed=%.0fs" % (
                bi + 1, len(blocks), ep, s, e, done, total_expected, active_total, time.time() - t0), flush=True)
    enc.stdin.close()
    rc = enc.wait()
    if rc != 0:
        _st.write_progress(progress_path, "failed", done, total_expected, {"error": "ffmpeg rc=%d" % rc}, t0)
        raise SystemExit("[run] NVENC 失败 rc=%d（禁止回退 x264）" % rc)
    pr = probe_video(out)
    if pr["nb_frames"] != total_expected:
        _st.write_progress(progress_path, "failed", done, total_expected, {"error": "frames %d != %d" % (pr["nb_frames"], total_expected)}, t0)
        raise SystemExit("[run] 输出帧数不符 %d != %d" % (pr["nb_frames"], total_expected))
    _st.write_progress(progress_path, "done", done, total_expected, {"output": out, "active_frames": active_total, "probe": pr}, t0)
    if cand_report:
        with open(os.path.join(os.path.dirname(out), "forced候选_%s.json" % os.path.splitext(os.path.basename(out))[0]), "w", encoding="utf-8") as f:
            json.dump(cand_report, f, ensure_ascii=False, indent=1)
    print("[run] DONE frames=%d active=%d elapsed=%.0fs -> %s" % (done, active_total, time.time() - t0, out), flush=True)
    return 0


def step_qa(ctx, args):
    cfg = ctx["cfg"]
    require_calibrated(ctx)
    edl = ctx["edl"]
    if not edl:
        raise SystemExit("[qa] 需要 EDL 做映射与抽检拼页")
    clean = getattr(args, "clean", None) or latest_master(ctx["drama_dir"])
    if not clean:
        raise SystemExit("[qa] 未找到母带（中间产物\\发布版_去字幕_视频_V*.mp4），请 --clean 指定")
    clean = os.path.abspath(clean)
    if not os.path.exists(clean):
        raise SystemExit("[qa] 母带不存在: " + clean)
    out_dir = os.path.join(ctx["drama_dir"], "审核", "发布版抽检")
    os.makedirs(out_dir, exist_ok=True)
    last = ["", 0]

    def prog(stage, done, total):
        if stage != last[0] or done - last[1] >= 400:
            print("[qa] %s %d/%d" % (stage, done, total), flush=True)
            last[0], last[1] = stage, done
    rep = qa_mod.run_qa(clean, edl, ctx["source_dir"], cfg, out_dir,
                        force_ocr=getattr(args, "force_ocr", False), progress=prog,
                        fps=cfg.get("fps"))
    print("[qa] 结论：%s | 残字问题帧 %d | OCR 命中 %d（%s）| 待核 %d" % (
        "PASS" if rep["passed"] else "FAIL/需处理", rep["residual"]["problem_frame_count"],
        rep["ocr"]["hit_count"], rep["ocr"]["class_counts"], rep["ocr"]["pending_count"]), flush=True)
    print("[qa] 报告：%s / %s" % (rep["report_json"], rep["report_md"]), flush=True)
    print("[qa] 拼页目录：%s（%d 页）" % (rep["contact_sheets"]["pages_dir"], len(rep["contact_sheets"]["pages"])), flush=True)
    if not rep["passed"]:
        print("[qa] 下一步：残字问题帧段可用 --step patch --clean %s 做二遍残字修补" % clean, flush=True)
    return 0 if rep["passed"] else 1


def step_patch(ctx, args):
    cfg = ctx["cfg"]
    require_calibrated(ctx)
    edl = ctx["edl"]
    if not edl:
        raise SystemExit("[patch] 需要 EDL")
    clean = getattr(args, "clean", None) or latest_master(ctx["drama_dir"])
    if not clean:
        raise SystemExit("[patch] 未找到母带")
    clean = os.path.abspath(clean)
    if not os.path.exists(clean):
        raise SystemExit("[patch] 母带不存在: " + clean)
    print("[patch] 独立残字复扫：%s" % clean, flush=True)
    res = qa_mod.residual_scan(clean, edl, ctx["source_dir"], cfg)
    probs = res["problems"]
    print("[patch] 扫描 %d 帧（字幕活跃 %d），残字问题帧 %d" % (res["frames"], res["checked_subtitle_frames"], len(probs)), flush=True)
    if not probs:
        print("[patch] 无残字，无需修补", flush=True)
        return 0
    # 分组：同段、相邻（gap<=2）；向后/向前延伸到仍有残字的邻帧，保证整段连续残字全掩码
    groups = []
    for p in probs:
        if groups and groups[-1]["seg_id"] == p["seg_id"] and p["out_frame"] - groups[-1]["out_end"] <= 2:
            g = groups[-1]
            g["out_end"] = p["out_frame"]; g["frames"].append(p)
        else:
            groups.append({"seg_id": p["seg_id"], "type": p["type"], "ep": p["ep"],
                           "out_start": p["out_frame"], "out_end": p["out_frame"], "frames": [p]})
    max_groups = getattr(args, "max_groups", None)
    if max_groups:
        groups = groups[:int(max_groups)]
    for g in groups:
        print("[patch] 残字段 %s ep%02d out %d–%d（%d 帧，resid_max=%d）" % (
            g["seg_id"], g["ep"], g["out_start"], g["out_end"], len(g["frames"]),
            max(x["resid_px"] for x in g["frames"])), flush=True)
    if getattr(args, "dry_run", False):
        print("[patch] --dry-run：仅列清单，不写母带、不跑 STTN", flush=True)
        return 0
    _st.require_cuda()
    H, W, FPS = int(cfg["height"]), int(cfg["width"]), float(cfg["fps"])
    det = qa_mod.IndependentResidualDetector(cfg)
    fmap = qa_mod.build_frame_map(edl, fps=FPS)
    clean_cap = cv2.VideoCapture(clean)
    total = int(edl["total_frames"])
    # 预读 clean 全片帧索引（逐帧流式处理：按块重读更省内存，这里用 set 找位置重读）
    masks_by_out = {}
    block_ranges = []
    seg_info = {s["id"]: s for s in edl["segments"]}
    for g in groups:
        seg = seg_info[g["seg_id"]]
        seg_out0 = int(seg["out_start_frame"])
        seg_out1 = seg_out0 + int(seg["frames"])
        ctx_span = 4
        a = max(seg_out0, g["out_start"] - ctx_span)
        b = min(seg_out1, g["out_end"] + ctx_span + 1)
        # 向两侧延伸：若邻帧仍有残字证据，扩大窗口（最多再扩 30 帧）
        ext = 30
        for _ in range(2):
            aa = max(seg_out0, a - ext)
            bb = min(seg_out1, b + ext)
            if aa == a and bb == b:
                break
            a, b = aa, bb
            break
        block_ranges.append((a, b))
    # 合并重叠块
    block_ranges.sort()
    merged = []
    for a, b in block_ranges:
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    inp = _st.STTNInpainter(cfg)
    k_dil = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (int(cfg.get("dilate_kernel", 15)), int(cfg.get("dilate_kernel", 15))))
    sources = {}
    for (a, b) in merged:
        frames = []
        masks = []
        meta = []
        clean_cap.set(cv2.CAP_PROP_POS_FRAMES, a)
        for f in range(a, b):
            ok, mst = clean_cap.read()
            if not ok:
                break
            meta_f = fmap.get(f)
            if not meta_f:
                continue
            ep, sf = meta_f["ep"], meta_f["src_frame"]
            if ep not in sources:
                sources[ep] = cv2.VideoCapture(src_path(ctx, cfg, ep))
            cs = sources[ep]
            cs.set(cv2.CAP_PROP_POS_FRAMES, sf)
            ok2, src = cs.read()
            if not ok2:
                continue
            r = det.analyze(src, mst)
            mfull = np.zeros((H, W), dtype=np.uint8)
            if r is not None and r["resid_px"] > 0:
                yy0, yy1 = r["Y0"], r["Y1"]
                crop = np.zeros((yy1 - yy0, W), dtype=np.uint8)
                crop[r["resid_mask_crop"]] = 255
                mfull[yy0:yy1] = crop
                mfull = cv2.dilate(mfull, k_dil, iterations=int(cfg.get("dilate_iters", 2)))
                if int((mfull > 0).sum()) < 200:
                    # 残字像素很少时按残字连通域外扩 15×15 保证 STTN 有足够上下文
                    mfull = cv2.dilate(mfull, k_dil, iterations=1)
            frames.append(mst)
            masks.append(mfull)
            meta.append((f, int(r["resid_px"]) if r is not None else 0))
        if not any(m.any() for m in masks):
            continue

        class _MaskerStub:
            c = cfg
        outs = _st.process_block(frames, masks, _MaskerStub(), inp)
        for (f, rp), m, ofr in zip(meta, masks, outs):
            if m.any():
                masks_by_out[f] = ofr
    for c in sources.values():
        c.release()
    if not masks_by_out:
        print("[patch] 无可修补帧（残字判据未命中可掩码像素）", flush=True)
        return 0
    if getattr(args, "out", None):
        out = os.path.abspath(args.out)
        if os.path.exists(out) and not getattr(args, "force", False):
            raise SystemExit("输出已存在，拒绝覆盖（母带版本化）: " + out)
    else:
        out, _ = next_master_path(ctx["drama_dir"])
    os.makedirs(os.path.dirname(out), exist_ok=True)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", "%dx%d" % (W, H),
           "-r", str(FPS), "-i", "-", "-an",
           "-c:v", "h264_nvenc", "-preset", str(cfg.get("nvenc_preset", "p4")), "-cq", str(cfg.get("nvenc_cq", 19)),
           "-pix_fmt", "yuv420p", "-r", str(FPS), out]
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    clean_cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
    n = 0
    t0 = time.time()
    while True:
        ok, fr = clean_cap.read()
        if not ok:
            break
        enc.stdin.write(masks_by_out.get(n, fr).tobytes())
        n += 1
    clean_cap.release()
    enc.stdin.close()
    rc = enc.wait()
    if rc != 0:
        raise SystemExit("[patch] NVENC 失败 rc=%d（禁止回退 x264）" % rc)
    pr = probe_video(out)
    if n != total or pr["nb_frames"] != total:
        raise SystemExit("[patch] 帧数不符 read=%d probe=%d expected=%d" % (n, pr["nb_frames"], total))
    rep = {"clean": clean, "output": out, "patched_frames": len(masks_by_out),
           "patched_out_frames": sorted(masks_by_out.keys())[:500],
           "groups": [{"seg_id": g["seg_id"], "ep": g["ep"], "out_start": g["out_start"], "out_end": g["out_end"],
                       "frames": len(g["frames"])} for g in groups],
           "elapsed_s": round(time.time() - t0, 1), "probe": pr}
    rdir = os.path.join(ctx["drama_dir"], "审核", "发布版抽检")
    os.makedirs(rdir, exist_ok=True)
    rp_json = os.path.join(rdir, os.path.splitext(os.path.basename(clean))[0] + "_patch.json")
    with open(rp_json, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)
    print("[patch] DONE patched_frames=%d elapsed=%.0fs -> %s（报告 %s）；建议再跑 --step qa --clean 新母带" % (
        len(masks_by_out), time.time() - t0, out, rp_json), flush=True)
    return 0


def _used_ranges_by_ep(edl):
    used = {}
    for s in edl["segments"]:
        ep = int(s["source"]["ep"])
        used.setdefault(ep, []).append((int(s["source"]["start_frame"]), int(s["source"]["end_frame_excl"]), s["id"]))
    return used


def _overlaps(a, b, ranges):
    for x0, x1, sid in ranges:
        if b > x0 and a < x1:
            return sid
    return None


def step_suggest(ctx, args):
    cfg = ctx["cfg"]
    require_calibrated(ctx)
    edl = ctx["edl"]
    drama = ctx["drama_dir"]
    if not edl:
        raise SystemExit("[suggest] 需要 EDL")
    shot_table_path = ctx["shot_table_path"]
    state_path = os.path.join(drama, "索引", "镜头字幕状态.json")
    shots_by_ep = {}
    if shot_table_path and os.path.exists(shot_table_path):
        st = json.load(open(shot_table_path, encoding="utf-8"))
        for epk, epd in st.items():
            if isinstance(epd, dict) and "shots" in epd:
                shots_by_ep[int(epk.replace("ep", ""))] = [dict(sh) for sh in epd["shots"]]
    state_by_ep = {}
    if os.path.exists(state_path):
        ss = json.load(open(state_path, encoding="utf-8"))
        for epk, epd in ss.items():
            if isinstance(epd, dict) and "shots" in epd:
                state_by_ep[int(epk.replace("ep", ""))] = {int(sh["index"]): sh for sh in epd["shots"]}
    # 合并状态字段到镜头
    for ep, arr in shots_by_ep.items():
        smap = state_by_ep.get(ep, {})
        for sh in arr:
            stt = smap.get(int(sh.get("index", -1)))
            if stt:
                for k in ("sub_frac", "luma_max", "bright_any", "sub_any"):
                    if k in stt:
                        sh[k] = stt[k]
    used = _used_ranges_by_ep(edl)
    # 风险打分：N 段字幕带白/亮度（每段取若干帧）
    n_segs = [s for s in edl["segments"] if s["type"] == "N"]
    print("[suggest] 评估 %d 个 N 段字幕带亮度/白区风险（不改 EDL，只报告）..." % len(n_segs), flush=True)
    risk_rows = []
    caps = {}
    for s in n_segs:
        ep = int(s["source"]["ep"])
        sf0 = int(s["source"]["start_frame"])
        nfr = int(s["frames"])
        path = src_path(ctx, cfg, ep)
        if ep not in caps:
            caps[ep] = cv2.VideoCapture(path)
        cs = caps[ep]
        idxs = sorted(set([0, nfr // 4, nfr // 2, (3 * nfr) // 4, nfr - 1]))
        vals = []
        for k in idxs:
            cs.set(cv2.CAP_PROP_POS_FRAMES, sf0 + k)
            ok, fr = cs.read()
            if ok:
                sc, met = _risk_score(fr, cfg)
                vals.append((sc, met))
        if not vals:
            continue
        sc = float(np.mean([v[0] for v in vals]))
        wr = float(np.mean([v[1]["white_ratio"] for v in vals]))
        luma = float(np.mean([v[1]["luma"] for v in vals]))
        risk_rows.append({"id": s["id"], "ep": ep, "src_start": sf0, "frames": nfr, "risk": round(sc, 4),
                          "white_ratio": round(wr, 3), "luma": round(luma, 1), "text": s.get("text", "")[:30]})
    for c in caps.values():
        c.release()
    risk_rows.sort(key=lambda x: -x["risk"])
    top_n = int(getattr(args, "top", None) or 6)
    flagged = risk_rows[:top_n]
    print("[suggest] 高风险 N 段 Top%d（字幕带亮度/白区占比高，STTN 易涂抹；如 QA 有残字也优先换镜）：" % top_n, flush=True)
    for r in flagged:
        print("  %s ep%02d f%d–%d（%d帧） risk=%.3f white=%.2f luma=%.1f" % (
            r["id"], r["ep"], r["src_start"], r["src_start"] + r["frames"], r["frames"], r["risk"], r["white_ratio"], r["luma"]), flush=True)
    out = []
    for r in flagged:
        ep, need = r["ep"], r["frames"]
        shots = shots_by_ep.get(ep, [])
        blocked = list(used.get(ep, [])) + [(r["src_start"], r["src_start"] + need, r["id"])]
        cands = []
        for sh in shots:
            if sh.get("bright_any"):
                continue
            a, b = int(sh["start_frame"]), int(sh["end_frame_excl"])
            if b - a < need:
                continue
            luma_max = float(sh.get("luma_max", 999.0))
            sub_frac = float(sh.get("sub_frac", 0.0))
            # 试几个起点：镜头起点/镜头末尾对齐/居中；找第一个不与其他段重叠的
            starts = [a, b - need, a + max(0, (b - a - need) // 2)]
            # 若起点被占用，向后逐帧滑到不重叠（只试最多 40 帧）
            starts += list(range(a, min(b - need + 1, a + 40)))
            seen = set()
            for st0 in starts:
                if st0 in seen:
                    continue
                seen.add(st0)
                st1 = st0 + need
                if st1 > b:
                    continue
                hit = _overlaps(st0, st1, blocked)
                if hit:
                    continue
                cands.append({"ep": ep, "start_frame": int(st0), "end_frame_excl": int(st1),
                              "shot_index": sh.get("index"), "shot_start": a, "shot_end": b,
                              "luma_max": round(luma_max, 1), "sub_frac": round(sub_frac, 2),
                              "single_shot": True,
                              "note": "同长度40帧内单镜连续；无 bright；与同集其他 EDL 段无重叠；优先低 luma_max"})
                break
        # 排序：低 luma_max 优先，其次单镜长一点/起点靠镜头开头
        cands.sort(key=lambda c: (c["luma_max"], abs(c["start_frame"] - c["shot_start"])))
        out.append({"flagged": r, "candidates": cands[:3]})
        print("  → %s（ep%02d 需 %d 帧）候选：" % (r["id"], ep, need), flush=True)
        if not cands:
            print("     无满足条件的单镜候选（需人工另选集或拆镜）", flush=True)
        for c in cands[:3]:
            print("     ep%02d f%d–%d（shot#%s，luma_max=%.1f，sub_frac=%.2f）" % (
                ep, c["start_frame"], c["end_frame_excl"], c["shot_index"], c["luma_max"], c["sub_frac"]), flush=True)
    rdir = os.path.join(drama, "审核", "发布版抽检")
    os.makedirs(rdir, exist_ok=True)
    rep = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "edl": ctx["edl_path"], "top_n": top_n,
           "risk_rank": risk_rows, "flagged": out,
           "note": "只报告不改 EDL；换镜后由主 Agent 用 script\\阶段4_生成EDL.py 的 N_MAP 改源镜并重跑 EDL（确认总帧数不变/同集零重叠/无 bright）"}
    jp = os.path.join(rdir, "换镜建议.json")
    with open(jp, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=1)
    lines = ["# 去字幕高风险段换镜建议", "",
             "- 生成：%s；EDL：`%s`" % (rep["time"], ctx["edl_path"]),
             "- 说明：STTN 对亮底/白衣/条纹等低对比背景易残留/涂抹；下列高风险 N 段可考虑换同长度、无 bright、未与其他 EDL 段重叠的单镜（本工具只报告，不改 EDL）。", ""]
    for r in flagged:
        lines.append("- **%s** ep%02d f%d–%d（%d 帧，risk=%.3f white=%.2f luma=%.1f）" % (
            r["id"], r["ep"], r["src_start"], r["src_start"] + r["frames"], r["frames"], r["risk"], r["white_ratio"], r["luma"]))
    lines.append("")
    lines.append("## 候选源镜（同长度、无 bright、零重叠、单镜连续、低亮度优先）")
    lines.append("")
    for block in out:
        r = block["flagged"]
        lines.append("### %s（ep%02d 需 %d 帧）" % (r["id"], r["ep"], r["frames"]))
        if not block["candidates"]:
            lines.append("- 无满足条件的单镜候选（需人工另选或拆镜）")
        for c in block["candidates"]:
            lines.append("- ep%02d f%d–%d（shot#%s，luma_max=%.1f，sub_frac=%.2f）" % (
                r["ep"], c["start_frame"], c["end_frame_excl"], c["shot_index"], c["luma_max"], c["sub_frac"]))
        lines.append("")
    mp = os.path.join(rdir, "换镜建议.md")
    with open(mp, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("[suggest] 报告：%s / %s" % (jp, mp), flush=True)
    return 0


def step_all(ctx, args):
    for fn, nm in ((step_calibrate, "calibrate"), (step_sample, "sample"), (step_run, "run"), (step_qa, "qa")):
        print("\n========== [all] %s ==========" % nm, flush=True)
        rc = fn(ctx, args)
        if rc != 0:
            print("[all] 在 %s 阶段返回 rc=%d，停止（其余步骤可单独重入）" % (nm, rc), flush=True)
            return rc
        # 刷新 ctx（run 后 latest master 变化）
        if nm == "calibrate":
            ctx["cfg"] = load_cfg(ctx["drama_dir"], ctx["config_path"])[0]
    print("\n[all] DONE：calibrate→sample→run→qa 完成；若 qa FAIL 按报告执行 --step patch 后重跑 --step qa", flush=True)
    return 0


def make_context(args):
    drama = args.drama_dir
    if not drama:
        raise SystemExit("需要 --drama-dir 工作区\\<剧名>")
    drama = resolve_dir(drama)
    if not os.path.isdir(drama):
        raise SystemExit("drama-dir 不存在: " + drama)
    source_dir = resolve_dir(args.source_dir) if args.source_dir else os.path.join(drama, "原片")
    edl_path = resolve_dir(args.edl) if args.edl else os.path.join(drama, "中间产物", "EDL_决策.json")
    shot_path = resolve_dir(args.shot_table) if args.shot_table else os.path.join(drama, "索引", "镜头表.json")
    config_path = resolve_dir(args.config) if args.config else os.path.join(drama, "分析", "去字幕配置.json")
    cfg, config_path, cfg_exists = load_cfg(drama, config_path)
    profile = jc.load_profile(drama)
    edl = None
    if os.path.exists(edl_path):
        edl = json.load(open(edl_path, encoding="utf-8"))
    shot_tables = json.load(open(shot_path, encoding="utf-8")) if os.path.exists(shot_path) else None
    return {"drama_dir": drama, "source_dir": source_dir, "edl_path": edl_path, "edl": edl,
            "shot_table_path": shot_path, "shot_tables": shot_tables,
            "config_path": config_path, "cfg": cfg, "cfg_exists": cfg_exists,
            "profile": profile}


def selftest():
    """纯 CPU 逻辑自检：模板不含像素标定 / 标定状态判定 / 版本化 / 切块 / 重叠 / 强制段解析。"""
    import tempfile
    # 1) 通用模板只含算法默认，不含任何剧的像素标定；缺失标定时 missing_cfg_keys 必须报出来
    cfg = load_base_cfg()
    for k in ("width", "height", "fps", "band_y0", "band_y1", "row_y0", "row_y1", "window_y0", "window_h"):
        assert k not in cfg, "模板不应再含标定键: %s" % k
    assert "robust_mask" in cfg and "qa" in cfg and "hard_sample" in cfg
    miss = missing_cfg_keys(cfg)
    assert len(miss) >= 20, len(miss)
    # 2) 母带版本化命名（hello temp dir）
    with tempfile.TemporaryDirectory() as td:
        mdir = os.path.join(td, "中间产物"); os.makedirs(mdir)
        p1, n1 = next_master_path(td)
        assert n1 == 1 and p1.endswith("发布版_去字幕_视频_V1.mp4")
        open(p1, "wb").write(b"x")
        p2, n2 = next_master_path(td)
        assert n2 == 2 and not os.path.exists(p2)
        p3, n3 = next_master_path(td)
        # 插入 V5 后应取 V6
        open(os.path.join(mdir, "发布版_去字幕_视频_V5.mp4"), "wb").write(b"x")
        p4, n4 = next_master_path(td)
        assert n4 == 6, n4
        assert latest_master(td).endswith("V5.mp4")
        # sample 目录版本化
        s1 = next_sample_dir(td)
        assert s1.endswith("去字幕小样_自动")
        os.makedirs(s1); open(os.path.join(s1, "a.txt"), "w").write("x")
        s2 = next_sample_dir(td)
        assert s2.endswith("去字幕小样_自动_V2")
    # 3) build_blocks：EDL 段按镜头边界+max_task 切块且总帧守恒
    edl = {"total_frames": 10, "segments": [
        {"id": "N001", "type": "N", "out_start_frame": 0, "frames": 10, "source": {"ep": 1, "start_frame": 100, "end_frame_excl": 110}}]}
    shots = {"ep01": {"shots": [{"index": 0, "start_frame": 100, "end_frame_excl": 104}, {"index": 1, "start_frame": 104, "end_frame_excl": 110}]}}
    blocks = build_blocks(edl, shots, 4)
    assert blocks == [(1, 100, 104), (1, 104, 108), (1, 108, 110)], blocks
    assert sum(e - s for _, s, e in blocks) == 10
    # 4) 换镜候选重叠检查
    assert _overlaps(100, 150, [(120, 160, "N002")]) == "N002"
    assert _overlaps(100, 110, [(120, 160, "N002")]) is None
    # 5) 风险打分：白底帧应高于暗底帧
    cfg2 = load_base_cfg(); cfg2.update({"width": 1080, "height": 1920, "row_y0": 1239, "row_y1": 1334})
    dark = np.full((1920, 1080, 3), 30, dtype=np.uint8)
    white = np.full((1920, 1080, 3), 245, dtype=np.uint8)
    s_d, _ = _risk_score(dark, cfg2); s_w, _ = _risk_score(white, cfg2)
    assert s_w > s_d + 0.5, (s_w, s_d)
    # 6) 标定状态判定：完整标定+规格一致才算 calibrated；缺配置/缺键/fps不符都报问题；已标定时 calibrate 只读复用
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, "分析"))
        cpath = os.path.join(td, "分析", "去字幕配置.json")
        prof = {"width": 1080, "height": 1920, "fps": 24}
        assert calibration_issues(load_base_cfg(), cpath, prof), "缺配置应报未标定"
        synth = dict(load_base_cfg())
        for k in REQUIRED_CFG_KEYS:
            synth[k] = 1
        synth.update({"width": 1080, "height": 1920, "fps": 24})
        json.dump(synth, open(cpath, "w", encoding="utf-8"))
        c2, _, _ = load_cfg(td, cpath)
        assert not calibration_issues(c2, cpath, prof), calibration_issues(c2, cpath, prof)
        assert calibration_issues(c2, cpath, {"width": 1080, "height": 1920, "fps": 25}), "fps 不符应报问题"
        before = open(cpath, "rb").read()
        ctx = {"drama_dir": td, "config_path": cpath, "source_dir": os.path.join(td, "原片"),
               "edl_path": os.path.join(td, "none.json"), "profile": prof, "cfg": c2}
        class A:
            pass
        rc = step_calibrate(ctx, A())
        assert rc == 0 and open(cpath, "rb").read() == before, "已标定复用不应改写文件"
    # 7) --forced-rect 解析
    tok = "5:7-11:爸"
    m = re.match(r"^(\d+):(\d+)-(\d+)(?::(.*))?$", tok)
    assert m and (int(m.group(1)), int(m.group(2)), int(m.group(3))) == (5, 7, 11)
    print("SELFTEST 工具_去字幕一键 PASS (7 cases)")
    return 0


def main():
    ap = argparse.ArgumentParser(description="去原片烧录字幕一键流水线（calibrate/sample/run/qa/patch/suggest/all）")
    ap.add_argument("--drama-dir", default=None, help="剧工作区目录，如 工作区\\<剧名>")
    ap.add_argument("--step", default="all", choices=["all", "calibrate", "sample", "run", "qa", "patch", "suggest"])
    ap.add_argument("--source-dir", default=None, help="原片目录（默认 <剧>\\原片）")
    ap.add_argument("--edl", default=None, help="EDL JSON（默认 <剧>\\中间产物\\EDL_决策.json）")
    ap.add_argument("--shot-table", default=None, help="镜头表 JSON（默认 <剧>\\索引\\镜头表.json）")
    ap.add_argument("--config", default=None, help="去字幕配置（默认 <剧>\\分析\\去字幕配置.json）")
    ap.add_argument("--clean", default=None, help="qa/patch 目标母带（默认取最新 中间产物\\发布版_去字幕_视频_V*.mp4）")
    ap.add_argument("--out", default=None, help="run/patch 输出路径（默认自增版本 V{N}.mp4；已存在拒绝，需 --force）")
    ap.add_argument("--sample-out-dir", default=None, help="sample 输出目录（默认 中间产物\\去字幕小样_自动[_V2..]）")
    ap.add_argument("--extra-sample", default=None, help="额外人工样本 ep:frame,ep:frame（逗号分隔）")
    ap.add_argument("--forced-rect", action="append", default=[], help="临时追加强制整行矩形段 ep:start-end_excl[:note]，可多次")
    ap.add_argument("--top", type=int, default=6, help="suggest：评估的高风险 N 段数量（默认6）")
    ap.add_argument("--max-groups", type=int, default=None, help="patch：最多处理多少残字段（调试用）")
    ap.add_argument("--dry-run", action="store_true", help="patch：只列残字段清单不写文件")
    ap.add_argument("--force", action="store_true", help="允许覆盖显式指定的 --out / sample 目录")
    ap.add_argument("--force-ocr", action="store_true", help="qa：忽略 OCR 缓存重跑 RapidOCR")
    ap.add_argument("--recalibrate", action="store_true", help="calibrate：忽略已有标定重新标定（保留 forced_rects 等手填块）")
    ap.add_argument("--selftest", action="store_true", help="纯 CPU 逻辑自检（不依赖 GPU）")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    ctx = make_context(args)
    fn = {"calibrate": step_calibrate, "sample": step_sample, "run": step_run, "qa": step_qa,
          "patch": step_patch, "suggest": step_suggest, "all": step_all}[args.step]
    # GPU 步（sample/run/qa/patch/all）必须排全局 GPU 队列：内部 OCR/验收的 gpu_slot 会按 token 嵌套放行
    if args.step in ("sample", "run", "qa", "patch", "all"):
        with gpu_slot("去字幕一键 %s" % args.step, "drama=%s" % ctx.get("drama_dir", "")):
            return fn(ctx, args)
    return fn(ctx, args)


if __name__ == "__main__":
    sys.exit(main() or 0)
