# -*- coding: utf-8 -*-
"""工具_GPU队列.py — 全局 GPU 队列命令行包装器（给未内置排队/临时脚本兜底）

用法：
  python tools\\工具_GPU队列.py run -- python script\\阶段5_TTS生成.py --ver V2
  python tools\\工具_GPU队列.py run --task "阶段5_TTS" -- python tools\\工具_观片OCR.py --drama-dir 工作区\\某剧 --ep 3 --ranges 0-10
  python tools\\工具_GPU队列.py -- python tools\\工具_观片OCR.py ...   # 省略 run 亦可
  python tools\\工具_GPU队列.py status
  python tools\\工具_GPU队列.py status --json

行为：阻塞排队，轮到自己才 exec 子进程；排队状态周期性打到 stderr（前缀 [GPU队列]）；
      子进程退出码原样返回；子进程环境继承 GPU_QUEUE_TOKEN，内部再调用已内置队列的脚本不会重复排队。
环境变量：GPU_QUEUE_DIR / GPU_QUEUE_TIMEOUT / GPU_QUEUE_POLL（见 GPU队列.py）。
"""
import json
import os
import subprocess
import sys

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

from GPU队列 import GpuQueueTimeout, get_status, gpu_slot, print_status  # noqa: E402

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:
        pass

USAGE = """用法:
  python tools\\工具_GPU队列.py run [--task 名称] -- <命令> [参数...]
  python tools\\工具_GPU队列.py -- <命令> [参数...]
  python tools\\工具_GPU队列.py status [--json]

说明: 命令在拿到全局 GPU 执行权后才会启动；排队期间每 10s 在 stderr 打一行状态。
      也可直接用 python tools\\工具_GPU队列.py status 查看当前持有者与等待队列。"""


def guess_task(cmd):
    if not cmd:
        return "gpu-task"
    exe = os.path.basename(cmd[0])
    if ("python" in exe.lower()) and len(cmd) > 1 and not cmd[1].startswith("-"):
        return os.path.basename(cmd[1])
    return exe


def cmd_run(argv):
    rest = list(argv)
    task = None
    if "--task" in rest:
        i = rest.index("--task")
        if i + 1 >= len(rest):
            print(USAGE, file=sys.stderr)
            return 2
        task = rest[i + 1]
        del rest[i:i + 2]
    if rest and rest[0] == "--":
        rest = rest[1:]
    if not rest:
        print(USAGE, file=sys.stderr)
        return 2
    task = task or guess_task(rest)
    cmd_str = " ".join(rest)
    try:
        with gpu_slot(task, cmd_str):
            try:
                return subprocess.call(rest)
            except FileNotFoundError:
                print("[GPU队列] 找不到命令: %s" % rest[0], file=sys.stderr, flush=True)
                return 127
            except PermissionError as exc:
                print("[GPU队列] 无法执行 %s: %s" % (rest[0], exc), file=sys.stderr, flush=True)
                return 126
    except GpuQueueTimeout as exc:
        print(str(exc), file=sys.stderr, flush=True)
        return 1
    except KeyboardInterrupt:
        print("[GPU队列] 等待/执行被中断", file=sys.stderr, flush=True)
        return 130


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(USAGE)
        return 0
    if argv[0] == "status":
        if "--json" in argv[1:]:
            print(json.dumps(get_status(), ensure_ascii=False, indent=1))
        else:
            print_status()
        return 0
    if argv[0] == "run":
        return cmd_run(argv[1:])
    if argv[0] == "--":
        return cmd_run(argv)
    # 未知子命令按原命令兜底（如直接写 python paths）
    return cmd_run(argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
