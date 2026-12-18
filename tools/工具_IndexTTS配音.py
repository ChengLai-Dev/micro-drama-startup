# -*- coding: utf-8 -*-
# IndexTTS-2.5 本地配音（零样本克隆；支持 <字|PINYIN> 强制读音，如 <饿|E4>）
# 部署目录: 环境变量 INDEXTTS_HOME（默认 D:\Code\downloads\index-tts）  模型: checkpoints_25
# 2026-12-18 接入全局 GPU 队列（tools\GPU队列.py）：多会话同时调用时阻塞排队，同一时刻只跑一个 GPU 任务
# 用法:
#   .venv\Scripts\python.exe tools\工具_IndexTTS配音.py --prompt ref.wav --text "一伙枪手闯进家门" --out out.wav
#   .venv\Scripts\python.exe tools\工具_IndexTTS配音.py --prompt ref.wav --text-file in.txt --out-dir out_dir
# 许可: bilibili 模型使用许可（个人/中小主体免费商用；月活>1亿或年营收>1亿人民币需另行申请）
import argparse
import os
import sys
import time

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
from GPU队列 import gpu_slot  # noqa: E402

ROOT = os.environ.get("INDEXTTS_HOME", r"D:\Code\downloads\index-tts")
sys.path.insert(0, ROOT)
os.environ.setdefault("USE_MODELSCOPE", "true")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", required=True, help="参考音频 wav（本人录音或已授权声音）")
    ap.add_argument("--text", help="要合成的文本")
    ap.add_argument("--text-file", help="UTF-8 文本文件（每行一句）")
    ap.add_argument("--out", help="单句输出 wav")
    ap.add_argument("--out-dir", help="多句输出目录")
    ap.add_argument("--lang", default="ZH")
    ap.add_argument("--duration-factor", type=float, default=1.0, help=">1 变慢，<1 变快，0.5-2.0")
    ap.add_argument("--emo-alpha", type=float, default=1.0)
    ap.add_argument("--emo-text", default=None)
    ap.add_argument("--use-emo-text", action="store_true")
    ap.add_argument("--use-random", action="store_true")
    ap.add_argument("--model-dir", default=os.path.join(ROOT, "checkpoints_25"))
    ap.add_argument("--cfg", default=None)
    args = ap.parse_args()

    cfg = args.cfg or os.path.join(args.model_dir, "config.yaml")
    with gpu_slot("IndexTTS配音", " ".join(sys.argv[1:])[:200]):
        from indextts.infer_v2_5 import IndexTTS2

        t0 = time.time()
        tts = IndexTTS2(
            cfg_path=cfg,
            model_dir=args.model_dir,
            use_bf16=True,
            use_cuda_kernel=False,
            use_torch_compile=False,
            use_qwen_emo=bool(args.use_emo_text or args.emo_text),
        )
        print("model loaded %.1fs" % (time.time() - t0), flush=True)

        jobs = []
        if args.text_file:
            with open(args.text_file, encoding="utf-8") as f:
                for i, line in enumerate(f, 1):
                    s = line.strip()
                    if s:
                        jobs.append(("%03d" % i, s))
        else:
            jobs.append(("out", args.text))

        if args.out_dir:
            os.makedirs(args.out_dir, exist_ok=True)

        for name, text in jobs:
            out = args.out if (args.out and len(jobs) == 1) else os.path.join(args.out_dir, name + ".wav")
            if not out:
                raise SystemExit("need --out (single) or --out-dir (multi)")
            t1 = time.time()
            tts.infer(
                spk_audio_prompt=args.prompt,
                text=text,
                lang=args.lang,
                output_path=out,
                duration_factor=args.duration_factor,
                emo_alpha=args.emo_alpha,
                emo_text=args.emo_text,
                use_emo_text=args.use_emo_text,
                use_random=args.use_random,
                verbose=False,
            )
            print("gen %s %.1fs -> %s" % (name, time.time() - t1, out), flush=True)


if __name__ == "__main__":
    main()
