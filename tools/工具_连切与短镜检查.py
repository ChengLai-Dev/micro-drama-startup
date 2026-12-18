# -*- coding: utf-8 -*-
"""通用检查器：EDL→成片镜头 run 映射 / 短残片 / 连切闪切 / 跨镜 N / O 首尾残片 / 视频帧差独立复核。

2026-12-18 新增（阶段 A：只做检查器与接入；不改成片/EDL）。
输入：
  --edl <EDL.json> --shot-table <索引/镜头表.json> [--video <成片或clean母带.mp4>]
  [--out <report.json>] [--tiles-dir <dir>] [--allow-file <json>] [--no-video]
  [--min-frag 8] [--min-gap 12] [--min-run-warn 24] [--strict-warn]
  [--strict-n-single-shot] [--tiles-for-warn] [--selftest]
判定（默认阈值）：
  FAIL  - 编辑造成的短残片：run 长度 < min_frag(8) 且不是「源镜原生完整短镜」（取较长源镜的头/尾/中段残片）
        - 连切/闪切：run 被两切点夹住且长度 < min_gap(12)，且该 run 是编辑残片
        - N 段跨源镜且造成 < min_gap 残片（跨镜清单一律列出；--strict-n-single-shot 时任意跨镜 N 均 FAIL）
        - O 段首/尾落在源镜残片且该残片 < min_gap
  WARN  - 成片 run 长度 < min_run_warn(24) 但未 FAIL（规则 33 需理由/白名单）；源镜原生短镜(<min_frag/<min_gap)降 WARN
        - 非残片的多镜 N（历史有意连续镜；列清单需理由）
        - 视频侧多出/漏检候选切点（视频侧阈值误报只判 WARN；已验证的声明切点<min_gap 判 FAIL）
  白名单 - EDL 的 short_cut_allow / allow 或 --allow-file；条目须含 out_frame/段 id + reason + reviewer + date，
           缺任一字段视为无效（不自动放行）；命中 FAIL 降为 allowed 并留档，不改写原 EDL。
视频复核：OpenCV 逐帧流式解码（不存图），缩帧灰度(108x192)帧间平均绝对差 MAD + 变化像素占比；
          默认 vid_mad>=25 且 changed_pct>=25 记候选切点；命中 EDL 预测切点容差 --vid-cut-tol(默认0)。
          声明切点间距 < min_gap 且视频两端均检出 → 双证 FAIL（EDL 侧已 FAIL，视频复核仅补证）。
          未声明候选切点：默认仅 WARN；仅当两个未声明候选均为强峰(MAD>=35,占比>=45%)、间距<min_gap 且
          中间过渡帧全部稳定(<=6) 才判未声明闪切 FAIL（运动连拍/字幕闪烁不会命中）。
退出码：0 通过（或 WARN 仅记录）；1 有 FAIL（或 --strict-warn 且有 WARN）；2 输入/参数错误。
"""
import argparse
import json
import math
import os
import sys
import time

FPS_DEFAULT = 24
MIN_FRAG = 8
MIN_GAP = 12
MIN_RUN_WARN = 24
TOOL_NAME = "工具_连切与短镜检查.py"


# ----------------------------------------------------------------------------
# 基础工具
# ----------------------------------------------------------------------------
def _load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _enrich_shots(meta):
    shots = meta.get("shots", [])
    out = []
    for sh in shots:
        st = int(sh["start_frame"])
        en = int(sh.get("end_frame_excl", sh.get("end_frame", st + sh.get("len_frames", 0))))
        if en <= st:
            en = st + int(sh.get("len_frames", 0))
        out.append({
            "index": int(sh.get("index", len(out))),
            "start_frame": st,
            "end_frame_excl": en,
            "len_frames": en - st,
        })
    out.sort(key=lambda x: x["start_frame"])
    return out


def _normalize_shot_table(shot_table):
    """支持 {ep01:{shots:[...]}}、{ep:1, shots:[...]} 及带总帧数的原格式。"""
    table = {}
    if not isinstance(shot_table, dict):
        return table
    for k, v in shot_table.items():
        if isinstance(v, dict) and "shots" in v:
            m = str(k)
            if m.lower().startswith("ep"):
                try:
                    ep = int(m[2:])
                except Exception:
                    ep = v.get("ep")
            else:
                try:
                    ep = int(m)
                except Exception:
                    ep = v.get("ep")
            if ep is None:
                continue
            table[int(ep)] = {
                "ep": int(ep),
                "fps": (float(v.get("fps")) if v.get("fps") else None),
                "total_frames": int(v.get("total_frames", 0)),
                "shots": _enrich_shots(v),
            }
    return table


