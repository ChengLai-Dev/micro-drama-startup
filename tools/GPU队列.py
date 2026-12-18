# -*- coding: utf-8 -*-
"""GPU队列.py — 全机 GPU 任务串行队列（文件票据 FIFO + 租约，无常驻服务）

用途：多会话/多子 Agent 同时发起 GPU 任务（IndexTTS、观片OCR、STTN、Whisper ASR、独立验收 OCR 等）时，
     同一时刻只让一个任务真正使用 8GB GPU 与显存/内存，后到者阻塞等待，轮到自己再加载模型。
     调用方（Agent）无感：命令照常执行，只是在排队时进程等待并周期性往 stderr 打队列状态。

规则依据：references\\04 §4.6「GPU 任务同一时刻禁止多进程抢同一张卡（8GB 卡尤其）」。

用法（脚本内置，最常用）：
    import sys, os
    ... 把 repo\\tools 加入 sys.path ...
    from GPU队列 import gpu_slot
    with gpu_slot("阶段5_TTS生成", "ver=V2"):
        ... 加载模型/推理/编码 ...

    # 嵌套调用（外层已持锁，子进程继承 GPU_QUEUE_TOKEN）会直接放行，避免死锁。

环境变量：
    GPU_QUEUE_DIR      状态目录（默认系统临时目录下的 gpu_queue；旧默认 D:\Code\temp\gpu_queue 可通过该变量保持）
    GPU_QUEUE_TIMEOUT  排队最长等待秒数；默认 0=不超时（由 OpenCode shell 自动转后台）
    GPU_QUEUE_TOKEN    内部使用：持有者写入，子进程继承后跳过重复申请
    GPU_QUEUE_POLL     轮询间隔秒，默认 0.5

状态文件：
    <queue_dir>/tickets/<ns>_<pid>.json   等待票据（按文件名时间戳 FIFO）
    <queue_dir>/holder.json               当前持有者 {pid, job_id, task, cmd, started}
    <queue_dir>/gate.lock                 小区选主互斥（崩溃由 PID 存活检测回收）

自检：
    python tools\\GPU队列.py --selftest
"""
import atexit
import ctypes
import json
import os
import sys
import tempfile
import time
from contextlib import contextmanager

TOKEN_ENV = "GPU_QUEUE_TOKEN"
TIMEOUT_ENV = "GPU_QUEUE_TIMEOUT"
DIR_ENV = "GPU_QUEUE_DIR"
POLL_ENV = "GPU_QUEUE_POLL"


class GpuQueueTimeout(RuntimeError):
    pass


LEGACY_QUEUE_DIR = r"D:\Code\temp\gpu_queue"
_legacy_warned = False


def queue_dir():
    global _legacy_warned
    d = os.environ.get(DIR_ENV)
    if not d:
        d = os.path.join(tempfile.gettempdir(), "gpu_queue")
        if not _legacy_warned and os.name == "nt" and os.path.isdir(LEGACY_QUEUE_DIR):
            tdir = os.path.join(LEGACY_QUEUE_DIR, "tickets")
            has_tickets = os.path.isdir(tdir) and any(n.endswith(".json") for n in os.listdir(tdir))
            if os.path.exists(os.path.join(LEGACY_QUEUE_DIR, "holder.json")) or has_tickets:
                _legacy_warned = True
                print("[GPU队列] 注意：旧队列目录 %s 里仍有票据/持有者，而本进程用的是 %s；两边互不可见，"
                      "会导致 GPU 任务并发。请统一设 GPU_QUEUE_DIR。" % (LEGACY_QUEUE_DIR, d),
                      file=sys.stderr, flush=True)
    d = os.path.abspath(d)
    os.makedirs(os.path.join(d, "tickets"), exist_ok=True)
    return d


def pid_alive(pid):
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if os.name == "nt":
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        h = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not h:
            return False
        try:
            code = ctypes.c_ulong()
            ok = ctypes.windll.kernel32.GetExitCodeProcess(h, ctypes.byref(code))
            return bool(ok) and code.value == STILL_ACTIVE
        finally:
            ctypes.windll.kernel32.CloseHandle(h)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _atomic_write_json(path, obj):
    tmp = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _holder_path(qdir):
    return os.path.join(qdir, "holder.json")


