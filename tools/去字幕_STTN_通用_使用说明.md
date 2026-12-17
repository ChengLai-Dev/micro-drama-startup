# STTN-det 去原片烧录字幕 通用工具说明

适用：Cocos 之外的通用的短剧/视频原片烧录白色字幕去除（单行白字黑描边、底部居中或非居中）。  
口径：CUDA 强制、NVENC 强制、不覆盖旧母带、不自动回退 CPU/x264；先标定 → 小样看图 → 再跑全片（AGENTS 硬规则 32）。

## 文件

| 文件 | 作用 |
|---|---|
| `tools\去字幕_STTN_通用.py` | 主程序：字幕掩码 + STTN-det 推理 + 输出（支持 EDL 片段模式 / 整条视频模式 / 小样模式） |
| `tools\去字幕_STTN_通用_配置模板.json` | 配置模板（当前值是按《月薪八千被嫌弃》1080×1920 标定的一组可用值） |
| `tools\字幕带标定.py` | 换剧时自动测原片字幕白芯带/字高，输出建议参数与配置 JSON |

## 换剧 3 步走

```powershell
# 1) 标定本剧字幕带（抽样测原片白芯；看 字幕带标定_preview.jpg 确认绿框正好框住字幕行）
python tools\字幕带标定.py --source "工作区\某剧\原片\第1集.mp4" --step 2.0 `
  --out-dir "工作区\某剧\分析" --out-config "工作区\某剧\分析\去字幕配置.json"
# 也可 --source 传目录，默认 pattern=第{ep}集.mp4，最多取 3 个文件
# 2) 用新配置跑小样（必须看 *_compare.jpg：上=源 / 中=掩码 / 下=去字；白底白字/白衬衫/白气泡/白裙硬样本都过才继续）
python tools\去字幕_STTN_通用.py --config "工作区\某剧\分析\去字幕配置.json" `
  --source-dir "工作区\某剧\原片" --sample 1:1391,2:1062 `
  --sample-out-dir "工作区\某剧\中间产物\去字幕小样"
# 3) 全片（按 EDL 只处理入选画面；EDL 段按镜头边界切块，避免 STTN 跨切镜混帧）
python tools\去字幕_STTN_通用.py --config "工作区\某剧\分析\去字幕配置.json" `
  --edl "工作区\某剧\中间产物\EDL_决策.json" --shot-table "工作区\某剧\索引\镜头表.json" `
  --source-dir "工作区\某剧\原片" --out "工作区\某剧\中间产物\发布版_去字幕_视频_V1.mp4" `
  --progress "工作区\某剧\中间产物\进度_去字幕.json"
# 整条视频模式（不需要 EDL）：
python tools\去字幕_STTN_通用.py --config "..." --video "input.mp4" --out "clean.mp4"
```

> 已存在的 `--out` 默认拒绝覆盖（母带版本化）；确需覆盖才加 `--force`。全片跑完还要做残影复核/抽帧验收（自建或复用 `去字幕V7_残影复核.py` 思路）。

## 配置项速查（`去字幕配置.json`）

- 画面/编码：`width` `height` `fps` `nvenc_preset` `nvenc_cq` `source_pattern`（如 `第{ep}集.mp4`）
- 模型：`sttn_code_dir`（`network_sttn.py` 所在目录）`model_weights`（`sttn.pth`）
- 窗口/输入：`window_y0` `window_h`（固定覆盖字幕带+上下余量）`model_w` `model_h` `stride` `ref_len` `chunk`
- 低分辨率掩码：`model_mask_thresh`（默认 6，防细笔画丢点）`model_mask_dilate` `blend_sigma`
- 只对有字幕帧跑 STTN：`selective_context`（前后各带几帧上下文，默认 3）
- 切块：`max_task_frames`；`shot_table`（可选，同 EDL 段按镜头切）
- 字幕带/白芯：`band_y0` `band_y1`（字幕白芯带上下沿）`white_thresh` `sat_max`
- 主字形判定（认定"这一帧有字幕"）：`primary_min_area` `primary_min_w` `primary_max_w` `primary_min_h` `primary_max_h` `primary_max_fill` `glyph_bottom_min/max` `glyph_center_y_min/max` `glyph_top_split_y` `glyph_top_min_h` `cluster_gap` `min_primary`
- 行包围盒：`center_x` `center_symmetry` `line_x_pad_left/right` `row_y0` `row_y1`
- 行内取白芯种子：`low_white_thresh` `low_sat_max` `dark_thresh`（近黑描边）`near_dark_kernel`
- 掩码膨胀：`dilate_kernel`（宽掩码 15×15）`dilate_iters`（默认 2）

## 已知边界

- 本工具按"单行字幕带"设计：一行字幕内多段/多字都在带内可覆盖；若原片是**双行/多行堆叠字幕**，需把 `band_y0..band_y1` 覆盖到整个字幕块或按行分别处理，且小样必须重验。
- 非居中字幕把 `center_symmetry` 设为 `false`；阈值/几何参数是逐剧标定项，换剧不要直接套用旧值。
- 无主字形帧掩码全 0、原样输出（保护白评论气泡、白衣、亮景等非字幕白色内容）——前提是 `primary_*`/`glyph_*` 已按本剧标定，小样必须含这些硬样本。
- STTN-det 只做画面修复，不做字幕文本识别；发布版仍需把 O 段台词按时间锚写进 ASS。
