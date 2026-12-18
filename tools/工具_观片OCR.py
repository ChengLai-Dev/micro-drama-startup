# -*- coding: utf-8 -*-
"""工具_观片OCR.py — 观片辅助 OCR 通用入口（阶段 2 观片/字幕核对；GPU 默认，禁止裸写临时脚本）

规则依据：AGENTS 阶段 2「OCR/扫描必须走 GPU」、references\\04 §4.1/§4.5/§4.6。
子 Agent 核对原片烧录字幕/画面文字时一律调用本工具，禁止再在 temp 里自写 RapidOCR 临时脚本。

用法（一次只跑一集，串行；多集请循环调用，禁止并行）：
  python tools\\工具_观片OCR.py --drama-dir 工作区\\月薪八千被嫌弃 --ep 14 --ranges 0-5,15-24
  python tools\\工具_观片OCR.py --drama-dir 工作区\\月薪八千被嫌弃 --ep 14 --start 65 --end 75 --fps-sample 2
  python tools\\工具_观片OCR.py --drama-dir 工作区\\月薪八千被嫌弃 --ep 14 --ranges 0-3 --roi 0.44:0.56 --json
  python tools\\工具_观片OCR.py --drama-dir 工作区\\月薪八千被嫌弃 --ep 14 --start 12 --end 13 --device cpu   # 仅显式调试，强制4线程

行为：
  - 默认 --device gpu：RapidOCR(det/cls/rec_use_cuda=True) + 初始化后断言各 session provider 首位为
    CUDAExecutionProvider，不通过直接 exit≠0（禁止静默回退 CPU）。
  - --device cpu 仅显式调试：intra_op_num_threads=4、cv2.setNumThreads(4)，并在 stderr 警告。
  - 抽样帧默认 1fps（--fps-sample），按帧号顺序解码（只 seek 一次），不按采样点反复seek。
  - 缓存：观看笔记\\_ocr\\epNN.json（带 roi 时为 epNN_roi_<y0>-<y1>.json；旧的 _ocr_epNN.json 只读不动）。
    同集同配置已 OCR 的帧直接复用，只对缺失帧/区间补跑；--force 重跑本次区间，--no-cache 不读不写缓存。
  - 全局 GPU 队列：接入 tools\\GPU队列.py（文件票据 FIFO），与 TTS/STTN/ASR 等所有 GPU 任务共用同一把锁，
    同一时刻整机只有一个 GPU 任务；排队时进程阻塞并周期性往 stderr 打状态，拿到槽位后才加载模型。
  - 进度：观看笔记\\_ocr\\progress_epNN.json（ProgressWriter），排队阶段写 stage=queued，主 Agent 可按 last_update 巡检。
"""
import argparse
import json
import os
import re
import sys
import time

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)
from GPU队列 import gpu_slot  # noqa: E402
from 通用GPU工具模板 import ProgressWriter  # noqa: E402

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

SCHEMA = "观片OCR_samples_v1"
DEFAULT_FPS_SAMPLE = 1.0


def find_source(drama_dir, ep):
    src_dir = os.path.join(drama_dir, "原片")
    p = os.path.join(src_dir, "第%d集.mp4" % ep)
    if os.path.exists(p):
        return p
    if os.path.isdir(src_dir):
        for name in os.listdir(src_dir):
            if re.match(r"第%d集\.(mp4|mov|mkv)$" % ep, name, re.I):
                return os.path.join(src_dir, name)
    raise SystemExit("[FATAL] 缺原片: ep%02d in %s" % (ep, src_dir))


def parse_ranges(spec, start, end, duration):
    """返回 [(a,b)] 秒区间列表；未指定时整集。"""
    ranges = []
    if spec:
        for seg in spec.split(","):
            seg = seg.strip()
            if not seg:
                continue
            m = re.match(r"^(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)$", seg)
            if not m:
                raise SystemExit("[FATAL] --ranges 格式应为 a-b,c-d（秒），收到: %s" % spec)
            a, b = float(m.group(1)), float(m.group(2))
            if b <= a:
                raise SystemExit("[FATAL] 区间 end 必须大于 start: %s" % seg)
            ranges.append((a, b))
    elif start is not None or end is not None:
        a = 0.0 if start is None else float(start)
        b = duration if end is None else float(end)
        if b <= a:
            raise SystemExit("[FATAL] --end 必须大于 --start")
        ranges.append((a, b))
    else:
        ranges.append((0.0, duration))
    out = []
    for a, b in ranges:
        a = max(0.0, a)
        b = min(duration, b)
        if b > a:
            out.append((round(a, 3), round(b, 3)))
    if not out:
        raise SystemExit("[FATAL] 区间全部落在视频时长(%.2fs)之外" % duration)
    return out