def _gate_path(qdir):
    return os.path.join(qdir, "gate.lock")


def _tickets_dir(qdir):
    return os.path.join(qdir, "tickets")


def _try_enter_gate(qdir):
    """短临界区互斥；返回 True 表示已持有 gate。"""
    path = _gate_path(qdir)
    for _ in range(2):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            try:
                os.write(fd, json.dumps({"pid": os.getpid(), "t": time.time()}).encode("utf-8"))
            finally:
                os.close(fd)
            return True
        except FileExistsError:
            info = _read_json(path)
            if info and not pid_alive(info.get("pid")):
                _remove(path)
                continue
            # gate 临界区只有几毫秒；读不到内容/超过 15s 视为残留
            try:
                if time.time() - os.path.getmtime(path) > 15:
                    _remove(path)
                    continue
            except OSError:
                continue
            return False
    return False


def _leave_gate(qdir):
    _remove(_gate_path(qdir))


def _list_tickets(qdir):
    tdir = _tickets_dir(qdir)
    try:
        names = [n for n in os.listdir(tdir) if n.endswith(".json")]
    except OSError:
        return []
    return sorted(names)


def _create_ticket(qdir, task, cmd):
    tdir = _tickets_dir(qdir)
    os.makedirs(tdir, exist_ok=True)
    for attempt in range(20):
        ns = time.time_ns() + attempt
        job_id = "%020d_%06d_%03d" % (ns, os.getpid() % 1000000, attempt)
        name = job_id + ".json"
        path = os.path.join(tdir, name)
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            continue
        try:
            os.write(fd, json.dumps({
                "job_id": job_id, "pid": os.getpid(), "task": task, "cmd": cmd,
                "created": time.strftime("%Y-%m-%d %H:%M:%S"),
            }, ensure_ascii=False).encode("utf-8"))
        finally:
            os.close(fd)
        return path, job_id
    raise RuntimeError("无法创建 GPU 队列票据: %s" % tdir)


def _cleanup_stale_holder(qdir):
    hp = _holder_path(qdir)
    holder = _read_json(hp)
    if holder is None:
        if os.path.exists(hp):
            _remove(hp)
        return None
    if not pid_alive(holder.get("pid")):
        _remove(hp)
        return None
    return holder


def _release_holder(qdir, job_id):
    if not _try_enter_gate(qdir):
        # 拿不到 gate 就短暂重试一次
        time.sleep(0.05)
        if not _try_enter_gate(qdir):
            return
    try:
        hp = _holder_path(qdir)
        cur = _read_json(hp)
        if cur and cur.get("pid") == os.getpid() and cur.get("job_id") == job_id:
            _remove(hp)
    finally:
        _leave_gate(qdir)


def get_status():
    qdir = queue_dir()
    holder_raw = _read_json(_holder_path(qdir))
    holder_alive = bool(holder_raw and pid_alive(holder_raw.get("pid")))
    waiting = []
    for name in _list_tickets(qdir):
        info = _read_json(os.path.join(_tickets_dir(qdir), name))
        if info:
            waiting.append(info)
    return {
        "queue_dir": qdir,
        "holder": holder_raw if holder_alive else None,
        "stale_holder": holder_raw if (holder_raw and not holder_alive) else None,
        "waiting": waiting,
    }


