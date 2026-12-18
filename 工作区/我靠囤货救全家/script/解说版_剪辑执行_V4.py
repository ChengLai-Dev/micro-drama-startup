# -*- coding: utf-8 -*-
# 《我靠囤货救全家》解说版 剪辑执行脚本（看片版 V4，2026-12-18）
# 规则与口径：
#   - 成片规格：1080×1920 / 24fps（原片 24fps，源片 1080×1920 烧录字幕）/ h264 NVENC p1 cq26 + AAC 192k 48k stereo
#   - 结构：46 N（解说）+ 9 O（原声簇，含 1 段无台词动作）＝ 55 段；总 3813 帧 = 158.88s（2:38.9，用户目标 2–3 分钟内）
#   - 2026-12-18 发布版去字幕残影根治：script\阶段4_生成EDL.py 的 N_MAP 已换镜 N001→ep13 f930–978、N014→ep05 f97–150
#     （仅发布版去字幕母带 V5 重跑使用；已交付的 审核片_V5 / 看片版_V5 保留旧 N001 ep01 f543–591 / N014 ep05 f174–227，未重出）
#   - 2026-12-18 发布版 V6 连切修复（阶段 B）：N008→ep14 f589–644(shot13)、N012→ep06 f533–583(shot12)、
#     N045→ep01 f374–413(shot9)、O007→ep15 f240–300、O008→ep15 f462–749；仅发布版 V6 重出，未重出审核片/看片版（详见 审核\连切修复记录_V6.md）
#   - 解说词定稿：解说词\解说词定稿_V1.md（2026-12-18 写法：`/`=句内停顿但字幕不显示；空格=只作排版不产生停顿；<字|PINYIN>=强制读音）
#       V4 阶段7 漏洞审 MF-01 回改：N046「对头站在门外 / 眼睛都看直了」→「大哥抬头一看 / 眼睛都看直了」
#       （配 ep15 f755–805 楚景川（大哥）抬头仰望画面，原字幕「这…庄园下面什么时候有这种东西？」；O008 尾段 f697–754 同改归属楚景川）
#   - TTS：本地 IndexTTS-2.5，参考音色 解说配音\参考音色.wav（个人录音/已授权）；duration_factor=0.87（校准区间 0.85–1.00）
#   - 语速（2026-12-18 口径）：发声速度 = 解说总字数 ÷ Σ(每句 trim − 句内 ≥0.08s 停顿) = 7.046 字/秒（目标 6.8–7.2，硬上限 7.2）；
#       逐句发声速度中位 7.14 / p90 7.59（≤7.4 / ≤7.8 达标）；句内 ≥0.4s 停顿 0 处；相邻 N 句静音 ≤0.18s（实测 extra 0.12–0.16s）
#   - N 段：frames = ceil((trim_s + 0.12) × 24)，TTS 入场延迟 0.05s，尾气口 ≥0.07s；原片 0 电平静音
#   - O 段：原片全电平；入点 ≤ 本句字幕亮帧且含 ≥0.3s 同镜预卷；出口余量撞下一声/镜头边界/闪白时回调小余量并在 EDL 逐段注明
#   - 字幕：单轨 ASS（审核片/看片版保留原片烧录字幕→N 段双字幕注明）；FS=100、MarginV=668、粗体白字黑边（outline 4）、
#       PIL 75px≈libass 白芯宽；解说白芯底 y1241 在原字幕白芯顶 y1250 上方 9px；单行不换行、每条实测宽 ≤952px（实测 max 922）
#   - 编码：单 pass（多输入 -ss 预卷 0.5 帧 + trim=end_frame 精确帧号 + concat + subtitles 烧录）一次编码；整片仅片尾 0.15s 淡出
# 执行入口（按顺序）：
#   1) python script\阶段5_TTS生成.py --ver V1 --ref-audio 解说配音\参考音色.wav --duration-factor 0.87   （IndexTTS venv python）
#   2) python script\阶段5_TTS裁剪.py --ver V1
#   3) python script\阶段4_生成EDL.py           （N_MAP / O_LIST 定帧表；校验 N 段长、无 bright、同集零重叠）
#   4) python script\阶段5_合成.py --encoder nvenc --out 审核片_V4.mp4
#   5) python script\步骤8_机检关卡.py --video 成片\审核片_V4.mp4 --ver V4 --tts-ver V1   （exit=0 才可交看片版）
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    steps = [
        [sys.executable, os.path.join(ROOT, "script", "阶段4_生成EDL.py")],
        [sys.executable, os.path.join(ROOT, "script", "阶段5_合成.py"), "--encoder", "nvenc", "--out", "审核片_V4.mp4"],
    ]
    for cmd in steps:
        print("RUN", " ".join(cmd), flush=True)
        r = subprocess.run(cmd, cwd=ROOT)
        if r.returncode != 0:
            return r.returncode
    print("DONE（TTS 生成/裁剪见文件头第 1–2 步，需 index-tts venv python；本脚本只重算 EDL 并重渲染）", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