def parse_roi(spec):
    if not spec:
        return None
    m = re.match(r"^(\d+(?:\.\d+)?):(\d+(?:\.\d+)?)$", spec.strip())
    if not m:
        raise SystemExit("[FATAL] --roi 格式应为 y0:y1（画面高度比例 0~1，如 0.44:0.56），收到: %s" % spec)
    y0, y1 = float(m.group(1)), float(m.group(2))
    if not (0.0 <= y0 < y1 <= 1.0):
        raise SystemExit("[FATAL] --roi 需满足 0 <= y0 < y1 <= 1，收到: %s" % spec)
    return (round(y0, 4), round(y1, 4))


def target_frames(ranges, fps, fps_sample, total_frames):
    step = 1.0 / fps_sample
    frames = set()
    for a, b in ranges:
        t = a
        while t <= b + 1e-6:
            f = int(round(t * fps))
            if 0 <= f < total_frames:
                frames.add(f)
            t += step
    return sorted(frames)


def cache_path_for(drama_dir, ep, roi):
    cache_dir = os.path.join(drama_dir, "观看笔记", "_ocr")
    if roi is None:
        name = "ep%02d.json" % ep
    else:
        name = "ep%02d_roi_%s-%s.json" % (ep, ("%.3f" % roi[0]).rstrip("0").rstrip("."), ("%.3f" % roi[1]).rstrip("0").rstrip("."))
    return os.path.join(cache_dir, name)


def load_cache(path, ep, fps, roi):
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if data.get("schema") != SCHEMA or int(data.get("ep", -1)) != ep:
        raise SystemExit("[FATAL] 缓存格式不匹配: %s（用 --force 或 --no-cache）" % path)
    if abs(float(data.get("fps", 0)) - fps) > 0.01:
        raise SystemExit("[FATAL] 缓存 fps=%.3f 与当前源 fps=%.3f 不一致: %s（用 --force 或 --no-cache）" % (float(data.get("fps", 0)), fps, path))
    cached_roi = data.get("roi")
    if cached_roi != (list(roi) if roi is not None else None):
        raise SystemExit("[FATAL] 缓存 roi=%s 与当前 %s 不一致: %s" % (cached_roi, roi, path))
    if not isinstance(data.get("samples"), dict):
        data["samples"] = {}
    return data


def save_cache(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def build_ocr(device):
    """初始化 RapidOCR 并自检 provider；GPU 失败直接退出，不回退 CPU。"""
    if device == "gpu":
        import torch
        torch_lib = os.path.join(os.path.dirname(torch.__file__), "lib")
        os.environ["PATH"] = torch_lib + os.pathsep + os.environ.get("PATH", "")
        if hasattr(os, "add_dll_directory") and os.path.isdir(torch_lib):
            os.add_dll_directory(torch_lib)
        from rapidocr_onnxruntime import RapidOCR
        engine = RapidOCR(
            det_use_cuda=True, cls_use_cuda=True, rec_use_cuda=True,
            intra_op_num_threads=4, inter_op_num_threads=1,
        )
        entries = (("det", engine.text_det.infer), ("cls", engine.text_cls.infer), ("rec", engine.text_rec.session))
        providers_out = {}
        for name, obj in entries:
            sess = getattr(obj, "session", obj)
            providers = list(sess.get_providers())
            providers_out[name] = providers
            if not providers or providers[0] != "CUDAExecutionProvider":
                raise SystemExit("[FATAL] OCR %s provider=%s，未走 CUDAExecutionProvider；禁止静默回退 CPU" % (name, providers))
        for name, providers in providers_out.items():
            print("[gpu] %s: %s" % (name, providers[0]), flush=True)
        return engine, providers_out
    # 显式 CPU 调试路径：强制限线程 4
    from rapidocr_onnxruntime import RapidOCR
    print("[warn] --device cpu 仅限显式调试：intra_op_num_threads=4, cv2.setNumThreads(4)", file=sys.stderr, flush=True)
    engine = RapidOCR(
        det_use_cuda=False, cls_use_cuda=False, rec_use_cuda=False,
        intra_op_num_threads=4, inter_op_num_threads=1,
    )
    return engine, {"det": ["CPUExecutionProvider"], "cls": ["CPUExecutionProvider"], "rec": ["CPUExecutionProvider"]}


def items_from_result(result):
    items = []
    if not result:
        return items
    for box, text, score in result:
        text = str(text).strip()
        if not text:
            continue
        xs = [float(p[0]) for p in box]
        ys = [float(p[1]) for p in box]
        items.append({
            "text": text,
            "score": round(float(score), 4),
            "box": [int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))],
        })
    items.sort(key=lambda it: (it["box"][1], it["box"][0]))
    return items