def _table_fps(table):
    vals = [m.get("fps") for m in table.values() if m.get("fps")]
    if not vals:
        return None
    vals.sort()
    return vals[len(vals) // 2]


def _shot_overlap(shots, S, E):
    pieces = []
    for sh in shots:
        a = max(S, sh["start_frame"])
        b = min(E, sh["end_frame_excl"])
        if a < b:
            pieces.append({
                "shot": sh,
                "src_start": a,
                "src_end": b,
                "frames": b - a,
            })
    return pieces


def _fragment_type(src_start, src_end, shot):
    s0, s1 = shot["start_frame"], shot["end_frame_excl"]
    at_head = (src_start == s0)
    at_tail = (src_end == s1)
    if at_head and at_tail:
        return "full"
    if at_head:
        return "head_fragment"   # 取源镜开头一段（源尾被截）
    if at_tail:
        return "tail_fragment"   # 取源镜末尾一段（源头被截）
    return "middle_fragment"     # 取源镜中段（头尾都被截）


def _normalize_allow_entries(edl, allow_file):
    raw = []
    for key in ("short_cut_allow", "allow"):
        v = edl.get(key) if isinstance(edl, dict) else None
        if isinstance(v, list):
            raw.extend(("edl.%s" % key, x) for x in v)
        elif isinstance(v, dict):
            for k2 in ("entries", "items", "allows"):
                if isinstance(v.get(k2), list):
                    raw.extend(("edl.%s.%s" % (key, k2), x) for x in v[k2])
    if allow_file:
        af = _load_json(allow_file)
        arr = af if isinstance(af, list) else (af.get("entries") or af.get("short_cut_allow") or af.get("allows") or [])
        if isinstance(arr, list):
            raw.extend(("allow_file", x) for x in arr)
    valid, invalid = [], []
    for src, e in raw:
        if not isinstance(e, dict):
            invalid.append({"source": src, "entry": e, "why": "not_object"})
            continue
        loc_frame = e.get("out_frame", e.get("out_start_frame", e.get("out_start")))
        has_frame = loc_frame is not None
        has_seg = bool(e.get("segment_id") or e.get("seg_id") or e.get("id"))
        reason = str(e.get("reason", "")).strip()
        reviewer = str(e.get("reviewer", e.get("approver", "")).strip())
        date = str(e.get("date", "")).strip()
        missing = []
        if not (has_frame or has_seg):
            missing.append("out_frame/segment_id")
        if not reason:
            missing.append("reason")
        if not reviewer:
            missing.append("reviewer")
        if not date:
            missing.append("date")
        if missing:
            invalid.append({"source": src, "entry": e, "missing_fields": missing, "why": "incomplete_allow_entry"})
            continue
        norm = dict(e)
        norm["_source"] = src
        norm["reason"] = reason
        norm["reviewer"] = reviewer
        norm["date"] = date
        valid.append(norm)
    return valid, invalid


def _allow_matches(allow, item):
    # 段 id 匹配（如提供）
    seg_ids = set(item.get("segment_ids") or [])
    if item.get("primary_segment"):
        seg_ids.add(item.get("primary_segment"))
    ent_seg = allow.get("segment_id") or allow.get("seg_id") or allow.get("id")
    if ent_seg and ent_seg not in seg_ids:
        return False
    # 帧号匹配（如提供）
    frames = []
    if allow.get("out_frame") is not None:
        frames.append(int(allow["out_frame"]))
    if isinstance(allow.get("out_frames"), list):
        frames.extend(int(x) for x in allow["out_frames"])
    a0 = item.get("out_start_frame")
    a1 = item.get("out_end_excl")
    if a0 is not None and a1 is not None:
        if allow.get("out_start_frame") is not None:
            frames.append(int(allow["out_start_frame"]))
        if allow.get("out_start") is not None:
            frames.append(int(allow["out_start"]))
        if frames:
            if not any(a0 <= f < a1 for f in frames):
                return False
        elif allow.get("out_end_excl") is not None or allow.get("out_end") is not None:
            r0 = int(allow.get("out_start_frame", allow.get("out_start", a0)))
            r1 = int(allow.get("out_end_excl", allow.get("out_end", a1)))
            if not (r0 < a1 and a0 < r1):
                return False
        else:
            return False
    elif frames:
        return False
    return True


# ----------------------------------------------------------------------------
# EDL + 镜头表 纯逻辑分析
# ----------------------------------------------------------------------------
def build_runs(edl, shot_table, fps=None):
    table = _normalize_shot_table(shot_table)
    fps = fps or edl.get("fps") or _table_fps(table)
    if not fps:
        raise SystemExit("[连切短镜] 无法确定 fps：EDL 与镜头表都没有 fps，请用 --fps 显式指定")
    fps = float(fps)
    runs = []
    seg_rows = []
    errors = []
    for s in edl.get("segments", []):
        sid = s.get("id")
        typ = s.get("type")
        src = s.get("source") or {}
        ep = int(src.get("ep"))
        S = int(src.get("start_frame"))
        E = int(src.get("end_frame_excl"))
        out0 = int(s.get("out_start_frame"))
        frames = int(s.get("frames", E - S))
        if E <= S:
            errors.append({"code": "BAD_SOURCE_RANGE", "segment_id": sid, "ep": ep, "source": [S, E]})
            continue
        if E - S != frames:
            errors.append({"code": "SOURCE_LEN_MISMATCH", "segment_id": sid, "frames": frames, "source_len": E - S})
        if ep not in table:
            errors.append({"code": "EP_NOT_IN_SHOT_TABLE", "segment_id": sid, "ep": ep})
            continue
        shots = table[ep]["shots"]
        pieces = _shot_overlap(shots, S, E)
        if not pieces:
            errors.append({"code": "NO_SHOT_OVERLAP", "segment_id": sid, "ep": ep, "source": [S, E]})
            continue
        seg_piece_refs = []
        for pc in pieces:
            sh = pc["shot"]
            a, b = pc["src_start"], pc["src_end"]
            oa = out0 + (a - S)
            ob = out0 + (b - S)
            merged = False
            if runs:
                last = runs[-1]
                if (last["ep"] == ep and last["source_shot_index"] == sh["index"]
                        and last["source_end_frame_excl"] == a and last["out_end_excl"] == oa):
                    last["out_end_excl"] = ob
                    last["source_end_frame_excl"] = b
                    last["len_frames"] = last["out_end_excl"] - last["out_start_frame"]
                    if sid not in last["segment_ids"]:
                        last["segment_ids"].append(sid)
                    run_idx = last["index"]
                    merged = True
            if not merged:
                run_idx = len(runs)
                runs.append({
                    "index": run_idx,
                    "out_start_frame": oa,
                    "out_end_excl": ob,
                    "len_frames": ob - oa,
                    "time_s": round(oa / fps, 2),
                    "time_end_s": round(ob / fps, 2),
                    "segment_ids": [sid],
                    "primary_segment": sid,
                    "ep": ep,
                    "source_start_frame": a,
                    "source_end_frame_excl": b,
                    "source_shot_index": sh["index"],
                    "source_shot_start_frame": sh["start_frame"],
                    "source_shot_end_frame_excl": sh["end_frame_excl"],
                    "source_shot_len": sh["len_frames"],
                    "fragment_type": _fragment_type(a, b, sh),
                    "is_full": (a == sh["start_frame"] and b == sh["end_frame_excl"]),
                    "at_segment_head": False,
                    "at_segment_tail": False,
                })
            # segment 级 piece 记录（用于 N 跨镜 / O 首尾残片；不依赖 reason 文本）
            pt = _fragment_type(a, b, sh)
            seg_piece_refs.append({
                "run_index": run_idx,
                "shot_index": sh["index"],
                "source_start_frame": a,
                "source_end_frame_excl": b,
                "frames": b - a,
                "source_shot_start_frame": sh["start_frame"],
                "source_shot_end_frame_excl": sh["end_frame_excl"],
                "source_shot_len": sh["len_frames"],
                "fragment_type": pt,
                "is_full": (pt == "full"),
            })
        if seg_piece_refs:
            seg_piece_refs[0]["at_segment_head"] = True
            seg_piece_refs[-1]["at_segment_tail"] = True
            runs[seg_piece_refs[0]["run_index"]]["at_segment_head"] = True
            runs[seg_piece_refs[-1]["run_index"]]["at_segment_tail"] = True
        seg_rows.append({
            "id": sid,
            "type": typ,
            "out_start_frame": out0,
            "out_end_excl": out0 + frames,
            "frames": frames,
            "time_s": round(out0 / fps, 2),
            "ep": ep,
            "source_start_frame": S,
            "source_end_frame_excl": E,
            "shot_count": len(seg_piece_refs),
            "pieces": seg_piece_refs,
        })
    # 重新编号并派生字段（合并后的 run 需按最终源帧范围重算 fragment_type/is_full）
    for i, r in enumerate(runs):
        r["index"] = i
        r["len_frames"] = r["out_end_excl"] - r["out_start_frame"]
        r["time_s"] = round(r["out_start_frame"] / fps, 2)
        r["time_end_s"] = round(r["out_end_excl"] / fps, 2)
        r["fragment_type"] = _fragment_type(r["source_start_frame"], r["source_end_frame_excl"], {
            "start_frame": r["source_shot_start_frame"],
            "end_frame_excl": r["source_shot_end_frame_excl"],
        })
        r["is_full"] = (r["fragment_type"] == "full")
        r["is_fragment"] = not r["is_full"]
        r["preceded_by_cut"] = i > 0
        r["followed_by_cut"] = i < len(runs) - 1
    return runs, seg_rows, errors, table


def analyze_edl(edl, shot_table, fps=None, min_frag=MIN_FRAG, min_gap=MIN_GAP, min_run_warn=MIN_RUN_WARN,
                allow_entries=None, allow_file=None, strict_warn=False, strict_n_single_shot=False):
    """纯逻辑分析 EDL+镜头表（不触碰视频）。返回 dict。"""
    table = _normalize_shot_table(shot_table)
    fps = fps or edl.get("fps") or _table_fps(table)
    if not fps:
        raise SystemExit("[连切短镜] 无法确定 fps：EDL 与镜头表都没有 fps，请用 --fps 显式指定")
    fps = float(fps)
    runs, seg_rows, errors, table = build_runs(edl, shot_table, fps=fps)
    valid_allow, invalid_allow = _normalize_allow_entries(edl, allow_file)
    if allow_entries:
        # 已归一化的外部 allow 条目直接拼入
        for e in allow_entries:
            if isinstance(e, dict):
                valid_allow.append(e)

    seg_by_id = {s["id"]: s for s in seg_rows}
    fail_map = {}  # run_index -> {codes, messages, suggestions, related_segments}
    warnings = []

    def add_fail(run_idx, code, message, suggestion):
        fm = fail_map.setdefault(run_idx, {
            "codes": [], "messages": [], "suggestions": [], "related_segments": [],
        })
        if code not in fm["codes"]:
            fm["codes"].append(code)
            fm["messages"].append(message)
        if suggestion and suggestion not in fm["suggestions"]:
            fm["suggestions"].append(suggestion)
        r = runs[run_idx]
        for sid in r.get("segment_ids", []):
            if sid not in fm["related_segments"]:
                fm["related_segments"].append(sid)

    def add_warn(run_idx, code, message, extra=None):
        r = runs[run_idx]
        item = {
            "code": code,
            "category": "short_run" if code in ("SHORT_RUN_WARN", "NATIVE_SHORT_SHOT") else "other",
            "out_start_frame": r["out_start_frame"],
            "out_end_excl": r["out_end_excl"],
            "time_s": r["time_s"],
            "len_frames": r["len_frames"],
            "segment_ids": list(r["segment_ids"]),
            "ep": r["ep"],
            "source_shot_index": r["source_shot_index"],
            "source_shot_len": r["source_shot_len"],
            "fragment_type": r["fragment_type"],
            "message": message,
        }
        if extra:
            item.update(extra)
        warnings.append(item)

    # 自动修正建议 helper
    def nearest_single_shot_candidate(ep, need_frames, around_src):
        """同集里找能容纳 need_frames 的完整单镜，优先靠近当前源位置。"""
        cands = []
        for sh in table.get(ep, {}).get("shots", []):
            if sh["len_frames"] >= need_frames:
                dist = abs(sh["start_frame"] - around_src)
                cands.append((dist, sh))
        if not cands:
            return None
        cands.sort(key=lambda x: (x[0], x[1]["start_frame"]))
        _, sh = cands[0]
        st = sh["start_frame"] + max(0, min((sh["len_frames"] - need_frames) // 2, sh["len_frames"] - need_frames))
        return {
            "ep": ep,
            "source_shot_index": sh["index"],
            "shot_start": sh["start_frame"],
            "shot_end_excl": sh["end_frame_excl"],
            "shot_len": sh["len_frames"],
            "suggest_start_frame": st,
            "suggest_end_frame_excl": st + need_frames,
            "need_frames": need_frames,
        }

    # 1) run 级：短残片 / 闪切 / 原生短镜
    for r in runs:
        L = r["len_frames"]
        ft = r["fragment_type"]
        shot_len = r["source_shot_len"]
        if L < min_frag and r["is_fragment"]:
            add_fail(r["index"], "SHORT_FRAGMENT",
                     "编辑截出短残片：成片镜头 %d 帧 < min_frag %d（源镜 shot%d 长 %d 帧，%s，仅取源帧 f%d–%d）"
                     % (L, min_frag, r["source_shot_index"], shot_len, ft,
                        r["source_start_frame"], r["source_end_frame_excl"] - 1),
                     "回退该残片到源镜边界或换用单镜：参见下方按段生成的边界/候选单镜建议")
        if L < min_gap and r["is_fragment"]:
            add_fail(r["index"], "FLASH_CUT",
                     "连切/闪切：成片镜头被两切点夹住仅 %d 帧 < min_gap %d（%s，源镜 shot%d 长 %d）"
                     % (L, min_gap, ft, r["source_shot_index"], shot_len),
                     "删除该残片或把切点对齐到源镜边界，使相邻切点间隔 ≥ %d 帧" % min_gap)
        if L < min_frag and r["is_full"]:
            add_warn(r["index"], "NATIVE_SHORT_SHOT",
                     "源镜原生短镜：整镜完整使用但源镜全长仅 %d 帧 < min_frag %d（需理由/白名单）" % (L, min_frag),
                     {"native_short": True})
        elif L < min_gap and r["is_full"]:
            add_warn(r["index"], "NATIVE_SHORT_SHOT",
                     "源镜原生短镜：整镜完整使用但源镜全长仅 %d 帧 < min_gap %d（需理由/白名单，不判编辑闪切）" % (L, min_gap),
                     {"native_short": True})

    # 2) O 段首尾残片 < min_gap
    for seg in seg_rows:
        if seg["type"] != "O" or not seg["pieces"]:
            continue
        for pos_name, pc in (("首", seg["pieces"][0]), ("尾", seg["pieces"][-1])):
            if pc["is_full"]:
                continue
            if pc["frames"] < min_gap:
                run_idx = pc["run_index"]
                r = runs[run_idx]
                if pos_name == "首":
                    if pc["fragment_type"] == "tail_fragment":
                        sug = ("%s 入点 f%d → 下一源镜 shot%d 首帧 f%d（删掉 %d 帧残片）"
                               % (seg["id"], seg["source_start_frame"],
                                  _next_shot_index(table, seg["ep"], pc["shot_index"]),
                                  pc["source_end_frame_excl"], pc["frames"]))
                    else:
                        sug = ("%s 入点回退到源镜 shot%d 首帧 f%d 或前移到下一镜首帧，去掉 %d 帧残片"
                               % (seg["id"], pc["shot_index"], pc["source_shot_start_frame"], pc["frames"]))
                else:
                    if pc["fragment_type"] == "head_fragment":
                        sug = ("%s 出口 f%d → 收到源镜 shot%d 首帧 f%d（删掉尾部 %d 帧残片；若需保留该镜则延长到镜尾 f%d）"
                               % (seg["id"], seg["source_end_frame_excl"], pc["shot_index"],
                                  pc["source_shot_start_frame"], pc["frames"], pc["source_shot_end_frame_excl"]))
                    else:
                        sug = ("%s 出口收到源镜 shot%d 尾帧后 f%d（去掉尾部 %d 帧残片）"
                               % (seg["id"], pc["shot_index"], pc["source_shot_end_frame_excl"], pc["frames"]))
                add_fail(run_idx, "O_BOUNDARY_FRAGMENT",
                         "O 段%s落在源镜残片且该残片 %d 帧 < min_gap %d（%s 源镜 shot%d 长 %d，%s）"
                         % (pos_name, pc["frames"], min_gap, seg["id"], pc["shot_index"],
                            pc["source_shot_len"], pc["fragment_type"]),
                         sug)

    # 3) N 段跨源镜：跨镜清单一律列出（按实际帧号算，不依赖 reason）
    n_cross = []
    for seg in seg_rows:
        if seg["type"] != "N":
            continue
        if len(seg["pieces"]) > 1:
            shots_list = [{
                "source_shot_index": pc["shot_index"],
                "source_start_frame": pc["source_start_frame"],
                "source_end_frame_excl": pc["source_end_frame_excl"],
                "frames": pc["frames"],
                "source_shot_len": pc["source_shot_len"],
                "fragment_type": pc["fragment_type"],
            } for pc in seg["pieces"]]
            short_runs = []
            for pc in seg["pieces"]:
                rr = runs[pc["run_index"]]
                if rr["len_frames"] < min_gap and rr["is_fragment"]:
                    short_runs.append({
                        "run_index": rr["index"],
                        "source_shot_index": rr["source_shot_index"],
                        "out_start_frame": rr["out_start_frame"],
                        "out_end_excl": rr["out_end_excl"],
                        "len_frames": rr["len_frames"],
                        "fragment_type": rr["fragment_type"],
                    })
            cand = nearest_single_shot_candidate(seg["ep"], seg["frames"], seg["source_start_frame"])
            rec = {
                "segment_id": seg["id"],
                "ep": seg["ep"],
                "out_start_frame": seg["out_start_frame"],
                "out_end_excl": seg["out_end_excl"],
                "frames": seg["frames"],
                "time_s": seg["time_s"],
                "source_start_frame": seg["source_start_frame"],
                "source_end_frame_excl": seg["source_end_frame_excl"],
                "shots": shots_list,
                "shot_count": len(shots_list),
                "short_fragment_runs": short_runs,
                "single_shot_candidate": cand,
            }
            n_cross.append(rec)
            if short_runs:
                for sr in short_runs:
                    add_fail(sr["run_index"], "N_CROSS_SHOT",
                             "N 段跨源镜产生 <min_gap 残片：%s 跨 %d 镜 %s，其中 shot%d 仅 %d 帧"
                             % (seg["id"], len(shots_list),
                                [p["shot_index"] for p in seg["pieces"]],
                                sr["source_shot_index"], sr["len_frames"]),
                             ("%s 改为单镜（需 ≥%d 帧）：%s；或收到源镜边界（注意 N 段长须 ≥ TTS+0.12s，不足则回改词/换镜）"
                              % (seg["id"], seg["frames"],
                                 _fmt_cand(cand) if cand else "同集无单镜可容纳，需跨集另选或回改词")))
            elif strict_n_single_shot:
                # 严格模式：任意跨镜 N 都 FAIL，锚到段首 run
                run_idx = seg["pieces"][0]["run_index"]
                add_fail(run_idx, "N_CROSS_SHOT_STRICT",
                         "N 段跨源镜（严格模式）：%s 跨 %d 镜 %s"
                         % (seg["id"], len(shots_list), [p["shot_index"] for p in seg["pieces"]]),
                         "%s 改为单镜（需 ≥%d 帧）：%s"
                         % (seg["id"], seg["frames"], _fmt_cand(cand) if cand else "同集无单镜可容纳"))
            else:
                warnings.append({
                    "code": "N_CROSS_SHOT_REVIEW",
                    "category": "n_cross_shot_review",
                    "out_start_frame": seg["out_start_frame"],
                    "out_end_excl": seg["out_end_excl"],
                    "time_s": seg["time_s"],
                    "len_frames": seg["frames"],
                    "segment_ids": [seg["id"]],
                    "ep": seg["ep"],
                    "source_shot_index": None,
                    "source_shot_len": None,
                    "fragment_type": None,
                    "message": ("N 段跨 %d 个源镜（%s）：%s；跨镜清单按实际帧号生成（不依赖 reason 文本），"
                                "各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）"
                                % (len(shots_list), seg["id"], [p["source_shot_index"] for p in shots_list])),
                    "shots": shots_list,
                    "single_shot_candidate": cand,
                })

    # 4) 其余短 run WARN（< min_run_warn 且未触发 FAIL）
    fail_run_indices = set(fail_map.keys())
    for r in runs:
        if r["len_frames"] < min_run_warn and r["index"] not in fail_run_indices:
            already = any(w.get("out_start_frame") == r["out_start_frame"] and w.get("code") == "NATIVE_SHORT_SHOT"
                          for w in warnings)
            if already:
                continue
            msg = ("成片镜头 %d 帧 < min_run_warn %d（规则 33 默认镜头 ≥1s 需理由；%s，段 %s）"
                   % (r["len_frames"], min_run_warn,
                      "源镜原生完整短镜" if r["is_full"] else ("%s 源镜 shot%d 长 %d" % (
                          r["fragment_type"], r["source_shot_index"], r["source_shot_len"])),
                      ",".join(r["segment_ids"])))
            add_warn(r["index"], "SHORT_RUN_WARN", msg, {"native_short": bool(r["is_full"])})

    # 5) 组装 fail items
    fail_items = []
    for run_idx in sorted(fail_map.keys()):
        fm = fail_map[run_idx]
        r = runs[run_idx]
        segs_for_item = []
        for sid in fm["related_segments"]:
            if sid not in segs_for_item:
                segs_for_item.append(sid)
        item = {
            "code": fm["codes"][0],
            "codes": fm["codes"],
            "severity": "FAIL",
            "message": "；".join(fm["messages"]),
            "messages": fm["messages"],
            "out_start_frame": r["out_start_frame"],
            "out_end_excl": r["out_end_excl"],
            "time_s": r["time_s"],
            "time_end_s": r["time_end_s"],
            "len_frames": r["len_frames"],
            "segment_ids": r["segment_ids"],
            "related_segment_ids": segs_for_item,
            "primary_segment": r["primary_segment"],
            "ep": r["ep"],
            "source_start_frame": r["source_start_frame"],
            "source_end_frame_excl": r["source_end_frame_excl"],
            "source_shot_index": r["source_shot_index"],
            "source_shot_start_frame": r["source_shot_start_frame"],
            "source_shot_end_frame_excl": r["source_shot_end_frame_excl"],
            "source_shot_len": r["source_shot_len"],
            "fragment_type": r["fragment_type"],
            "suggestions": fm["suggestions"],
            "run_index": run_idx,
        }
        cand_by_seg = {c["segment_id"]: c.get("single_shot_candidate") for c in n_cross}
        for sid in r["segment_ids"]:
            c = cand_by_seg.get(sid)
            if c:
                item["single_shot_candidate"] = c
                break
        if "single_shot_candidate" not in item:
            # 也允许对任意短残片给出当前段/相邻段单镜候选
            anchor_seg = seg_by_id.get(r["primary_segment"])
            if anchor_seg:
                cand = nearest_single_shot_candidate(anchor_seg["ep"], anchor_seg["frames"], anchor_seg["source_start_frame"])
                if cand:
                    item["single_shot_candidate"] = cand
        fail_items.append(item)

    # 6) 白名单匹配（禁止自动放行：仅显式且字段齐全条目命中才降级）
    allowed_items = []
    remaining_fails = []
    for item in fail_items:
        matched = None
        for al in valid_allow:
            if _allow_matches(al, item):
                matched = al
                break
        if matched:
            ai = dict(item)
            ai["severity"] = "ALLOWED"
            ai["status"] = "allowed"
            ai["allow"] = {
                "source": matched.get("_source"),
                "reason": matched["reason"],
                "reviewer": matched["reviewer"],
                "date": matched["date"],
                "out_frame": matched.get("out_frame"),
                "segment_id": matched.get("segment_id") or matched.get("seg_id") or matched.get("id"),
            }
            allowed_items.append(ai)
        else:
            remaining_fails.append(item)

    # 7) 短 run 总表（含 FAIL 与 WARN）供核对
    short_runs = []
    fail_idx_set = {x["run_index"] for x in fail_items}
    for r in runs:
        if r["len_frames"] < min_run_warn:
            short_runs.append({
                "run_index": r["index"],
                "out_start_frame": r["out_start_frame"],
                "out_end_excl": r["out_end_excl"],
                "len_frames": r["len_frames"],
                "time_s": r["time_s"],
                "segment_ids": r["segment_ids"],
                "ep": r["ep"],
                "source_shot_index": r["source_shot_index"],
                "source_shot_len": r["source_shot_len"],
                "fragment_type": r["fragment_type"],
                "status": "FAIL" if r["index"] in fail_idx_set else "WARN",
            })

    # 8) runs 输出
    out_runs = []
    for r in runs:
        rr = dict(r)
        rr["status"] = "FAIL" if r["index"] in fail_idx_set else ("WARN" if r["len_frames"] < min_run_warn else "OK")
        out_runs.append(rr)

    # 9) 失败汇总
    fail_count = len(remaining_fails)
    short_run_warn_count = sum(1 for w in warnings if w.get("category") == "short_run")
    n_cross_review_count = sum(1 for w in warnings if w.get("category") == "n_cross_shot_review")

    res = {
        "tool": TOOL_NAME,
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "params": {
            "fps": fps,
            "min_frag": min_frag,
            "min_gap": min_gap,
            "min_run_warn": min_run_warn,
            "strict_warn": bool(strict_warn),
            "strict_n_single_shot": bool(strict_n_single_shot),
        },
        "summary": {
            "edl_version": edl.get("version"),
            "drama": edl.get("drama"),
            "segment_count": len(edl.get("segments", [])),
            "run_count": len(runs),
            "total_frames": int(edl.get("total_frames", 0)),
            "duration_s": round(int(edl.get("total_frames", 0)) / fps, 2),
            "fail_count": fail_count,
            "allowed_count": len(allowed_items),
            "warn_count": len(warnings),
            "warn_short_run_count": short_run_warn_count,
            "warn_n_cross_review_count": n_cross_review_count,
            "short_run_lt_min_run_warn_count": len(short_runs),
            "n_cross_shot_segment_count": len(n_cross),
            "edl_error_count": len(errors),
            "passed": fail_count == 0 and len(errors) == 0 and not (strict_warn and len(warnings) > 0),
        },
        "fail_items": remaining_fails,
        "allowed_items": allowed_items,
        "warn_items": warnings,
        "ignored_allow_entries": invalid_allow,
        "n_cross_shot_segments": n_cross,
        "short_runs_lt_warn": short_runs,
        "runs": out_runs,
        "segments": seg_rows,
        "edl_errors": errors,
        "exit_code": 0 if (fail_count == 0 and len(errors) == 0 and not (strict_warn and len(warnings) > 0)) else 1,
    }
    return res


def _next_shot_index(table, ep, cur_idx):
    shots = table.get(ep, {}).get("shots", [])
    for i, sh in enumerate(shots):
        if sh["index"] == cur_idx and i + 1 < len(shots):
            return shots[i + 1]["index"]
    return cur_idx + 1


def _fmt_cand(c):
    if not c:
        return None
    return ("ep%02d shot%d [%d,%d) 长%d帧 → 取 f%d–%d"
            % (c["ep"], c["source_shot_index"], c["shot_start"], c["shot_end_excl"],
               c["shot_len"], c["suggest_start_frame"], c["suggest_end_frame_excl"] - 1))


# ----------------------------------------------------------------------------
# 视频独立复核（OpenCV 流式帧差）
# ----------------------------------------------------------------------------
def _probe_video_fps(path):
    """ffprobe 探测视频 fps（帮助与文档承诺的「视频探测」兜底）。失败返回 None。"""
    try:
        import subprocess
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=r_frame_rate,avg_frame_rate", "-of", "json", path],
                           capture_output=True, text=True, encoding="utf-8", errors="ignore")
        if r.returncode != 0:
            return None
        st = (json.loads(r.stdout or "{}").get("streams") or [{}])[0]
        for key in ("r_frame_rate", "avg_frame_rate"):
            v = st.get(key)
            if v and "/" in str(v):
                a, b = str(v).split("/", 1)
                try:
                    f = float(a) / float(b)
                except (ValueError, ZeroDivisionError):
                    continue
                if f > 0:
                    return f
    except Exception:
        return None
    return None


def _aspect_resize(path, base_area=108 * 192):
    """按源宽高比给等面积缩放尺寸（默认与 108x192 同像素量），避免把横屏源压成竖屏。"""
    w = h = 0
    try:
        import cv2
        cap = cv2.VideoCapture(path)
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        cap.release()
    except Exception:
        pass
    if w <= 0 or h <= 0:
        return 108, 192
    scale = math.sqrt(float(base_area) / float(w * h))
    return max(16, int(round(w * scale))), max(16, int(round(h * scale)))


def evaluate_video_cuts(predicted_cuts, detected_rows, transition_mad, min_gap=12,
                        stable_mad=6.0, strong_mad=35.0, strong_pct=45.0, cut_tol=0, fps=None):
    """纯逻辑：对账 EDL 预测切点 vs 视频检出候选切点。detected_rows: [{frame,mad,changed_pct}]"""
    if not fps:
        raise SystemExit("[连切短镜] evaluate_video_cuts 需要显式 fps（不再静默默认 24）")
    fps = float(fps)
    pred = sorted(set(int(x) for x in predicted_cuts))
    det = sorted(detected_rows, key=lambda x: x["frame"])
    matched, missing = [], []
    used_det = set()
    matched_map = {}
    for p in pred:
        best = None
        for i, d in enumerate(det):
            if i in used_det:
                continue
            if abs(d["frame"] - p) <= cut_tol:
                if best is None or abs(d["frame"] - p) < abs(det[best]["frame"] - p):
                    best = i
        if best is None:
            missing.append({"pred_frame": p, "reason": "not_detected_by_video_threshold"})
        else:
            used_det.add(best)
            d = det[best]
            matched_map[p] = d
            matched.append({
                "pred_frame": p,
                "detected_frame": d["frame"],
                "mad": d["mad"],
                "changed_pct": d["changed_pct"],
            })
    unexpected = []
    for i, d in enumerate(det):
        if i not in used_det:
            unexpected.append({
                "frame": d["frame"],
                "time_s": round(d["frame"] / fps, 3),
                "mad": d["mad"],
                "changed_pct": d["changed_pct"],
                "classification": "video_extra_peak_inside_run（多为源片内动作/软切；默认 WARN，需时看图复核）",
            })

    # 声明切点间距 < min_gap：EDL 侧已 FAIL，视频检出两端则补证
    declared_flash_pairs = []
    for a, b in zip(pred, pred[1:]):
        gap = b - a
        if 0 < gap < min_gap:
            da, db = matched_map.get(a), matched_map.get(b)
            declared_flash_pairs.append({
                "a_frame": a,
                "b_frame": b,
                "gap_frames": gap,
                "video_both_detected": bool(da and db),
                "a": da,
                "b": db,
                "judgement": "confirmed_by_video" if (da and db) else "video_not_both_detected_edl_still_fail",
            })

    # 未声明强稳定闪切对：两个未声明候选均为强峰、间距<min_gap、中间过渡帧稳定
    strong = [d for d in det if d["mad"] >= strong_mad and d["changed_pct"] >= strong_pct]
    unexpected_strong_frames = {d["frame"] for d in strong if d["frame"] not in matched_map}
    undeclared_flash_pairs = []
    for i in range(len(strong)):
        a = strong[i]
        if a["frame"] not in unexpected_strong_frames:
            continue
        for j in range(i + 1, min(i + 4, len(strong))):
            b = strong[j]
            if b["frame"] not in unexpected_strong_frames:
                continue
            gap = b["frame"] - a["frame"]
            if not (0 < gap < min_gap):
                continue
            interior = [transition_mad.get(f, 0.0) for f in range(a["frame"] + 1, b["frame"])]
            max_int = max(interior) if interior else 0.0
            if max_int <= stable_mad:
                undeclared_flash_pairs.append({
                    "a_frame": a["frame"],
                    "b_frame": b["frame"],
                    "gap_frames": gap,
                    "interior_max_mad": round(float(max_int), 2),
                    "a": a,
                    "b": b,
                })

    return {
        "predicted_cut_count": len(pred),
        "detected_candidate_count": len(det),
        "matched_count": len(matched),
        "missing_predicted": missing,
        "unexpected_candidates": unexpected,
        "declared_flash_pairs": declared_flash_pairs,
        "undeclared_flash_pairs": undeclared_flash_pairs,
        "matched": matched,
        "params": {
            "min_gap": min_gap,
            "cut_tol": cut_tol,
            "stable_mad": stable_mad,
            "strong_mad": strong_mad,
            "strong_pct": strong_pct,
        },
    }


def analyze_video(video_path, predicted_cuts, fps=None, min_gap=MIN_GAP,
                  resize_w=108, resize_h=192, vid_mad=25.0, vid_pct=25.0,
                  strong_mad=35.0, strong_pct=45.0, stable_mad=6.0,
                  crop_bottom_frac=0.0, cut_tol=0, max_frames=0):
    import cv2
    import numpy as np
    if not fps:
        raise SystemExit("[连切短镜] analyze_video 需要显式 fps（不再静默默认 24）")
    fps = float(fps)
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise RuntimeError("open video fail: %s" % video_path)
    prev = None
    transition_mad = {}
    detected_rows = []
    n = 0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        if crop_bottom_frac > 0:
            h = fr.shape[0]
            fr = fr[:max(1, int(h * (1.0 - crop_bottom_frac)))]
        g = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY)
        g = cv2.resize(g, (resize_w, resize_h), interpolation=cv2.INTER_AREA).astype(np.int16)
        if prev is not None:
            d = np.abs(g - prev)
            mad = float(d.mean())
            pct = float((d > 25).mean() * 100.0)
            transition_mad[n] = mad
            if mad >= vid_mad and pct >= vid_pct:
                detected_rows.append({
                    "frame": n,
                    "time_s": round(n / fps, 3),
                    "mad": round(mad, 2),
                    "changed_pct": round(pct, 2),
                })
        prev = g
        n += 1
        if max_frames and n >= max_frames:
            break
    cap.release()
    ev = evaluate_video_cuts(predicted_cuts, detected_rows, transition_mad, min_gap=min_gap,
                             stable_mad=stable_mad, strong_mad=strong_mad, strong_pct=strong_pct,
                             cut_tol=cut_tol, fps=fps)
    ev.update({
        "video": video_path,
        "decoded_frames": n,
        "detect_params": {
            "resize": [resize_w, resize_h],
            "gray_mad_threshold": vid_mad,
            "changed_pixel_pct_threshold": vid_pct,
            "changed_pixel_delta": 25,
            "crop_bottom_frac": crop_bottom_frac,
            "sensitivity_note": "降低 vid_mad/vid_pct 更敏感但动作误报增多；默认 25/25 在 1080x1920 24fps 母带实测可检出全部声明切点",
        },
        "transition_mad_count": len(transition_mad),
    })
    return ev


# ----------------------------------------------------------------------------
# Tiles
# ----------------------------------------------------------------------------
def _find_font(size=16):
    from PIL import ImageFont
    cands = [
        r"C:\Windows\Fonts\msyhbd.ttc",
        r"C:\Windows\Fonts\msyh.ttc",
        r"C:\Windows\Fonts\simhei.ttf",
    ]
    for p in cands:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _frame_label(f, runs):
    if not runs:
        return "ep? shot?"
    for r in runs:
        if r["out_start_frame"] <= f < r["out_end_excl"]:
            ep = r.get("ep")
            src_f = r["source_start_frame"] + (f - r["out_start_frame"])
            return "seg %s ep%02d f%d shot%s/%s" % (
                ",".join(r.get("segment_ids", [])), int(ep) if ep is not None else -1,
                src_f, r.get("source_shot_index"), r.get("source_shot_len"))
    return "between_runs"


def save_problem_tile(video_path, item, out_dir, fps=24, total_frames=None, pad=3, runs=None):
    """问题点前后各 pad 帧，270x480 逐帧 tile，PIL 存图（中文路径安全）。"""
    from PIL import Image, ImageDraw
    import cv2
    if not video_path or not os.path.exists(video_path):
        return None
    os.makedirs(out_dir, exist_ok=True)
    a = max(0, int(item["out_start_frame"]) - pad)
    b = int(item["out_end_excl"]) + pad
    if total_frames:
        b = min(b, total_frames)
    if b <= a:
        return None
    cap = cv2.VideoCapture(video_path)
    cap.set(cv2.CAP_PROP_POS_FRAMES, a)
    tiles = []
    for f in range(a, b):
        ok, fr = cap.read()
        if not ok:
            break
        rgb = cv2.cvtColor(cv2.resize(fr, (270, 480), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
        tiles.append((f, rgb))
    cap.release()
    if not tiles:
        return None
    font = _find_font(15)
    cols = min(5, len(tiles))
    rows = (len(tiles) + cols - 1) // cols
    cell_h = 480 + 34
    sheet = Image.new("RGB", (cols * 270, rows * cell_h), (235, 232, 228))
    dd = ImageDraw.Draw(sheet)
    seg_txt = ",".join(item.get("segment_ids") or [item.get("primary_segment") or "?"])
    for i, (f, rgb) in enumerate(tiles):
        x, y = (i % cols) * 270, (i // cols) * cell_h
        sheet.paste(Image.fromarray(rgb), (x, y))
        is_problem = item["out_start_frame"] <= f < item["out_end_excl"]
        label1 = "f%05d %.2fs %s" % (f, f / fps, "PROBLEM" if is_problem else "")
        label2 = _frame_label(f, runs) if runs else ("seg %s ep%02d shot%s" % (
            seg_txt, int(item.get("ep")) if item.get("ep") is not None else -1,
            item.get("source_shot_index") if item.get("source_shot_index") is not None else "?"))
        color = (200, 0, 0) if is_problem else (15, 15, 15)
        dd.text((x + 4, y + 480 + 2), label1, font=font, fill=color)
        dd.text((x + 4, y + 480 + 18), label2, font=font, fill=color)
    codes = "_".join(item.get("codes", [item.get("code", "issue")]))
    fname = "issue_%s_f%05d_f%05d_%s.jpg" % (seg_txt.replace(",", "-"), item["out_start_frame"],
                                             item["out_end_excl"], codes[:48])
    path = os.path.join(out_dir, fname)
    sheet.save(path, quality=86)
    return path


def save_tile_for_frame(video_path, frame, seg_txt, ep, out_dir, tag="video", pad=3, fps=24, total_frames=None):
    from PIL import Image, ImageDraw
    import cv2
    if not video_path or not os.path.exists(video_path):
        return None
    os.makedirs(out_dir, exist_ok=True)
    a = max(0, int(frame) - pad)
    b = int(frame) + pad + 1
    if total_frames:
        b = min(b, total_frames)
    cap = cv2.VideoCapture(video_path)
    cap.set(cv2.CAP_PROP_POS_FRAMES, a)
    tiles = []
    for f in range(a, b):
        ok, fr = cap.read()
        if not ok:
            break
        rgb = cv2.cvtColor(cv2.resize(fr, (270, 480), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
        tiles.append((f, rgb))
    cap.release()
    if not tiles:
        return None
    font = _find_font(15)
    sheet = Image.new("RGB", (len(tiles) * 270, 480 + 34), (235, 232, 228))
    dd = ImageDraw.Draw(sheet)
    for i, (f, rgb) in enumerate(tiles):
        sheet.paste(Image.fromarray(rgb), (i * 270, 0))
        dd.text((i * 270 + 4, 482), "f%05d %.2fs %s" % (f, f / fps, "PEAK" if f == frame else ""), font=font,
                fill=(200, 0, 0) if f == frame else (15, 15, 15))
        dd.text((i * 270 + 4, 498), "seg %s ep%02d" % (seg_txt, int(ep) if ep is not None else -1), font=font,
                fill=(15, 15, 15))
    path = os.path.join(out_dir, "video_%s_f%05d.jpg" % (tag, frame))
    sheet.save(path, quality=86)
    return path


# ----------------------------------------------------------------------------
# 汇总运行（EDL + 可选视频）
# ----------------------------------------------------------------------------
def run_check(edl_path, shot_table_path, video_path=None, out_path=None, tiles_dir=None,
              min_frag=MIN_FRAG, min_gap=MIN_GAP, min_run_warn=MIN_RUN_WARN,
              allow_file=None, no_video=False, strict_warn=False, strict_n_single_shot=False,
              tiles_for_warn=False, video_kwargs=None, fps=None):
    edl = _load_json(edl_path)
    shot_table = _load_json(shot_table_path)
    if not fps:
        fps = edl.get("fps") or _table_fps(_normalize_shot_table(shot_table))
    if not fps and video_path and not no_video and os.path.exists(video_path):
        fps = _probe_video_fps(video_path)
        if fps:
            print("[连切短镜] EDL 与镜头表都没有 fps，按视频探测 fps=%.3f" % fps, file=sys.stderr)
    rep = analyze_edl(edl, shot_table, fps=fps, min_frag=min_frag, min_gap=min_gap,
                      min_run_warn=min_run_warn, allow_file=allow_file, strict_warn=strict_warn,
                      strict_n_single_shot=strict_n_single_shot)
    rep["inputs"] = {
        "edl": os.path.abspath(edl_path),
        "shot_table": os.path.abspath(shot_table_path),
        "video": os.path.abspath(video_path) if video_path else None,
        "allow_file": os.path.abspath(allow_file) if allow_file else None,
    }

    # 输出目录默认：EDL 所在工作区/审核 下
    if not out_path:
        edl_abs = os.path.abspath(edl_path)
        ws = os.path.dirname(os.path.dirname(edl_abs))
        out_path = os.path.join(ws, "审核", "连切短镜检查.json")
    out_path = os.path.abspath(out_path)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    if not tiles_dir:
        tiles_dir = os.path.join(os.path.dirname(out_path), "连切短镜检查_tiles")
    tiles_dir = os.path.abspath(tiles_dir)

    fps = float(rep["params"]["fps"])
    # 视频独立复核
    vres = {"checked": False}
    if video_path and not no_video:
        if not os.path.exists(video_path):
            raise RuntimeError("video not found: %s" % video_path)
        pred_cuts = [r["out_start_frame"] for r in rep["runs"][1:]]
        rw, rh = _aspect_resize(video_path)
        kw = dict(resize_w=rw, resize_h=rh, vid_mad=25.0, vid_pct=25.0,
                  strong_mad=35.0, strong_pct=45.0, stable_mad=6.0,
                  crop_bottom_frac=0.0, cut_tol=0)
        if video_kwargs:
            kw.update(video_kwargs)
        ev = analyze_video(video_path, pred_cuts, fps=fps, min_gap=min_gap, **kw)
        ev["checked"] = True
        # 视频双证补充：声明闪切对若视频两端均检出，在对应 EDL fail item 上标记
        confirmed_pairs = [p for p in ev["declared_flash_pairs"] if p["video_both_detected"]]
        for fi in rep["fail_items"]:
            for p in confirmed_pairs:
                if p["a_frame"] == fi["out_start_frame"] and p["b_frame"] == fi["out_end_excl"]:
                    fi["video_confirmed"] = True
                    fi["video_pair"] = p
        # 视频侧硬 FAIL：声明对双检（EDL 已 FAIL 时只作补证，不重复计条）；未声明强稳定闪切对判 FAIL
        v_fail = []
        for p in ev["undeclared_flash_pairs"]:
            v_fail.append({
                "code": "VIDEO_UNDECLARED_FLASH",
                "codes": ["VIDEO_UNDECLARED_FLASH"],
                "severity": "FAIL",
                "message": ("视频检出未声明闪切：f%d→f%d 间隔 %d 帧 < min_gap %d（两峰均强且中间过渡稳定 max_mad=%.2f）"
                            % (p["a_frame"], p["b_frame"], p["gap_frames"], min_gap, p["interior_max_mad"])),
                "out_start_frame": p["a_frame"],
                "out_end_excl": p["b_frame"],
                "time_s": round(p["a_frame"] / fps, 2),
                "len_frames": p["gap_frames"],
                "segment_ids": [],
                "ep": None,
                "source_shot_index": None,
                "video_pair": p,
                "suggestions": ["核对成片该处是否编辑/编码插入未声明帧；如为源片动作误报请人工看图后调阈值或加白名单"],
                "run_index": None,
            })
        if v_fail:
            rep["fail_items"].extend(v_fail)
        ev["video_fail_items"] = v_fail
        vres = ev
    rep["video_check"] = vres

    # tiles：每个 FAIL 问题点（含 allowed 原问题）生成 270px 逐帧 tile；可选 WARN
    tile_dir_issue = os.path.join(tiles_dir, "issues")
    total_frames = rep["summary"]["total_frames"]
    tb = vres.get("detected_frames") if isinstance(vres, dict) else None
    for fi in rep["fail_items"]:
        tp = None
        if not no_video and video_path:
            tp = save_problem_tile(video_path, fi, tile_dir_issue, fps=fps, total_frames=total_frames,
                                   runs=rep.get("runs"))
        fi["tile_270px"] = tp
        fi["tile_rel"] = os.path.relpath(tp, os.path.dirname(out_path)) if tp else None
    for ai in rep.get("allowed_items", []):
        tp = None
        if not no_video and video_path:
            tp = save_problem_tile(video_path, ai, tile_dir_issue, fps=fps, total_frames=total_frames,
                                   runs=rep.get("runs"))
        ai["tile_270px"] = tp
        ai["tile_rel"] = os.path.relpath(tp, os.path.dirname(out_path)) if tp else None
    if tiles_for_warn and not no_video and video_path:
        tw_dir = os.path.join(tiles_dir, "warns")
        for wi in rep.get("warn_items", []):
            if wi.get("out_start_frame") is None:
                continue
            pseudo = dict(wi)
            pseudo["codes"] = [wi.get("code", "WARN")]
            tp = save_problem_tile(video_path, pseudo, tw_dir, fps=fps, total_frames=total_frames,
                                   runs=rep.get("runs"))
            wi["tile_270px"] = tp
    # 视频未声明切点 tile（强峰或未声明闪切对）
    if vres.get("checked"):
        for vf in vres.get("video_fail_items", []):
            tp = None
            if video_path:
                tp = save_tile_for_frame(video_path, vf["out_start_frame"], "VIDEO", vf.get("ep"),
                                         os.path.join(tiles_dir, "video"), tag="vfail", fps=fps,
                                         total_frames=total_frames)
            vf["tile_270px"] = tp

    rep["params"].update({
        "min_frag": min_frag, "min_gap": min_gap, "min_run_warn": min_run_warn,
        "strict_warn": strict_warn, "strict_n_single_shot": strict_n_single_shot,
        "no_video": bool(no_video or not video_path),
    })
    # 重新计算汇总 passed
    fail_count = len(rep["fail_items"])
    rep["summary"]["fail_count"] = fail_count
    rep["summary"]["video_checked"] = bool(vres.get("checked"))
    rep["summary"]["video_fail_count"] = len(vres.get("video_fail_items", [])) if vres.get("checked") else 0
    rep["summary"]["passed"] = (fail_count == 0 and len(rep.get("edl_errors", [])) == 0
                                and not (strict_warn and len(rep.get("warn_items", [])) > 0))
    rep["exit_code"] = 0 if rep["summary"]["passed"] else 1
    rep["tiles_dir"] = tiles_dir
    rep["out_path"] = out_path

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(rep, f, ensure_ascii=False, indent=2)
    md_path = os.path.splitext(out_path)[0] + ".md"
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(render_markdown(rep))
    rep["md_path"] = md_path
    return rep


def render_markdown(rep):
    s = rep["summary"]
    p = rep["params"]
    lines = []
    lines.append("# 连切/短镜/闪切检查报告（%s）" % rep.get("tool", TOOL_NAME))
    lines.append("")
    lines.append("- 时间：%s" % rep.get("time"))
    lines.append("- EDL：`%s`" % (rep.get("inputs", {}).get("edl")))
    lines.append("- 镜头表：`%s`" % (rep.get("inputs", {}).get("shot_table")))
    lines.append("- 视频：`%s`" % (rep.get("inputs", {}).get("video")))
    lines.append("- 阈值：min_frag=%d, min_gap=%d, min_run_warn=%d, strict_warn=%s, strict_n_single_shot=%s"
                 % (p.get("min_frag"), p.get("min_gap"), p.get("min_run_warn"),
                    p.get("strict_warn"), p.get("strict_n_single_shot")))
    lines.append("")
    lines.append("## 判定汇总")
    lines.append("")
    lines.append("- **结论：%s**（exit=%s）" % ("PASS" if s.get("passed") else "FAIL", rep.get("exit_code", "?")))
    lines.append("- 段数 %d / 成片镜头 run 数 %d / 总帧 %d（%.2fs @%.3gfps）"
                 % (s.get("segment_count", 0), s.get("run_count", 0), s.get("total_frames", 0),
                    s.get("duration_s", 0), p.get("fps", 24)))
    lines.append("- FAIL %d 条；可放行白名单 %d 条；WARN %d 条（短 run<%.0f帧：%d；N 跨镜复核：%d）；<min_run_warn 镜头合计 %d 条"
                 % (s.get("fail_count", 0), s.get("allowed_count", 0), s.get("warn_count", 0),
                    p.get("min_run_warn", 24), s.get("warn_short_run_count", 0),
                    s.get("warn_n_cross_review_count", 0), s.get("short_run_lt_min_run_warn_count", 0)))
    lines.append("- N 段跨源镜 %d 段；EDL 结构错误 %d 条" % (s.get("n_cross_shot_segment_count", 0),
                                                         s.get("edl_error_count", 0)))
    lines.append("")
    lines.append("## FAIL 失败项与修正建议")
    lines.append("")
    if not rep.get("fail_items"):
        lines.append("（无）")
    for i, it in enumerate(rep.get("fail_items", []), 1):
        lines.append("### F%02d %s ｜ %s ｜ 段 %s"
                     % (i, ",".join(it.get("codes", [])), it.get("message", ""), ",".join(it.get("segment_ids", []))))
        lines.append("- out 帧 `%s–%s`（%s s，%s 帧）；ep%02d 源帧 f%s–%s；源镜 shot%s（长 %s，%s）"
                     % (it.get("out_start_frame"), it.get("out_end_excl"), it.get("time_s"),
                        it.get("len_frames"), int(it.get("ep", -1)) if it.get("ep") is not None else -1,
                        it.get("source_start_frame"), it.get("source_end_frame_excl"),
                        it.get("source_shot_index"), it.get("source_shot_len"), it.get("fragment_type")))
        for sg in it.get("suggestions", []):
            lines.append("- 建议：%s" % sg)
        if it.get("single_shot_candidate"):
            lines.append("- 自动候选单镜：%s" % _fmt_cand(it["single_shot_candidate"]))
        if it.get("video_confirmed"):
            lines.append("- 视频复核：该闪切对两端均在成片检出（双证）")
        if it.get("tile_270px"):
            lines.append("- 270px tile：`%s`" % it.get("tile_270px"))
        lines.append("")
    if rep.get("allowed_items"):
        lines.append("## 白名单放行（显式条目，禁止自动放行）")
        lines.append("")
        for it in rep["allowed_items"]:
            al = it.get("allow", {})
            lines.append("- %s ｜ 段 %s ｜ out %s–%s ｜ 理由：%s ｜ 审核人：%s ｜ 日期：%s"
                         % (",".join(it.get("codes", [])), ",".join(it.get("segment_ids", [])),
                            it.get("out_start_frame"), it.get("out_end_excl"),
                            al.get("reason"), al.get("reviewer"), al.get("date")))
        lines.append("")
    if rep.get("ignored_allow_entries"):
        lines.append("## 无效/忽略的白名单条目")
        lines.append("")
        for e in rep["ignored_allow_entries"]:
            lines.append("- %s" % json.dumps(e, ensure_ascii=False)[:300])
        lines.append("")
    lines.append("## WARN/需理由项")
    lines.append("")
    if not rep.get("warn_items"):
        lines.append("（无）")
    for i, w in enumerate(rep.get("warn_items", []), 1):
        lines.append("- W%02d [%s] out %s–%s（%s 帧，%s s，段 %s，ep%s shot%s/%s，%s）：%s"
                     % (i, w.get("code"), w.get("out_start_frame"), w.get("out_end_excl"),
                        w.get("len_frames"), w.get("time_s"), ",".join(w.get("segment_ids") or []),
                        w.get("ep"), w.get("source_shot_index"), w.get("source_shot_len"),
                        w.get("fragment_type"), w.get("message")))
    lines.append("")
    lines.append("## <min_run_warn 成片镜头清单（含 FAIL 与 WARN，便于核对）")
    lines.append("")
    lines.append("| # | out 起-止 | 帧数 | 时间s | 段 | ep | shot/长 | 类型 | 状态 |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    for r in rep.get("short_runs_lt_warn", []):
        lines.append("| %s | %s–%s | %d | %.2f | %s | ep%02d | shot%s/%s | %s | %s |"
                     % (r.get("run_index"), r.get("out_start_frame"), r.get("out_end_excl"),
                        r.get("len_frames"), r.get("time_s"), ",".join(r.get("segment_ids", [])),
                        r.get("ep"), r.get("source_shot_index"), r.get("source_shot_len"),
                        r.get("fragment_type"), r.get("status")))
    lines.append("")
    lines.append("## N 段跨源镜清单（按实际帧号计算，不依赖 reason 文本）")
    lines.append("")
    if not rep.get("n_cross_shot_segments"):
        lines.append("（无）")
    for c in rep.get("n_cross_shot_segments", []):
        lines.append("- %s out %s–%s（%s 帧）ep%02d 源 f%s–%s：跨 %d 镜 %s；短残片 run：%s；单镜候选：%s"
                     % (c["segment_id"], c["out_start_frame"], c["out_end_excl"], c["frames"],
                        c["ep"], c["source_start_frame"], c["source_end_frame_excl"],
                        c["shot_count"], [sh["source_shot_index"] for sh in c["shots"]],
                        [sr["len_frames"] for sr in c["short_fragment_runs"]],
                        _fmt_cand(c.get("single_shot_candidate"))))
    lines.append("")
    v = rep.get("video_check") or {}
    lines.append("## 视频独立复核（OpenCV 帧差）")
    lines.append("")
    if not v.get("checked"):
        lines.append("（未执行视频复核：--no-video 或未提供视频）")
    else:
        dp = v.get("detect_params", {})
        lines.append("- 解码帧数 %s；参数：%s；预测切点 %d，检出候选 %d，匹配 %d"
                     % (v.get("decoded_frames"), json.dumps(dp, ensure_ascii=False),
                        v.get("predicted_cut_count", 0), v.get("detected_candidate_count", 0),
                        v.get("matched_count", 0)))
        lines.append("- 漏检预测切点 %d；视频多出候选切点 %d（默认 WARN，视频侧误报不单独判 FAIL）"
                     % (len(v.get("missing_predicted", [])), len(v.get("unexpected_candidates", []))))
        if v.get("missing_predicted"):
            lines.append("- 漏检：%s" % json.dumps(v["missing_predicted"][:20], ensure_ascii=False))
        if v.get("unexpected_candidates"):
            lines.append("- 多出候选（前30）：%s" % json.dumps(v["unexpected_candidates"][:30], ensure_ascii=False))
        lines.append("- 声明闪切对（预测切点间距<min_gap）：%d 条" % len(v.get("declared_flash_pairs", [])))
        for p in v.get("declared_flash_pairs", []):
            lines.append("  - f%s→f%s gap=%s 视频双检=%s [%s]"
                         % (p["a_frame"], p["b_frame"], p["gap_frames"], p["video_both_detected"], p["judgement"]))
        if v.get("undeclared_flash_pairs"):
            lines.append("- 未声明强稳定闪切对：%s"
                         % json.dumps(v["undeclared_flash_pairs"], ensure_ascii=False))
        else:
            lines.append("- 未声明强稳定闪切对：0")
    lines.append("")
    lines.append("## 全片成片镜头 run 表（%d 条）" % len(rep.get("runs", [])))
    lines.append("")
    lines.append("| # | out 起-止 | 帧数 | 时间s | 段 | ep | 源帧起-止 | 源镜/长 | fragment_type | 状态 |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|")
    for r in rep.get("runs", []):
        lines.append("| %s | %s–%s | %s | %s | %s | ep%02d | f%s–%s | shot%s/%s | %s | %s |"
                     % (r.get("index"), r.get("out_start_frame"), r.get("out_end_excl"),
                        r.get("len_frames"), r.get("time_s"), ",".join(r.get("segment_ids", [])),
                        r.get("ep"), r.get("source_start_frame"), r.get("source_end_frame_excl"),
                        r.get("source_shot_index"), r.get("source_shot_len"),
                        r.get("fragment_type"), r.get("status")))
    lines.append("")
    return "\n".join(lines) + "\n"


# ----------------------------------------------------------------------------
# selftest（纯逻辑，不读视频/不触碰工作区）
# ----------------------------------------------------------------------------
def selftest(verbose=True):
    shots = [
        {"index": 0, "start_frame": 0, "end_frame_excl": 30},    # 30
        {"index": 1, "start_frame": 30, "end_frame_excl": 60},   # 30
        {"index": 2, "start_frame": 60, "end_frame_excl": 70},   # 10 原生短镜
        {"index": 3, "start_frame": 70, "end_frame_excl": 100},  # 30
        {"index": 4, "start_frame": 100, "end_frame_excl": 160}, # 60
        {"index": 5, "start_frame": 160, "end_frame_excl": 220}, # 60
    ]
    shot_table = {"ep01": {"ep": 1, "total_frames": 220, "shots": shots}}

    def mkseg(sid, typ, out0, ep, S, E):
        return {"id": sid, "type": typ, "out_start_frame": out0, "frames": E - S,
                "source": {"ep": ep, "start_frame": S, "end_frame_excl": E}}

    def run_case(name, segs, **kw):
        total = sum(int(x["frames"]) for x in segs)
        edl = {"version": "selftest", "drama": "selftest", "fps": 24, "total_frames": total,
               "segments": segs}
        rep = analyze_edl(edl, shot_table, **kw)
        if verbose:
            print("[selftest] %-42s fails=%d allowed=%d warns=%d codes=%s"
                  % (name, len(rep["fail_items"]), len(rep["allowed_items"]), len(rep["warn_items"]),
                     [x["codes"] for x in rep["fail_items"]]))
        return rep

    results = []

    def expect(name, cond, detail=""):
        results.append((name, bool(cond), detail))
        if verbose:
            print("  %s %s %s" % ("PASS" if cond else "FAIL", name, detail if not cond else ""))

    # 1 完整单镜（30 帧）：无 FAIL 无 WARN
    rep = run_case("A_full_single_shot", [mkseg("N001", "N", 0, 1, 0, 30)])
    expect("A no fail", len(rep["fail_items"]) == 0, str(rep["fail_items"]))
    expect("A no warn", len(rep["warn_items"]) == 0, str(rep["warn_items"]))
    expect("A run full", rep["runs"][0]["fragment_type"] == "full")

    # 2 连续跨段同镜衔接合并（15+15→完整 30 帧 run）
    rep = run_case("B_merge_across_segments", [
        mkseg("N001", "N", 0, 1, 70, 85),
        mkseg("N002", "N", 15, 1, 85, 100),
    ])
    expect("B merged to 1 run", len(rep["runs"]) == 1, "runs=%d" % len(rep["runs"]))
    expect("B merged full 30", rep["runs"] and rep["runs"][0]["len_frames"] == 30
           and rep["runs"][0]["fragment_type"] == "full")
    expect("B no fail/warn", len(rep["fail_items"]) == 0 and len(rep["warn_items"]) == 0)

    # 3 O 段头 1 帧残片（长源镜尾部 1 帧）
    rep = run_case("C_O_head_1frame", [mkseg("O001", "O", 0, 1, 99, 130)])
    codes = set(x for fi in rep["fail_items"] for x in fi["codes"])
    expect("C fail", len(rep["fail_items"]) == 1)
    expect("C codes O_BOUNDARY+SHORT+FLASH",
           {"O_BOUNDARY_FRAGMENT", "SHORT_FRAGMENT", "FLASH_CUT"} <= codes, str(codes))
    expect("C suggestion points to next shot f100",
           any("f100" in s or "下一源镜" in s for s in rep["fail_items"][0]["suggestions"]),
           str(rep["fail_items"][0]["suggestions"]))

    # 4 N 段跨镜短尾残片（30+5）
    rep = run_case("D_N_cross_short_tail", [mkseg("N001", "N", 0, 1, 70, 105)])
    codes = set(x for fi in rep["fail_items"] for x in fi["codes"])
    expect("D fail", len(rep["fail_items"]) >= 1)
    expect("D N_CROSS_SHOT+SHORT+FLASH",
           {"N_CROSS_SHOT", "SHORT_FRAGMENT", "FLASH_CUT"} <= codes, str(codes))
    expect("D n_cross list has 1", len(rep["n_cross_shot_segments"]) == 1)
    expect("D n_cross shot indices [3,4]",
           [x["source_shot_index"] for x in rep["n_cross_shot_segments"][0]["shots"]] == [3, 4],
           str(rep["n_cross_shot_segments"][0]["shots"]))

    # 5 原生完整短镜（10 帧）：WARN 不 FAIL
    rep = run_case("E_native_short_full_shot", [mkseg("O001", "O", 0, 1, 60, 70)])
    expect("E no fail", len(rep["fail_items"]) == 0, str(rep["fail_items"]))
    expect("E warn NATIVE_SHORT_SHOT", any(w["code"] == "NATIVE_SHORT_SHOT" for w in rep["warn_items"]),
           str(rep["warn_items"]))
    expect("E strict_warn fails", run_case("E2 strict", [mkseg("O001", "O", 0, 1, 60, 70)],
                                          strict_warn=True)["summary"]["passed"] is False)

    # 6 残片 10 帧：>=min_frag 但 <min_gap → FLASH_CUT FAIL（无 SHORT_FRAGMENT）
    rep = run_case("F_fragment_10f_between_8_12", [mkseg("O001", "O", 0, 1, 100, 110)])
    codes = set(x for fi in rep["fail_items"] for x in fi["codes"])
    expect("F FLASH_CUT only", codes == {"O_BOUNDARY_FRAGMENT", "FLASH_CUT"} or
           ("FLASH_CUT" in codes and "SHORT_FRAGMENT" not in codes), str(codes))

    # 7 白名单：缺字段无效不放行；字段齐全才 allowed
    segs = [mkseg("O001", "O", 0, 1, 99, 130)]
    edl = {"version": "selftest", "fps": 24, "total_frames": 31, "segments": segs,
           "short_cut_allow": [{"out_frame": 0, "segment_id": "O001", "reason": "测试", "reviewer": "u"}]}
    rep_bad = analyze_edl(edl, shot_table)
    expect("G incomplete allow ignored",
           len(rep_bad["fail_items"]) == 1 and len(rep_bad["ignored_allow_entries"]) == 1)
    edl["short_cut_allow"] = [{"out_frame": 0, "segment_id": "O001", "reason": "测试保留",
                                "reviewer": "测试人", "date": "2026-12-18"}]
    rep_ok = analyze_edl(edl, shot_table)
    expect("G complete allow downgrades",
           len(rep_ok["fail_items"]) == 0 and len(rep_ok["allowed_items"]) == 1
           and rep_ok["summary"]["passed"] is True)
    # 段 id 不匹配不放行
    edl["short_cut_allow"] = [{"out_frame": 0, "segment_id": "O999", "reason": "x",
                                "reviewer": "y", "date": "2026-12-18"}]
    rep_wrong = analyze_edl(edl, shot_table)
    expect("G wrong segment allow not applied", len(rep_wrong["fail_items"]) == 1)

    # 8 多镜 N（两份均 >=min_gap 片段）：默认 WARN 清单，严格模式 FAIL
    segs = [mkseg("N001", "N", 0, 1, 0, 55)]  # shot0 30 + shot1 25，均>=24? 例中 25>=24 无 WARN short
    rep_n = run_case("H_n_cross_long_pieces_default", segs)
    expect("H default no fail", len(rep_n["fail_items"]) == 0, str(rep_n["fail_items"]))
    expect("H listed n_cross", len(rep_n["n_cross_shot_segments"]) == 1)
    expect("H review warn", any(w["code"] == "N_CROSS_SHOT_REVIEW" for w in rep_n["warn_items"]))
    rep_ns = run_case("H2 strict_n", segs, strict_n_single_shot=True)
    expect("H strict N single shot fails",
           any("N_CROSS_SHOT_STRICT" in fi["codes"] for fi in rep_ns["fail_items"]))

    # 9 O 段尾 6 帧残片
    rep = run_case("I_O_tail_6frame", [mkseg("O001", "O", 0, 1, 100, 114)])  # shot4 100..160 head 14? 需 <12: 取6
    rep6 = run_case("I2_O_tail_6frame_exact", [mkseg("O001", "O", 0, 1, 100, 106)])
    codes = set(x for fi in rep6["fail_items"] for x in fi["codes"])
    expect("I O tail 6 fail", {"O_BOUNDARY_FRAGMENT", "SHORT_FRAGMENT", "FLASH_CUT"} <= codes, str(codes))
    expect("I suggestion trim exit to f100",
           any("f100" in s for s in rep6["fail_items"][0]["suggestions"]),
           str(rep6["fail_items"][0]["suggestions"]))

    # 3) selftest：EDL 无 fps 时取镜头表 fps；视频候选 time 用解析出的 fps
    edl_no_fps = {"version": "selftest", "total_frames": 30,
                  "segments": [mkseg("N001", "N", 0, 1, 0, 30)]}
    tbl25 = {"ep01": {"ep": 1, "fps": 25.0, "total_frames": 220, "shots": shots}}
    rep25 = analyze_edl(edl_no_fps, tbl25)
    expect("L fps from shot table 25", abs(rep25["params"]["fps"] - 25.0) < 1e-6, rep25["params"]["fps"])
    det25 = [{"frame": 50, "mad": 60.0, "changed_pct": 70.0}]
    ev25 = evaluate_video_cuts([], det25, {}, fps=25.0)
    expect("M unexpected candidate time uses fps=25", abs(ev25["unexpected_candidates"][0]["time_s"] - 2.0) < 1e-6,
           ev25["unexpected_candidates"])
    # 10 视频切点对账纯逻辑
    det = [{"frame": 100, "mad": 80.0, "changed_pct": 80.0},
           {"frame": 101, "mad": 70.0, "changed_pct": 75.0}]
    ev = evaluate_video_cuts([100, 101], det, {100: 80.0, 101: 70.0}, min_gap=12, fps=24.0)
    expect("J declared flash pair detected",
           len(ev["declared_flash_pairs"]) == 1 and ev["declared_flash_pairs"][0]["video_both_detected"])
    # 未声明强稳定闪切：两峰 500/505，中间过渡低
    det2 = [{"frame": 500, "mad": 55.0, "changed_pct": 65.0},
            {"frame": 505, "mad": 52.0, "changed_pct": 61.0}]
    tm = {500: 55.0, 501: 1.0, 502: 0.5, 503: 2.0, 504: 1.0, 505: 52.0}
    ev2 = evaluate_video_cuts([100], det2, tm, min_gap=12, fps=24.0)
    expect("K undeclared stable flash pair fails",
           len(ev2["undeclared_flash_pairs"]) == 1, str(ev2))
    # 运动连拍：中间过渡帧高 → 不算闪切
    det3 = [{"frame": 500, "mad": 55.0, "changed_pct": 65.0},
            {"frame": 502, "mad": 52.0, "changed_pct": 61.0}]
    tm3 = {500: 55.0, 501: 40.0, 502: 52.0}
    ev3 = evaluate_video_cuts([100], det3, tm3, min_gap=12, fps=24.0)
    expect("K motion burst not flash", len(ev3["undeclared_flash_pairs"]) == 0, str(ev3))

    ok = all(x[1] for x in results)
    if verbose:
        print("[selftest] %d checks -> %s" % (len(results), "ALL PASS" if ok else "FAILED"))
    return ok, results


# ----------------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------------
def main(argv=None):
    ap = argparse.ArgumentParser(description="通用检查器：EDL+镜头表连切/短镜/闪切检查（可选视频独立帧差复核）")
    ap.add_argument("--edl", help="EDL 决策 JSON")
    ap.add_argument("--shot-table", help="索引/镜头表.json")
    ap.add_argument("--video", default=None, help="clean 母带或成片 mp4（可选，提供则做视频独立复核与 tile）")
    ap.add_argument("--out", default=None, help="报告 JSON 输出路径（默认 EDL 所在工作区 审核/连切短镜检查.json）")
    ap.add_argument("--tiles-dir", default=None, help="tile 输出目录（默认报告同目录 连切短镜检查_tiles/）")
    ap.add_argument("--allow-file", default=None, help="白名单 JSON（也可写在 EDL 的 short_cut_allow/allow 字段）")
    ap.add_argument("--min-frag", type=int, default=MIN_FRAG)
    ap.add_argument("--min-gap", type=int, default=MIN_GAP)
    ap.add_argument("--min-run-warn", type=int, default=MIN_RUN_WARN)
    ap.add_argument("--fps", type=float, default=None, help="帧率（默认 EDL.fps > 镜头表 fps > 视频探测）")
    ap.add_argument("--no-video", action="store_true", help="不执行视频复核（只做 EDL+镜头表硬门）")
    ap.add_argument("--strict-warn", action="store_true", help="WARN 也判 FAIL（exit≠0）")
    ap.add_argument("--strict-n-single-shot", action="store_true", help="任意 N 段跨源镜都 FAIL")
    ap.add_argument("--tiles-for-warn", action="store_true", help="为 WARN 也生成 270px tile")
    ap.add_argument("--vid-mad", type=float, default=25.0, help="视频帧差候选切点灰度 MAD 阈值（默认25）")
    ap.add_argument("--vid-pct", type=float, default=25.0, help="视频帧差变化像素占比阈值%%（默认25）")
    ap.add_argument("--vid-strong-mad", type=float, default=35.0)
    ap.add_argument("--vid-strong-pct", type=float, default=45.0)
    ap.add_argument("--vid-stable-mad", type=float, default=6.0)
    ap.add_argument("--vid-cut-tol", type=int, default=0, help="视频检出切点与 EDL 预测切点匹配容差帧（默认0）")
    ap.add_argument("--vid-crop-bottom", type=float, default=0.0,
                    help="视频复核忽略底部比例（默认0；有烧录/叠加字幕时可设 0.40 避开字幕带）")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest:
        ok, _ = selftest(verbose=True)
        return 0 if ok else 1
    if not args.edl or not args.shot_table:
        ap.error("需要 --edl 与 --shot-table（或使用 --selftest）")
    try:
        rep = run_check(
            args.edl, args.shot_table, video_path=args.video, out_path=args.out,
            tiles_dir=args.tiles_dir, min_frag=args.min_frag, min_gap=args.min_gap,
            min_run_warn=args.min_run_warn, allow_file=args.allow_file, no_video=args.no_video,
            strict_warn=args.strict_warn, strict_n_single_shot=args.strict_n_single_shot,
            tiles_for_warn=args.tiles_for_warn, fps=args.fps,
            video_kwargs={"vid_mad": args.vid_mad, "vid_pct": args.vid_pct,
                          "strong_mad": args.vid_strong_mad, "strong_pct": args.vid_strong_pct,
                          "stable_mad": args.vid_stable_mad, "cut_tol": args.vid_cut_tol,
                          "crop_bottom_frac": args.vid_crop_bottom},
        )
    except Exception as e:
        print("ERROR: %r" % (e,), file=sys.stderr)
        return 2
    s = rep["summary"]
    print("CUT_SHORT_CHECK %s exit=%d fails=%d allowed=%d warns=%d runs=%d out=%s md=%s"
          % ("PASS" if rep["summary"]["passed"] else "FAIL", rep["exit_code"], s["fail_count"],
             s["allowed_count"], s["warn_count"], s["run_count"], rep["out_path"], rep.get("md_path")))
    for i, fi in enumerate(rep["fail_items"], 1):
        print("  FAIL F%02d [%s] out %s-%s (%s frames, %.2fs) seg=%s ep%s shot%s/%s %s"
              % (i, ",".join(fi["codes"]), fi["out_start_frame"], fi["out_end_excl"], fi["len_frames"],
                 fi["time_s"], ",".join(fi["segment_ids"]), fi.get("ep"), fi.get("source_shot_index"),
                 fi.get("source_shot_len"), fi.get("fragment_type")))
        for sg in fi.get("suggestions", []):
            print("       suggestion: %s" % sg)
    return rep["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
