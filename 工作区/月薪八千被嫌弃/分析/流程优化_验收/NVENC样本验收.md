# NVENC 样本验收记录（《月薪八千被嫌弃》）

- 时间：2026-12-16 12:54:33
- 样本：同源 20s（ep02 10.0–30.0s）解码→subtitles 全链路，500 帧；另测全片 68 段合成 A/B 见补充
- x264 参数：`-c:v libx264 -crf 17 -preset fast -pix_fmt yuv420p`；NVENC 参数：`-c:v h264_nvenc -preset p1 -cq 26 -pix_fmt yuv420p`
- 计时（含解码+CPU 滤镜+编码）：x264 [3.233, 3.033, 3.026] → 中位 3.033s；NVENC [0.87, 0.83, 0.823] → 中位 0.830s；提速 **3.65x**（要求 ≥3x）
- PSNR（NVENC vs x264）：average **49.02 dB**（y 47.84 / min 46.08，要求 ≥40dB）
- 体积：x264 9.18MB → NVENC 8.97MB（-2.3%，要求 ≤+15%）
- 帧数：x264 500 / NVENC 500（要求均为 500）
- 解码探针（ep02 10–30s 解码→null）：CPU 软解中位 0.255s；`-hwaccel cuda` 中位 0.754s；`-hwaccel cuda`+NVENC 全链路 1.278s
- 全片补充（68 段 trim/concat+subtitles，同一 EDL）：x264 46.17s / NVENC 12.15s = 3.80x，PSNR average 48.91dB，体积 +1.9%（另测，非 20s 判定项）
- 结论：**PASS —— 阶段5 合成默认 NVENC（p1 cq26）；解码保持 CPU 软解**
- 判定项：{"speedup_ge_3x": true, "psnr_avg_ge_40": true, "size_ratio_le_1.15": true, "frames_match": true}
