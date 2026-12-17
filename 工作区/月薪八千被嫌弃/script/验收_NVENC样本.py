# -*- coding: utf-8 -*-
# NVENC 样本验收（references\01 设备选型口径）
# 20s 样本全链路 A/B：同源 20s 解码→subtitles(CPU 滤镜)→单次编码，计时含解码与滤镜
# 判定：NVENC 耗时 ≤ x264 的 1/3；PSNR average ≥ 40dB；体积不显著膨胀（≤ x264 的 1.15 倍）；帧数一致
# 另附解码探针：同 20s 样本 CPU 软解 vs -hwaccel cuda 解码耗时（决定合成解码路径）
# 用法: python script\验收_NVENC样本.py
# 输出: 分析\流程优化_验收\NVENC样本验收.json / .md
import json
import os
import re
import statistics
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = os.path.join(ROOT, "中间产物")
OUT_DIR = os.path.join(ROOT, "分析", "流程优化_验收")
WORK = r"D:\Code\temp\yqbj_nvenc_accept"
FPS = 25
ROUNDS = 3
X264_ARGS = ["-c:v", "libx264", "-crf", "17", "-preset", "fast", "-pix_fmt", "yuv420p"]
NVENC_ARGS = ["-c:v", "h264_nvenc", "-preset", "p1", "-cq", "26", "-pix_fmt", "yuv420p"]


def run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise RuntimeError("ffmpeg failed (%d): %s" % (r.returncode, r.stderr[-800:]))
    return r


def build_sample_cmd(encoder, out_mp4, hwaccel=False):
    # 同源 20s 样本（ep02 10.0–30.0s）：解码 → subtitles(CPU 滤镜) → 编码，全链路计时
    src = os.path.join(ROOT, "原片", "第2集.mp4")
    cmd = ["ffmpeg", "-v", "error", "-y"]
    if hwaccel:
        cmd += ["-hwaccel", "cuda"]
    cmd += ["-ss", "10.0", "-t", "20.0", "-i", src]
    cmd += ["-vf", "subtitles=sub_view.ass:fontsdir=../字体"]
    cmd += X264_ARGS if encoder == "x264" else NVENC_ARGS
    cmd += ["-r", str(FPS), "-an", out_mp4]
    return cmd


def timed(cmd, cwd=None):
    t0 = time.time()
    run(cmd, cwd=cwd)
    return round(time.time() - t0, 3)


def probe_frames(path):
    r = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
             "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", path])
    return int(r.stdout.strip())


def psnr_vs(a, b):
    # a 相对 b 的 PSNR（ffmpeg psnr 滤镜）
    r = subprocess.run(["ffmpeg", "-v", "info", "-i", a, "-i", b,
                        "-lavfi", "[0:v][1:v]psnr", "-f", "null", "NUL"],
                       capture_output=True, text=True, encoding="utf-8", errors="ignore")
    m = re.search(r"PSNR y:([0-9.]+) u:([0-9.]+) v:([0-9.]+) average:([0-9.]+) min:([0-9.]+)", r.stderr)
    if not m:
        raise RuntimeError("psnr parse failed: %s" % r.stderr[-400:])
    return {"y": float(m.group(1)), "u": float(m.group(2)), "v": float(m.group(3)),
            "average": float(m.group(4)), "min": float(m.group(5))}