@contextmanager
def gpu_slot(task="gpu-task", cmd="", poll=None, status_every=10.0):
    """阻塞式申请全局 GPU 执行槽位；退出时自动释放。

    嵌套（已继承 GPU_QUEUE_TOKEN）直接放行，不重复排队。
    """
    task = str(task or "gpu-task")[:80].replace("\n", " ")
    cmd = str(cmd or "")[:300].replace("\n", " ")
    if os.environ.get(TOKEN_ENV):
        yield {"acquired": False, "nested": True, "queue_wait_s": 0.0, "job_id": os.environ.get(TOKEN_ENV)}
        return

    if poll is None:
        try:
            poll = max(0.1, float(os.environ.get(POLL_ENV, "0.5")))
        except ValueError:
            poll = 0.5
    timeout = 0.0
    try:
        timeout = float(os.environ.get(TIMEOUT_ENV, "0") or 0)
    except ValueError:
        timeout = 0.0

    qdir = queue_dir()
    t0 = time.time()
    ticket_path, job_id = _create_ticket(qdir, task, cmd)
    acquired = False
    waited = 0.0
    last_status = 0.0
    try:
        while True:
            if _try_enter_gate(qdir):
                try:
                    holder = _cleanup_stale_holder(qdir)
                    if holder is None:
                        tickets = _list_tickets(qdir)
                        if tickets and tickets[0] == os.path.basename(ticket_path):
                            _atomic_write_json(_holder_path(qdir), {
                                "pid": os.getpid(), "job_id": job_id, "task": task,
                                "cmd": cmd, "started": time.strftime("%Y-%m-%d %H:%M:%S"),
                                "started_ts": time.time(),
                            })
                            _remove(ticket_path)
                            ticket_path = None
                            acquired = True
                finally:
                    _leave_gate(qdir)
            if acquired:
                break
            now = time.time()
            waited = now - t0
            if timeout > 0 and waited > timeout:
                raise GpuQueueTimeout(
                    "[GPU队列] 等待超过 %.0fs 仍未轮到（任务=%s，队列目录=%s；当前占用=%s）。"
                    "可用 GPU_QUEUE_TIMEOUT=秒 调整，或稍后重试。" % (timeout, task, qdir, _describe_holder(qdir))
                )
            if now - last_status >= status_every:
                last_status = now
                print("[GPU队列] 排队中：任务「%s」%s；已等待 %.0fs" % (task, _describe_queue(qdir), waited),
                      file=sys.stderr, flush=True)
            time.sleep(poll)
    except BaseException:
        if ticket_path:
            _remove(ticket_path)
        raise
    if acquired and ticket_path:
        _remove(ticket_path)
        ticket_path = None

    waited = time.time() - t0
    old_token = os.environ.get(TOKEN_ENV)
    os.environ[TOKEN_ENV] = job_id
    if waited >= 1.0:
        print("[GPU队列] 获得执行权：任务「%s」（排队等待 %.1fs）" % (task, waited), file=sys.stderr, flush=True)
    else:
        print("[GPU队列] 获得执行权：任务「%s」" % task, file=sys.stderr, flush=True)
    try:
        yield {"acquired": True, "nested": False, "queue_wait_s": round(waited, 2), "job_id": job_id}
    finally:
        if old_token is None:
            os.environ.pop(TOKEN_ENV, None)
        else:
            os.environ[TOKEN_ENV] = old_token
        _release_holder(qdir, job_id)
        print("[GPU队列] 已释放：任务「%s」（用时 %.1fs）" % (task, time.time() - t0 - waited), file=sys.stderr, flush=True)


def _describe_holder(qdir):
    holder = _read_json(_holder_path(qdir))
    if not holder:
        return "无"
    if not pid_alive(holder.get("pid")):
        return "残留(已退出)"
    try:
        elapsed = time.time() - float(holder.get("started_ts", time.time()))
    except (TypeError, ValueError):
        elapsed = 0.0
    return "PID %s「%s」已运行 %.0fs" % (holder.get("pid"), str(holder.get("task", ""))[:40], elapsed)


def _describe_queue(qdir):
    tickets = _list_tickets(qdir)
    holder = _read_json(_holder_path(qdir))
    alive = bool(holder and pid_alive(holder.get("pid")))
    ahead = len(tickets) - 1  # 排除自己
    if ahead < 0:
        ahead = 0
    s = "前面还有 %d 个" % ahead
    if alive:
        s += "，当前占用：%s" % _describe_holder(qdir)
    else:
        s += "，当前占用：无"
    return s


def print_status():
    st = get_status()
    print("队列目录: %s" % st["queue_dir"])
    h = st["holder"]
    if h:
        try:
            elapsed = time.time() - float(h.get("started_ts", time.time()))
        except (TypeError, ValueError):
            elapsed = 0.0
        print("当前持有: PID %s 任务「%s」已运行 %.0fs  cmd=%s" % (h.get("pid"), h.get("task"), elapsed, h.get("cmd")))
    else:
        print("当前持有: 无")
    if st["stale_holder"]:
        print("（发现已退出的残留持有者 PID %s，下一个等待者会自动清理）" % st["stale_holder"].get("pid"))
    ws = st["waiting"]
    if ws:
        print("等待队列 (%d):" % len(ws))
        for i, w in enumerate(ws, 1):
            print("  %d. PID %s 任务「%s」创建于 %s  cmd=%s" % (
                i, w.get("pid"), w.get("task"), w.get("created"), w.get("cmd")))
    else:
        print("等待队列: 空")


