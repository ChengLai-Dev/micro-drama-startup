# 通用 GPU 工具模板（全剧通用，定版见 references\01 设备选型节 + references\04 GPU 铁则）
# 用法：新脚本开头抄/引用本文件函数。禁止「试 cuda、失败回退 cpu 全量跑」老 pattern。
# 第三方库默认 device/provider（RapidOCR/onnxruntime 等默认 CPU）不算合规；
# 观片辅助 OCR 的 provider 自检、GPU 冒烟（onnxruntime-gpu 1.22.0 + torch\lib DLL 路径）、
# 显式 --device cpu 调试限线程、缓存复用见 references\04 §4。
# - ensure_cublas_path(): import 前调用，把 VideoCaptioner cuBLAS/cTranslate2 DLL 加 PATH
# - load_whisper_gpu(model_path): 加载后 3s 静音实测验证 device=cuda，失败 raise（不回退）
# - encoder_args(name): 返回 ffmpeg 编码参数；nvenc 参数已过《月薪八千》样本验收
#   （工作区\月薪八千被嫌弃\分析\流程优化_验收\NVENC样本验收.md），未验收/发布母带显式传 x264
# - ProgressWriter(path): 子 Agent 进度落盘（当前步/命令/pid/耗时），主 Agent 巡检用
# - GPU 任务串行：新 GPU 脚本必须在加载模型/CUDA 初始化前 `from GPU队列 import gpu_slot`
#   （同目录 tools\GPU队列.py），用 `with gpu_slot("任务名", "参数")` 包住 GPU 段；未内置队列的
#   命令用 `python tools\工具_GPU队列.py run -- <原命令>` 包装（references\04 §4.6）。
import os
import sys
import time
import json


def ensure_cublas_path():
    """把 VideoCaptioner 自带 cuBLAS/cTranslate2 DLL 目录加入 PATH。
    路径来源优先级：环境变量 WHISPER_LIB_DIRS（os.pathsep 分隔）> VIDEOCAPTIONER_HOME > 本机默认目录。"""
    extra = []
    env_dirs = os.environ.get("WHISPER_LIB_DIRS")
    if env_dirs:
        extra += [p for p in env_dirs.split(os.pathsep) if p]
    home = os.environ.get("VIDEOCAPTIONER_HOME", r"D:\Users\Administrator\AppData\Local\VideoCaptioner")
    if home:
        h = home
        if os.path.isdir(os.path.join(h, "resource", "bin", "Faster-Whisper-XXL")):
            base_x = os.path.join(h, "resource", "bin", "Faster-Whisper-XXL")
        elif os.path.basename(os.path.normpath(h)) == "Faster-Whisper-XXL":
            base_x = h
        else:
            base_x = os.path.join(h, "resource", "bin", "Faster-Whisper-XXL") \
                if os.path.basename(os.path.normpath(h)) == "VideoCaptioner" else h
        extra += [os.path.join(base_x, "_xxl_data", "torch", "lib"),
                  os.path.join(base_x, "_xxl_data", "ctranslate2")]
    extra = [p for p in extra if p and os.path.isdir(p)]
    cur = os.environ.get("PATH", "")
    parts = [p for p in extra if p not in cur]
    if parts:
        os.environ["PATH"] = os.pathsep.join(parts + [cur]) if cur else os.pathsep.join(parts)


def require_cuda(tag="gpu"):
    """强制使用 CUDA：不可用或初始化失败立即退出，禁止回退 CPU。
    用于 STTN 去字幕等 PyTorch 推理脚本（在 import torch 后调用）。"""
    import torch
    if not torch.cuda.is_available():
        raise SystemExit(f"[{tag}] CUDA 不可用，禁止回退 CPU，退出(exit=2)")
    name = torch.cuda.get_device_name(0)
    x = torch.ones(16, 16, device="cuda")
    _ = float((x @ x).sum().item())
    torch.cuda.synchronize()
    print(f"[{tag}] GPU_OK device=cuda name={name}", flush=True)
    return "cuda"


def load_whisper_gpu(model_path):
    """GPU 加载 + 3 秒静音实测；不可用直接抛错退出，禁止 CPU 全量回退。"""
    ensure_cublas_path()
    import numpy as np
    from faster_whisper import WhisperModel

    model = WhisperModel(model_path, device="cuda", compute_type="float16")
    silence = np.zeros(16000 * 3, dtype=np.float32)
    list(model.transcribe(silence, language="zh", beam_size=1)[0])
    print("GPU_OK device=cuda", flush=True)
    return model


def encoder_args(name="nvenc"):
    """ffmpeg 视频编码参数。nvenc 参数已过 20s 全链路样本验收（p1 cq26，PSNR 49dB）；未验收/发布母带传 x264。"""
    if name == "nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p1", "-cq", "26", "-pix_fmt", "yuv420p"]
    return ["-c:v", "libx264", "-crf", "17", "-preset", "fast", "-pix_fmt", "yuv420p"]


def hwaccel_args():
    """注意：本机实测 -hwaccel cuda 解码比 CPU 软解慢（NVENC 样本验收含解码探针），默认不加；
    仅在换机重跑 A/B 证明更快后才传给输入（每路 -i 前）。"""
    return ["-hwaccel", "cuda"]


class ProgressWriter:
    """子 Agent 进度落盘：每步调用 step() 即写文件，主 Agent 按 last_update 巡检超时。"""

    def __init__(self, path, task):
        self.path = path
        self.task = task
        self.start = time.time()
        self.step("init", "")

    def step(self, stage, cmd=""):
        data = {
            "task": self.task,
            "stage": stage,
            "current_cmd": cmd[:300],
            "pid": os.getpid(),
            "elapsed_s": round(time.time() - self.start, 1),
            "last_update": time.strftime("%Y-%m-%d %H:%M:%S"),
        }
        parent = os.path.dirname(os.path.abspath(self.path))
        os.makedirs(parent, exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)
        print(f"[{self.task}] {stage} elapsed={data['elapsed_s']}s", flush=True)
        return data