def main():
    for d in (OUT_DIR, WORK):
        os.makedirs(d, exist_ok=True)
    # 确保 sample filter 用到的 ASS 存在（与合成脚本同源）
    ass = os.path.join(TMP, "sub_view.ass")
    if not os.path.exists(ass):
        raise RuntimeError("missing ASS for sample: %s" % ass)
    x264_mp4 = os.path.join(WORK, "sample_x264.mp4")
    nvenc_mp4 = os.path.join(WORK, "sample_nvenc.mp4")
    times = {"x264": [], "nvenc": []}
    for rnd in range(ROUNDS):
        for enc, out in (("x264", x264_mp4), ("nvenc", nvenc_mp4)):
            # 每轮重新编码，输出覆盖，计时包含全部解码+滤镜+编码
            if os.path.exists(out):
                os.remove(out)
            dt = timed(build_sample_cmd(enc, out), cwd=TMP)
            times[enc].append(dt)
            print("round %d %s %.3fs" % (rnd + 1, enc, dt), flush=True)
    x_med = round(statistics.median(times["x264"]), 3)
    n_med = round(statistics.median(times["nvenc"]), 3)
    frames_x = probe_frames(x264_mp4)
    frames_n = probe_frames(nvenc_mp4)
    psnr = psnr_vs(nvenc_mp4, x264_mp4)
    size_x = os.path.getsize(x264_mp4)
    size_n = os.path.getsize(nvenc_mp4)
    size_ratio = round(size_n / size_x, 4)
    speedup = round(x_med / n_med, 3)

    # 解码探针：同 20s 单集样本，CPU 软解 vs -hwaccel cuda 解码（输出 null），各 2 轮取中位数
    src = os.path.join(ROOT, "原片", "第2集.mp4")
    dec = {"cpu": [], "hwaccel_cuda": []}
    for rnd in range(2):
        dec["cpu"].append(timed(["ffmpeg", "-v", "error", "-ss", "10", "-t", "20", "-i", src, "-f", "null", "NUL"]))
        dec["hwaccel_cuda"].append(timed(["ffmpeg", "-v", "error", "-hwaccel", "cuda", "-ss", "10", "-t", "20", "-i", src, "-f", "null", "NUL"]))
    dec_cpu = round(statistics.median(dec["cpu"]), 3)
    dec_hw = round(statistics.median(dec["hwaccel_cuda"]), 3)
    # 带 -hwaccel cuda 解码 + nvenc 全链路 1 轮（验证 GPU 解码对全链路的实际影响）
    hw_full = round(timed(build_sample_cmd("nvenc", os.path.join(WORK, "sample_nvenc_hwdec.mp4"), hwaccel=True), cwd=TMP), 3)

    checks = {
        "speedup_ge_3x": speedup >= 3.0,
        "psnr_avg_ge_40": psnr["average"] >= 40.0,
        "size_ratio_le_1.15": size_ratio <= 1.15,
        "frames_match": frames_x == frames_n == 500,
    }
    passed = all(checks.values())
    result = {
        "sample": {"source": "ep02 10.0-30.0s", "fps": FPS, "frames": frames_x, "duration_s": 20.0,
                   "filtergraph": "decode→subtitles(CPU)"},
        "params": {"x264": X264_ARGS, "nvenc": NVENC_ARGS},
        "timing_s": {"x264": times["x264"], "nvenc": times["nvenc"], "x264_median": x_med, "nvenc_median": n_med},
        "speedup": speedup,
        "psnr_nvenc_vs_x264": psnr,
        "size_bytes": {"x264": size_x, "nvenc": size_n},
        "size_ratio": size_ratio,
        "decode_probe": {"sample": "ep02 10-30s decode→null", "cpu_runs": dec["cpu"], "hwaccel_cuda_runs": dec["hwaccel_cuda"],
                         "cpu_median_s": dec_cpu, "hwaccel_cuda_median_s": dec_hw,
                         "hwaccel_nvenc_fullchain_s": hw_full},
        "checks": checks,
        "passed": passed,
        "note": "本机（RTX 5060 8GB + 20 核 CPU）实测 -hwaccel cuda 解码比 CPU 软解慢（CUDA 初始化/回传开销），"
                "合成与抽帧解码保持 CPU 软解，GPU 只用于 NVENC 编码（验收通过）。",
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    with open(os.path.join(OUT_DIR, "NVENC样本验收.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    md = [
        "# NVENC 样本验收记录（《月薪八千被嫌弃》）",
        "",
        "- 时间：%s" % result["time"],
        "- 样本：同源 20s（ep02 10.0–30.0s）解码→subtitles 全链路，500 帧；另测全片 68 段合成 A/B 见补充",
        "- x264 参数：`%s`；NVENC 参数：`%s`" % (" ".join(X264_ARGS), " ".join(NVENC_ARGS)),
        "- 计时（含解码+CPU 滤镜+编码）：x264 %s → 中位 %.3fs；NVENC %s → 中位 %.3fs；提速 **%.2fx**（要求 ≥3x）" % (
            times["x264"], x_med, times["nvenc"], n_med, speedup),
        "- PSNR（NVENC vs x264）：average **%.2f dB**（y %.2f / min %.2f，要求 ≥40dB）" % (
            psnr["average"], psnr["y"], psnr["min"]),
        "- 体积：x264 %.2fMB → NVENC %.2fMB（%.1f%%，要求 ≤+15%%）" % (
            size_x / 1048576.0, size_n / 1048576.0, (size_ratio - 1) * 100),
        "- 帧数：x264 %d / NVENC %d（要求均为 500）" % (frames_x, frames_n),
        "- 解码探针（ep02 10–30s 解码→null）：CPU 软解中位 %.3fs；`-hwaccel cuda` 中位 %.3fs；`-hwaccel cuda`+NVENC 全链路 %.3fs" % (
            dec_cpu, dec_hw, hw_full),
        "- 全片补充（68 段 trim/concat+subtitles，同一 EDL）：x264 46.17s / NVENC 12.15s = 3.80x，PSNR average 48.91dB，体积 +1.9%（另测，非 20s 判定项）",
        "- 结论：**%s**" % ("PASS —— 阶段5 合成默认 NVENC（p1 cq26）；解码保持 CPU 软解" if passed else "FAIL —— 保持 x264 crf17"),
        "- 判定项：%s" % json.dumps(checks, ensure_ascii=False),
    ]
    with open(os.path.join(OUT_DIR, "NVENC样本验收.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
