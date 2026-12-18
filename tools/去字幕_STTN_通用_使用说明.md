# STTN-det 去原片烧录字幕 通用工具说明（2026-12-18 升级：一键入口＋稳健掩码＋独立验收）

适用：Cocos 之外通用的短剧/视频原片烧录白色字幕去除（单行白字黑描边、底部居中或非居中）。
口径：CUDA 强制、NVENC 强制、不回退 CPU/x264；不覆盖旧母带（版本化）；先标定 → 硬样本小样目检 → 再跑全片（AGENTS 硬规则 32）。
> 2026-12-18 升级把《我靠囤货救全家》V5 去字幕残影根治的经验固化为通用能力：**一键入口 `工具_去字幕一键.py` ＋ 稳健掩码 `去字幕_稳健掩码.py` ＋ 独立验收 `去字幕_独立验收.py`**。`去字幕_STTN_通用.py` 单工具入口保留，但**配置必须用该剧 calibrate 后的 `分析\去字幕配置.json`**（模板不再含像素标定值，直接拿模板传 `--config` 会报缺标定键退出）。
> 2026-12-18 通用化修正：**通用模板 `去字幕_STTN_通用_配置模板.json` 只保留算法/模型/编码默认值，不再携带任何剧的像素标定值**（width/height/fps/band_*/row_*/primary_*/glyph_*/window_*/center_x/cluster_gap）。标定值只来自该剧 `分析\去字幕配置.json`（由 `字幕带标定.py`/`calibrate` 写出，带 `_calibrated: true` 与 width/height/fps/source_pattern）。`sample/run/qa/patch/suggest` 若该剧未标定或分辨率/fps 与源不符会直接拒绝，不再静默套用别剧参数；独立验收时间轴按 EDL/cfg fps 换算（不再写死 24fps），稳健掩码/QA 的像素类默认值按 `height/1920` 自动缩放（显式配置不缩放）。

## 文件表

| 文件 | 作用 |
|---|---|
| `tools\工具_去字幕一键.py` | **推荐入口**：`--step calibrate|sample|run|qa|patch|suggest|all`；每步可独立重入，断点续跑（已出产物复用/版本自增）。`--selftest` 纯 CPU 逻辑自检 |
| `tools\去字幕_稳健掩码.py` | 稳健掩码模块：基础掩码活跃帧放宽 seed（灰描边/细笔画）；`forced_rects` 单字/双字整行矩形掩码；`forced 候选自动发现`（默认只报告）。`--selftest` |
| `tools\去字幕_独立验收.py` | 独立验收模块：原片 vs 母带差异残字检测（弱 masker 之外的第二判据）＋ GPU RapidOCR 逐条分类＋全段字幕带拼页。`--selftest` |
| `tools\去字幕_STTN_通用.py` | 底层 STTN-det 执行器（掩码/推理/小样/EDL 片段/整条视频模式）；一键入口复用其切块、推理、进度、NVENC 口径 |
| `tools\去字幕_STTN_通用_配置模板.json` | 通用**算法默认模板**（不含任何剧像素标定；新剧标定值写在该剧 `分析\去字幕配置.json`；可配置 `robust_mask`/`qa`/`hard_sample` 非像素开关） |
| `tools\字幕带标定.py` | 换剧自动测原字幕白芯带/字高并生成配置与 `字幕带标定_preview.jpg`（一键入口 calibrate 自动调用） |

## 换剧标准 4 步（最简命令，在仓库根执行）