def _selftest():
    """在临时队列目录里验证：FIFO 串行、嵌套放行、超时、持有者崩溃回收。"""
    import subprocess
    base = tempfile.mkdtemp(prefix="gpuq_selftest_")
    os.environ[DIR_ENV] = base
    os.environ.pop(TOKEN_ENV, None)
    log = os.path.join(base, "events.log")
    code = r'''
import os, sys, time
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except Exception:
        pass
sys.path.insert(0, os.environ["GPUQ_TOOLS"])
from GPU队列 import gpu_slot
name = sys.argv[1]
with gpu_slot("job-" + name, "selftest"):
    with open(os.environ["GPUQ_LOG"], "a", encoding="utf-8") as f:
        f.write("%s start %.3f\n" % (name, time.time()))
    if name == "A":
        with gpu_slot("nested-inside-A", "nested"):
            pass
    time.sleep(float(sys.argv[2]))
    with open(os.environ["GPUQ_LOG"], "a", encoding="utf-8") as f:
        f.write("%s end %.3f\n" % (name, time.time()))
'''
    env = dict(os.environ)
    env["GPUQ_TOOLS"] = os.path.dirname(os.path.abspath(__file__))
    env["GPUQ_LOG"] = log
    env["GPU_QUEUE_DIR"] = base
    env["GPU_QUEUE_POLL"] = "0.2"
    p = []
    for name, dur in (("A", "1.0"), ("B", "0.4"), ("C", "0.2")):
        p.append(subprocess.Popen([sys.executable, "-c", code, name, dur], env=env,
                                  stderr=subprocess.PIPE, text=True, encoding="utf-8"))
        time.sleep(0.15)
    # timeout 测试：持有者还在时，另一个短超时调用应非零退出
    env_to = dict(env)
    env_to["GPU_QUEUE_TIMEOUT"] = "0.3"
    p_to = subprocess.run([sys.executable, "-c", code, "T", "0.1"], env=env_to,
                          capture_output=True, text=True, encoding="utf-8", timeout=20)
    assert p_to.returncode != 0, "timeout process should fail"

    # 崩溃回收测试：D 持锁后被杀，E 应接手
    code_hold = r'''
import os, sys, time
sys.path.insert(0, os.environ["GPUQ_TOOLS"])
from GPU队列 import gpu_slot
with gpu_slot("crash-holder", "selftest"):
    print("held", flush=True)
    time.sleep(30)
'''
    ph = subprocess.Popen([sys.executable, "-c", code_hold], env=env,
                          stdout=subprocess.PIPE, text=True, encoding="utf-8")
    assert ph.stdout.readline().strip() == "held"
    pe = subprocess.Popen([sys.executable, "-c", code, "E", "0.1"], env=env,
                          stderr=subprocess.PIPE, text=True, encoding="utf-8")
    time.sleep(0.5)
    ph.kill()
    ph.wait(timeout=10)
    pe.wait(timeout=15)
    assert pe.returncode == 0, "E should inherit after holder killed: %s" % (pe.stderr.read() if pe.stderr else "")

    for proc in p:
        proc.wait(timeout=30)
        assert proc.returncode == 0, "job failed: %s" % (proc.stderr.read() if proc.stderr else "")
    lines = [ln.split() for ln in open(log, encoding="utf-8").read().splitlines()]
    seq = [(name, kind) for name, kind, _ in lines]
    assert seq == [("A", "start"), ("A", "end"), ("B", "start"), ("B", "end"), ("C", "start"), ("C", "end"), ("E", "start"), ("E", "end")], seq
    print("GPU队列 selftest PASS: FIFO 串行 / 嵌套放行 / 超时拒绝 / 持有者崩溃回收")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        _selftest()
    elif "--status" in sys.argv:
        print_status()
    else:
        print(__doc__)