def main():
    ap = argparse.ArgumentParser(description="观片辅助 OCR 通用工具（GPU 默认，缓存复用，单实例）")
    ap.add_argument("--drama-dir", required=True, help="剧工作区目录，如 工作区\\月薪八千被嫌弃")
    ap.add_argument("--ep", type=int, required=True, help="集号（一次只跑一集，多集串行调用）")
    ap.add_argument("--ranges", default=None, help="秒区间，如 12-25,44-50（默认整集）")
    ap.add_argument("--start", type=float, default=None, help="秒起点（与 --end 配合，等价单区间）")
    ap.add_argument("--end", type=float, default=None, help="秒终点")
    ap.add_argument("--fps-sample", type=float, default=DEFAULT_FPS_SAMPLE, help="每秒采样帧数，默认 1.0")
    ap.add_argument("--roi", default=None, help="可选裁剪区域 y0:y1（画面高度比例，如 0.44:0.56），默认整帧")
    ap.add_argument("--min-score", type=float, default=0.5, help="文本输出/展示的最低置信度，默认 0.5（缓存存原始结果）")
    ap.add_argument("--device", choices=["gpu", "cpu"], default="gpu", help="默认 gpu；cpu 仅显式调试（强制4线程）")
    ap.add_argument("--force", action="store_true", help="忽略已有缓存，重跑本次请求的帧并更新缓存")
    ap.add_argument("--no-cache", action="store_true", help="不读不写缓存（仅本次输出）")
    ap.add_argument("--json", action="store_true", help="输出完整 JSON（默认输出逐采样文本行）")
    args = ap.parse_args()

    drama_dir = os.path.abspath(args.drama_dir)
    if not os.path.isdir(drama_dir):
        raise SystemExit("[FATAL] 剧工作区不存在: %s" % drama_dir)
    if args.fps_sample <= 0 or args.fps_sample > 10:
        raise SystemExit("[FATAL] --fps-sample 应在 (0, 10] 内")
    roi = parse_roi(args.roi)
    source = find_source(drama_dir, args.ep)

    import cv2
    cv2.setNumThreads(4)
    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        raise SystemExit("[FATAL] 打不开视频: %s" % source)
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    cap.release()
    if fps <= 0 or total_frames <= 0:
        raise SystemExit("[FATAL] 读不到 fps/帧数: %s (fps=%.3f frames=%d)" % (source, fps, total_frames))
    duration = total_frames / fps
    ranges = parse_ranges(args.ranges, args.start, args.end, duration)
    frames = target_frames(ranges, fps, args.fps_sample, total_frames)
    if not frames:
        raise SystemExit("[FATAL] 请求区间内没有可采样帧")
    print("[plan] ep%02d %s fps=%.3f dur=%.2fs ranges=%s 采样帧=%d (%.2gfps) roi=%s device=%s" % (
        args.ep, os.path.basename(source), fps, duration, ranges, len(frames), args.fps_sample, roi, args.device), flush=True)

    note_dir = os.path.join(drama_dir, "观看笔记")
    cache_file = cache_path_for(drama_dir, args.ep, roi)
    if args.no_cache:
        cache = {
            "schema": SCHEMA, "ep": args.ep, "source": source, "fps": round(fps, 4),
            "roi": list(roi) if roi is not None else None, "updated": "", "samples": {},
        }
    else:
        cache = load_cache(cache_file, args.ep, fps, roi)
        if cache is None:
            cache = {
                "schema": SCHEMA, "ep": args.ep, "source": source, "fps": round(fps, 4),
                "roi": list(roi) if roi is not None else None, "updated": "", "samples": {},
            }
    cache["source"] = source
    cache["fps"] = round(fps, 4)
    samples = cache["samples"]
    if args.force:
        for f in frames:
            samples.pop(str(f), None)

    todo = [f for f in frames if str(f) not in samples]
    cached_n = len(frames) - len(todo)
    print("[cache] %s 命中=%d 需OCR=%d" % (cache_file if not args.no_cache else "(no-cache)", cached_n, len(todo)), flush=True)

    progress_path = os.path.join(note_dir, "_ocr", "progress_ep%02d.json" % args.ep)
    os.makedirs(os.path.dirname(progress_path), exist_ok=True)

    if todo:
        progress = ProgressWriter(progress_path, "观片OCR ep%02d" % args.ep)
        progress.step("queued", "waiting for GPU slot")
        with gpu_slot("观片OCR ep%02d" % args.ep, "ranges=%s frames=%d" % (ranges, len(todo))):
            progress.step("load_model", "device=%s" % args.device)
            engine, providers = build_ocr(args.device)
            cache["engine"] = {"device": args.device, "providers": providers, "intra_op_num_threads": 4}
            progress.step("ocr", "frames=%d" % len(todo))

            cap = cv2.VideoCapture(source)
            if not cap.isOpened():
                raise SystemExit("[FATAL] 二次打开视频失败: %s" % source)
            target_iter = iter(todo)
            next_target = next(target_iter, None)
            t0 = time.time()
            done_n = 0
            try:
                frame_idx = 0
                # 顺序解码：只在首个目标帧 seek 一次，避免逐采样点 cap.set 反复重解码
                first = todo[0]
                if first > 0:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, first - 1))
                    frame_idx = max(0, first - 1)
                while next_target is not None:
                    ok = cap.grab()
                    if not ok:
                        break
                    if frame_idx == next_target:
                        ok2, frame = cap.retrieve()
                        if ok2 and frame is not None:
                            h = frame.shape[0]
                            if roi is not None:
                                y0 = int(round(h * roi[0]))
                                y1 = int(round(h * roi[1]))
                                img = frame[y0:y1, :]
                            else:
                                img = frame
                            res, _ = engine(img)
                            samples[str(next_target)] = {
                                "t": round(next_target / fps, 3),
                                "items": items_from_result(res),
                            }
                            if not args.no_cache:
                                cache["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
                                save_cache(cache_file, cache)
                        done_n += 1
                        if done_n % 10 == 0 or done_n == len(todo):
                            el = time.time() - t0
                            print("[ocr] %d/%d  %.1fs  (%.2fs/帧)" % (done_n, len(todo), el, el / max(1, done_n)), flush=True)
                        progress.step("ocr", "done %d/%d" % (done_n, len(todo)))
                        next_target = next(target_iter, None)
                    frame_idx += 1
            except KeyboardInterrupt:
                print("[warn] 中断；已 OCR 的帧已写入缓存", file=sys.stderr, flush=True)
                raise SystemExit(130)
            finally:
                cap.release()
            if todo and len(samples) == 0:
                raise SystemExit("[FATAL] 顺序解码没有得到任何帧（seek/解码失败）")
            if not args.no_cache:
                cache["updated"] = time.strftime("%Y-%m-%d %H:%M:%S")
                save_cache(cache_file, cache)
            progress.step("done", "ocr_new=%d cached=%d" % (done_n, cached_n))
    else:
        print("[skip] 请求帧全部命中缓存，无需 OCR", flush=True)

    # 输出：默认逐采样文本行（只含有文本的采样），或 --json 完整结果
    out_samples = []
    for f in frames:
        s = samples.get(str(f))
        if s is None:
            continue
        out_samples.append({
            "t": s.get("t", round(f / fps, 3)),
            "frame": f,
            "items": s.get("items", []),
        })
    if args.json:
        payload = {
            "ep": args.ep, "source": source, "fps": round(fps, 4), "duration": round(duration, 3),
            "fps_sample": args.fps_sample, "ranges": ranges,
            "roi": list(roi) if roi is not None else None,
            "device": args.device, "cache": None if args.no_cache else cache_file,
            "cached_frames": cached_n, "ocr_new_frames": len(todo),
            "samples": out_samples,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=1))
    else:
        print("# ep%02d offline_ocr cached=%d ocr_new=%d device=%s" % (args.ep, cached_n, len(todo), args.device))
        for s in out_samples:
            texts = [it["text"] for it in s["items"] if float(it.get("score", 0)) >= args.min_score]
            if not texts:
                continue
            scores = [it.get("score", 0) for it in s["items"] if float(it.get("score", 0)) >= args.min_score]
            print("%6.2fs f%-5d %s  [%s]" % (s["t"], s["frame"], " | ".join(texts), ",".join("%.2f" % x for x in scores)))


if __name__ == "__main__":
    main()