```powershell
# 1) 标定（新剧无 分析\去字幕配置.json 自动样本标定；已有则复用只打印；fps 从 EDL/原片自动取，不写死）
python tools\工具_去字幕一键.py --drama-dir "工作区\<剧名>" --step calibrate
#    看 工作区\<剧名>\分析\字幕带标定_preview.jpg：绿框应正好框住原字幕行

# 2) 硬样本小样（自动挑 12–20 个最高风险字幕帧 + forced 候选提示；出 源/掩码/去字 对比图，逐张目检）
python tools\工具_去字幕一键.py --drama-dir "工作区\<剧名>" --step sample
#    可选：--extra-sample 13:930,13:950（额外人工样本） --forced-rect 5:7-11（临时加单字强制段）
#    逐张看 中间产物\去字幕小样_自动*\*_compare.jpg（上=源 / 中=稳健掩码 / 下=去字）；小样不过先调配置/填 forced_rects

# 3) 全片 EDL 去字幕（输出 中间产物\发布版_去字幕_视频_V1.mp4；已存在自动取 V2/V3…，不覆盖旧母带）
python tools\工具_去字幕一键.py --drama-dir "工作区\<剧名>" --step run

# 4) 独立验收（残字差异检测 + GPU RapidOCR + 拼页 → 审核\发布版抽检\<母带名>_qa.json/.md）
python tools\工具_去字幕一键.py --drama-dir "工作区\<剧名>" --step qa
#    若 FAIL（残字问题帧/待核）：二遍残字修补 → 再 qa
python tools\工具_去字幕一键.py --drama-dir "工作区\<剧名>" --step patch   # 输出新版本母带 V{N+1}
python tools\工具_去字幕一键.py --drama-dir "工作区\<剧名>" --step qa --clean 中间产物\发布版_去字幕_视频_V{N+1}.mp4
```

- 想一键跑到 qa 出报告：`--step all`（calibrate→sample→run→qa；注意 sample 需人工看对比图，自动流程只出图不判 PASS）。qa FAIL 时按报告继续 `--step patch` → `--step qa`。
- 高风险亮底/白衣镜头可先看换镜建议（不改 EDL）：`--step suggest [--top 6]` → `审核\发布版抽检\换镜建议.json/.md`（列同长度、无 bright、未与同 EDL 其他段重叠、单镜连续、低亮度候选镜头）。
- 通用参数：`--edl`（默认 `<剧>\中间产物\EDL_决策.json`）、`--shot-table`（默认 `<剧>\索引\镜头表.json`）、`--source-dir`（默认 `<剧>\原片`）、`--config`（默认 `<剧>\分析\去字幕配置.json`）、`--clean`（qa/patch 默认取最新 `中间产物\发布版_去字幕_视频_V*.mp4`）。

### 各 step 说明

| step | 做什么 | 产物 / 注意 |
|---|---|---|
| `calibrate` | 检查该剧配置是否齐（缺文件/缺标定键/分辨率或 fps 与源不符 → 自动重新标定，`--recalibrate` 强制）；已有完整且规格一致的标签配置只打印不改文件；`字幕带标定.py` 自动探测源宽高/fps 与命名，写 `width/height/fps/source_pattern/_calibrated`；重标定时保留旧配置里的 `robust_mask.forced_rects` 等手填块 | `分析\去字幕配置.json`、`分析\字幕带标定_preview.jpg` |
| `sample` | 从 EDL 各段字幕活跃帧按风险分（字幕带白芯/低饱和占比 0.55＋亮像素占比 0.25＋平均亮度 0.20）排序挑 `hard_sample.count`（默认 16，建议 12–20）个最高风险帧，每段最多 `max_per_seg` 防扎堆；支持 `--extra-sample`；同时输出 forced 候选提示；用**稳健掩码**跑 STTN 出源/掩码/去字三格对比图 | `中间产物\去字幕小样_自动[_V2..]\epXX_fNNNNN_compare.jpg`、`_clean.jpg`、`sample_manifest.json`、`forced候选.json`；已存在目录自动版本化，显式 `--sample-out-dir` 已存在需 `--force` |
| `run` | 复用 `去字幕_STTN_通用.py` 的 EDL 切块（镜头边界+`max_task_frames`）/进度 json/NVENC p4 cq19 口径，用 `RobustMasker` 从原片整片去字幕；输出帧数强制等于 `edl.total_frames`；NVENC 失败非零退出不回退 | `中间产物\发布版_去字幕_视频_V{N}.mp4`（默认自增版本，拒绝覆盖；显式 `--out` 已存在需 `--force`）、`进度_去字幕_<out名>.json`、`forced候选_<out名>.json` |
| `qa` | **独立验收**：① 逐帧独立差异残字检测（不依赖去字幕掩码）② RapidOCR(GPU) 每 `ocr_interval` 帧（默认 2）扫字幕带，显式 CUDA provider 自检失败即退出 ③ 命中逐条分类 `字幕残留/画面自然文字/误检/待核` ④ 全段每段 3 个原字幕活跃帧裁字幕带拼页 | `审核\发布版抽检\<母带名>_qa.json`、`_qa.md`、`字幕带抽检_<母带名>\page_XX.jpg`、`抽检清单.json`、`_ocr_cache\*.json`；残字 0 且待核 0 → PASS(exit 0)，否则 exit 1 |
| `patch` | 自动二遍残字修补：用独立残字判据定位残字像素（只掩残字连通域并 15×15×2 膨胀，不整片乱掩）→ 同段连续残字帧＋上下文同块 STTN 再 inpaint → 拼回母带输出新版本；`--dry-run` 只列残字段；`--max-groups N` 调试 | 新母带 `发布版_去字幕_视频_V{N+1}.mp4`（或 `--out`）、`审核\发布版抽检\<原母带名>_patch.json`；之后重跑 `--step qa --clean 新母带` |
| `suggest` | 只报告不改 EDL：评估 N 段字幕带风险（Top `--top`，默认 6），用 `索引\镜头表.json`+`索引\镜头字幕状态.json` 找同长度、无 bright、未与同 EDL 其他段重叠、单镜连续、低 `luma_max` 的候选源镜 | `审核\发布版抽检\换镜建议.json/.md`；换镜由主 Agent 改 `script\阶段4_生成EDL.py` 的 N_MAP 并重跑 EDL（确认总帧数不变/同集零重叠/无 bright） |

## 稳健掩码配置（`配置模板` → `robust_mask` 块；可被剧配置 `分析\去字幕配置.json` 同名块覆盖）

> 下列默认值参考《我靠囤货救全家》V5 实战（2026-12-18）。换剧可沿用（像素类默认值会按该剧 `height/1920` 自动缩放），但 `band_*/row_*/primary_*/glyph_*` 必须用该剧标定值；硬样本小样通过后再跑全片。

| 键 | 参考默认 | 说明 |
|---|---|---|
| `enabled` | `true` | `false` 退化为旧 `SubtitleMasker`（旧行为） |
| `seed_white_min` / `seed_white_sat_max` | 200 / 75 | 稳健 seed 白芯判定 `min(rgb)>200 且 max-min<75` |
| `seed_dark_thresh` / `seed_near_dark_kernel` | 135 / 21 | 近黑描边 `min(rgb)<135`，21×21 邻域（旧 `dark_thresh=95` 会漏灰描边笔画） |
| `bbox_pad_left/right/top/bottom` | 16/17/8/9 | 在基础掩码 bbox 外扩范围（并集原掩码后再 15×15×2 膨胀） |
| `forced_rects` | `[]` | 单字/双字等基础掩码整帧漏检的**强制整行矩形掩码**段，见下 |
| `forced_pad_left/right/top/bottom` | 18/19/10/11 | 强制矩形按白芯连通域 bbox 外扩 |
| `forced_comp_min_area` / `forced_y_min_margin` / `forced_y_max_margin` | 15 / 4 / 11 | 强制矩形内白芯连通域过滤条件 |
| `forced_fallback_half_w` / `forced_fallback_y_pad_top/bot` | 0.28 / 3 / 12 | 强制帧无白芯连通域时兜底矩形（绕 `center_x` 半宽占 W 比例） |
| `auto_discover_forced` | `true` | 自动发现 forced 候选并报告（写入 sample/run 目录 `forced候选*.json` 并打印） |
| `auto_forced_min_white_px` | 1500 | 候选帧最小白芯像素数（单字字幕实测约 2000+） |
| `auto_forced_extend_min_white_px` / `auto_forced_extend_max_frames` | 120 / 8 | 把候选两侧淡入淡出邻帧并入区间（每侧最多 N 帧；防填 forced 后尾帧残留） |
| `auto_forced_apply` | `false` | 默认只报告不自动套用（宁保守，不乱掩人物白衬衫整片）；设 `true` 才自动并入 run 的 forced_rects |

### `forced_rects` 怎么填、何时用

- 何时用：原片出现 **1–2 个字**的短字幕（如「爸」「一天」「这」），旧 `SubtitleMasker` 因 `min_primary=2` 等几何门限整帧返回 0 → V1 完全不会处理这些帧。先跑 `--step sample` 或让 run 打印的 **forced 候选**（判据：基础掩码=0 但白芯>=1500 且存在宽松字形几何），或 qa 报告里发现整字残留；**目检候选帧确认是字幕而不是白色纸箱/道具**后再填。
- 怎么填：剧配置 `分析\去字幕配置.json`（或模板）里：
  ```json
  "robust_mask": {
    "forced_rects": [
      {"ep": 5, "start_frame": 7, "end_frame_excl": 11, "note": "「爸」单字"},
      {"ep": 5, "start_frame": 234, "end_frame_excl": 250, "note": "「一天」双字"},
      {"ep": 15, "start_frame": 749, "end_frame_excl": 764, "note": "「这」含淡入淡出尾帧"}
    ]
  }
  ```
  区间是源帧 `[start_frame, end_frame_excl)`；**同一句字幕的连续帧要整段都写**（STTN 若看到邻帧同位置有字会「抄字」回填，所以整段全掩码）。临时调试可用 `--forced-rect 5:7-11`（可多次）。
- 自动候选边界：只报候选、不自动改（`auto_forced_apply=false`）。实测候选可能混入白色纸箱/道具（囤货实测 ep10 f358–360 即此类）→ 必须目检排除后再填，不要一键全信。
- 整行范围原则：稳健 seed 只覆盖「描边偏灰/细笔画」等漏 seed 笔画（仍按原字幕行 bbox 与 15×15×2 膨胀），不会把人物白衬衫整片当字幕。

## 独立验收怎么读（`审核\发布版抽检\<母带名>_qa.md/.json`）

- **结论**：`PASS` = 残字问题帧 0 且 OCR 待核 0；`FAIL/需处理` 给出残字问题帧段（段/集/out 帧区间/源起帧/最大残字px）→ 用 `--step patch` 二遍修补后重跑 qa。
- **残字检测（独立差异判据，与去字幕掩码不同源）**：只在原片里找「字形几何＋有暗描边证据」的白芯连通域作候选笔画；若母带同一批像素仍是亮白且保留字形结构（高纯白、或整字保留、或暗描边仍在）→ 判残字。这样能把「漏 seed 的灰描边笔画/整段残字」检出，而把「白底/白衣被 STTN 正常补成亮面」排除（实测 V5 母带 0 帧；旧 V4 母带 243 帧残字，含 O008 尾「这」、N007/N019/N021/N025/O004 等）。
- **OCR 命中分类**（每条给 bbox/分数/依据）：
  - `字幕残留`：命中框与同帧独立残字连通域重叠（在残字问题清单里）；
  - `画面自然文字`：命中框在字幕行几何外（如地府石碑「奈何桥」、零食包装、摆件），或字幕带内但原片/母带该区基本一致（场景固有文字/图案）；
  - `误检`：字幕行几何内但低分单字 / 单字远离居中字幕线（画面边缘摆件纹样误读）/ 命中区母带白芯占比<0.10（非白字结构，OCR 误读物体图案纹理）；
  - `待核`：字幕行几何内、母带相对原片被改动、有白芯且无残字证据 → 进「待人工复核」列表，需看图确认（可能 STTN 涂抹出字状纹理）。
- **全段字幕带抽检拼页**：`字幕带抽检_<母带名>\page_XX.jpg`（每段 3 个原字幕活跃帧，crop y=band_y0-63..band_y1+33，15 格/页），`抽检清单.json` 记录每格段/帧/源帧；必须逐页目检。
- **OCR 缓存**：`审核\发布版抽检\_ocr_cache\ocr_<hash>.json`，key=母带名+大小+mtime+带区+间隔+阈值+provider；重跑 qa 秒级复用，`--force-ocr` 强制重算。RapidOCR 初始化后强制校验 `CUDAExecutionProvider`，不通过直接退出（不回退 CPU）；改了视频文件缓存自动失效。
- 注意：`qa` 的残字阈值/OCR 间隔等在配置 `qa` 块（模板默认值即参考值）：`ocr_interval=2`、`ocr_score_thresh=0.5`、`residual_min_px=60`、`residual_eq_tol=20`、`residual_hi_white=235`、`residual_hi_frac_min=0.6`、`residual_keep_lt=0.35`、`residual_dark_m_ge=0.2`、`residual_dark_s_min=0.30`、`contact_frames_per_seg=3` 等；`hard_sample.count=16`/`max_per_seg=2`。

## 已知边界

- **STTN 模型上限**：亮底/白衣/白墙/条纹/白床品等低对比背景，STTN 补洞可能留涂抹/条纹糊或残笔画（如囤货旧 N001 婴儿米色床品、旧 N014 条纹白衬衫）；此时优先换镜（`--step suggest` 列候选），或换同长度干净源镜后重跑；`--step patch` 只补残字像素，不改造型涂抹。
- **单字/双字字幕**：基础掩码可能整帧=0，必须靠 `forced_rects` 或 `auto_forced_apply`（默认关，候选需目检）；只填真字幕帧，别把白色道具/白衬衫误当字幕。
- **OCR 只能辅助**：OCR 可能把「奈何桥」刻字/包装/金色摆件/棒棒糖纹理读成汉字；所以分类要结合几何（是否在居中字幕行、字高）与独立残字证据，不靠 OCR 单独判 FAIL；`待核` 必须人工看图，不能直接当残字。
- **独立验收判据的盲区**：残字差异判据基于「原片 vs 母带」像素与原片字形几何，若原片字幕颜色非白、或残字完全被改写成非现状，可能漏；所以 qa 同时要求拼页人工目检（每段 3 帧）＋ OCR。qa PASS ≠ 人工目检可省。
- **旧工具兼容**：`去字幕_STTN_通用.py` 仍可直接用（小样/EDL 全片/`--video` 整条视频），但它的掩码是旧 `SubtitleMasker`（会漏灰描边 seed 与单字），新剧请优先走 `工具_去字幕一键.py`；配置模板新块旧工具会忽略不影响读取。

## 参考默认值来源（《我靠囤货救全家》V5 实战，2026-12-18）

- 问题：旧 `SubtitleMasker`（`dark_thresh=95`、`min_primary=2`）导致 V1–V4 母带残留 N007/N009/N014/N015/N019/N020/N021/N025/O004/O007/O008 尾「这」/N046「这」等白色残笔画/整字/鬼影；旧复检用同一弱 masker 自查存在盲区。
- 根治：`script\重跑发布版去字幕_稳健掩码_V5.py` 全片稳健掩码重跑（2337 活跃帧）＋ N001 换 ep13 f930–978、N014 换 ep05 f97–150 两处换镜；本通用工具把同一套口径参数化固化为 `robust_mask` 默认值；独立验收判据由 V5（0 误报）与 V4（检出 243 帧）双验证。
- 本剧留档脚本（只读参考，不删）：`工作区\我靠囤货救全家\script\重跑发布版去字幕_稳健掩码_V5.py`、`修补发布版残字_V5.py`、`抽检发布版字幕带_V5.py`；详细记录 `审核\发布版_N001修正记录.md`。
- 升级改动与验证记录见 `tools\去字幕工具升级记录_2026-12-18.md`。

## 旧单工具用法（仍然可用）

```powershell
# 小样模式（旧掩码；新剧建议改用一键 --step sample 的稳健掩码）
python tools\去字幕_STTN_通用.py --config "工作区\<剧名>\分析\去字幕配置.json" --source-dir "工作区\<剧名>\原片" --sample 1:1391,1:1455 --sample-out-dir "工作区\<剧名>\中间产物\去字幕小样"
# EDL 全片模式（旧掩码）
python tools\去字幕_STTN_通用.py --config "..." --edl "工作区\<剧名>\中间产物\EDL_决策.json" --shot-table "工作区\<剧名>\索引\镜头表.json" --source-dir "工作区\<剧名>\原片" --out "工作区\<剧名>\中间产物\发布版_去字幕_视频_V1.mp4" --progress "工作区\<剧名>\中间产物\进度_去字幕.json"
# 整条视频模式（不需要 EDL）
python tools\去字幕_STTN_通用.py --config "..." --video "input.mp4" --out "clean.mp4"
```
