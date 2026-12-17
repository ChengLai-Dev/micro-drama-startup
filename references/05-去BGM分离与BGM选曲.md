# Reference 05：去 BGM 分离与 BGM 选曲（定版）

> 状态（2026-12-15 清理后）：本文为纯原声备选线的历史经验与模型/许可笔记；**旧工作区与脚本/产物已全部删除**，文中 V9/V10/V11/V13、旧路径、旧成片尺寸均为历史记录，不存在对应现存文件。主文件硬规则 8/9（原声素材不拼词不补音、人耳优先）继续适用。**解说版发布版不依赖去 BGM 资产**（解说段原片 0 电平静音，O 段原电平），BGM 口径见本文件末节（发布版从剪映曲库/授权曲目铺乐、高潮停乐）。

## 任务定义

- 输入：V9 成片（人声+BGM+音效混音，近单声道双复制，左右相关 0.98-1.0）。
- 输出：只留人声+必要音效的干声底板，用户自己铺一条全程统一的配乐/配音（拉满全片）。
- 硬约束：台词一字不改、不拼词、不补音；画面与 V9 帧完全一致（4597 帧/153.233s，ffprobe 实测；旧文档的 4614/153.8 与文件不符已订正），只换音轨。

## 为什么难：任务错位（核心结论，先读这段）

- 音乐分离模型（Spleeter/Demucs/MDX/RoFormer/SCNet 全代）学的是“唱歌人声 vs 伴奏”，**没有音效这个类**：泼水、开窗、脚步这类动作声必然掉进 other 轨被丢，是任务定义问题，不是参数问题。换更强的同类模型（BS-RoFormer SDR 11.9、MelBand 11.3、SCNet-Roformer 2026-11-30 权重等）只提高唱歌人声分离度，对短剧诉求无任务优势。
- 真正对口的是**电影三轨分离**（dialog/music/effects）：2021 年 DnR 把任务重新定义为三轨；2023-06 MVSEP-CDX23 第一个实用可跑（DnR test dialog SDR 14.18、effect 7.92，3 检查点集成 14.68/8.48）；2024 年 DnR v3 + Bandit v2 成熟一代（多语言对白、剔除唱歌声对 music/effects 的污染，speech 12.29/sfx 10.82/music 9.06）；2024-11 MVSEP DnR v3 集成（SCNet+MelBand）speech 12.81/sfx 11.67/music 10.15。
- 正确用法：**取 dialog + effect 求和、只丢弃 music**（DnR 类模型会把大笑/喊叫等表演型人声误判进 effects，求和可保住）。但实测合成垫乐 BGM 会被分进 effect 轨（见下 A/B），所以间隙不能直接用 dialog+effect 全电平，必须低电平保留环境声（见 V12 配方）。
- 语音增强线（DeepFilterNet 2021、Resemble Enhance 2023、ClearVoice/MossFormer2 2024）是降噪不是音乐分离，同样丢音效，不作主方案。
- 时间线速查（旧→新）：2019 Spleeter/Open-Unmix → 2021-04 Demucs v2、2021-10 DnR/MRX 三轨任务、2021-11 MDX-Net/Hybrid Demucs v3 → 2022-11 HTDemucs → 2023 MDX23C、CDX23、Bandit v1、BS-RoFormer（论文 2309.02612）、Mel-Band RoFormer（论文 2310.01809）→ 2024 Bandit v2/DnR v3、SCNet（2401.13276）、Kim 权重公开 → 2025 SCNet XL IHF、BS-RoFormer 2025.07 → 2026 SCNet-Roformer/SubRoformer/BS-PolarFormer（全是音乐两轨，无任务优势）。许可注意：Kim MelBand MIT 干净；BS-RoFormer viperx 权重无明确许可仅内部测试；Bandit v2 权重 CC BY-SA 商用需核对。

## A/B 样音实测（四段：泼水+台词 / 响亮台词 / 纯 BGM 间隙 / 软声「婶子」39.68 起音段）

| 指标 | CDX23 | Kim MelBand | Demucs htdemucs |
|---|---|---|---|
| 纯 BGM 间隙残留（dialog/vocals 轨） | **−34.3dB** | −7.7dB | −6.4dB |
| 泼水保真（dialog+effect / vocals） | **−0.2dB** | −11.2dB | −0.8dB |
| 响亮台词转写 | 正确 | 正确 | 正确 |
| 软声「婶子」段 | dialog 漏转（只剩「我回来…」） | 转出「沈子我回来…」 | 转出「沈子我回来…」 |

关键细节：CDX23 的 effect 轨在纯 BGM 段也含垫乐（dialog+effect 合计残留 −1.2dB），所以"dialog+effect 全电平求和"在间隙会把垫乐带回来——间隙必须低电平或门控，这正是 V12 配方的由来。

## 已交付版本与已知缺陷

- **V10**（历史脚本已删除）：Demucs vocals + ASR 台词窗增益（台词 1.0/间隙 0.12）+ 间隙瞬态原混音恢复（RMS>0.25 窗口 ×0.8）。指标：稳态间隙 −16.1dB、台词 −1.0dB。缺陷：间隙动作声靠瞬态门限捞回，低强度环境声仍被压。
- **V11**（历史脚本已删除）：CDX23 dialog（间隙）+ Kim vocals（台词窗）+ CDX effect（间隙瞬态 ×0.9）组合。指标：稳态间隙 −15.6dB、台词 −0.3dB。**已知缺陷（用户已指出）**：开窗段（ep1 14.2-18.4）窗扣声/脚步/环境声低于瞬态阈值被门控到近乎静音（实测 −60dB 级空洞），听感音效断裂。根因：间隙只用了 dialog 轨、effect 只给大瞬态，低强度连续环境声无轨可走。

## V12 方案（已定，下个会话直接实施，不要再从头调研）

间隙 stem 改为 **CDX dialog + CDX effect×0.3 连续低电平保留**（环境声不断裂、垫乐残留被压在用户自铺配乐之下），瞬态大音效（泼水）effect 全电平 ×0.9，台词窗仍用 Kim vocals（ASR 短段掩码 −1.0s 预卷保住软起音如「婶子」39.68）；切换 0.3s 平滑。其余管线（EDL、台词窗判定、响度）不动。
验收（缺一不过）：①开窗段（成片 0:00-0:04）窗扣/脚步声连续、无数字静音空洞（逐 50ms RMS 不得跌破 −45dB 而原片此处有声）；②泼水段（成片约 1:01）瞬态保留；③软台词段（约 1:22「婶子我回来…」）Whisper 转写含「沈子」且人耳可闻；④稳态间隙压低 ≥14dB、台词保留 ≥−1.5dB。产物命名 `测试版V12_去BGM版.mp4`，脚本由 V11 版改音轨合成段即可。

## V12 实施与 V13 修复（2026-12-13，用户听验定版）

- **V12 按上配方实施后，为满足 ④ 给 effect 加了高电平软压缩（增益 0.3→0.045）**：纯 0.3 实测稳态仅 11.1dB。结果稳态 14.49dB 达标、开窗无 −45dB 空洞，但用户听验指出开窗音效有问题——实测根因是瞬态门关闭后窗扣衰减尾巴（0.28–0.44s、1.12–1.24s）被压缩打到 −21dB/−15dB（输出约 −42dBFS），听感“咔哒后骤然静音”；起音也被压 −17dB。V12 已废弃不采用（文件保留备查）。
- **V13 修复**（历史定版，脚本与产物已删除，配方保留）：取消压缩，effect 增益改为峰值跟随连续增益（基线 0.3，随 effect 轨 20ms 峰值升至 0.9、100ms 平滑，仅非台词/Kim 静默时；瞬态 RMS 门 ×0.9、台词窗 Kim 底床填充与 V12 同）。实测（成片解码）：开窗尾巴恢复至 −5.6dB、起音 −6.2dB、开窗 0 空洞、全片 effect 大响声窗空洞 0/743（V11 为 215）、泼水主峰 −1.04dB/尾巴 −4.1dB、台词 −0.34dB；代价是 V11 口径稳态压低降至 **9.0dB**（该口径含真实音效尾巴，与保真天然冲突；纯垫乐窗压低仍 20.2dB）。软台词 Whisper 三版同为「人子+完整句」、与 V9 原片同转写（沈→人系 Whisper 固有误听，非损失）。用户听验结论：“感觉好挺多、可以”。
- 后续若铺乐后觉得间隙垫乐残留明显，可在 V13 基线上往折中增益（峰值增益上限下调）回退，脚本改 `geff` 一处即可，不要重跑分离。

## 本地资产与环境（已装好，不要重下）

- Demucs 权重：`%USERPROFILE%\.cache\torch\hub\checkpoints\955717e8-8726e21a.th`（84MB，手动 curl 下，sha256 前缀 8726e21a 校验通过；torch.hub 自动下载曾哈希失败）。
- Kim 权重：`%USERPROFILE%\.cache\melband-roformer-infer\melband-roformer-kim-vocals\MelBandRoformer.ckpt`（913MB，sha256 87201f4d…校验通过）；`melband-roformer-infer` 已 pip 安装，跑时需 `PYTHONUTF8=1`（否则其日志的勾号在 GBK 控制台崩溃）。
- CDX23 运行目录：`D:\Code\temp\zujhai_watch\ab\cdx23run\`（inference.py + models\97d170e1-dbb4db15.th 单检查点；vendored demucs4 缺 apply 模块，实际用 pip 版 demucs 加载同一 checkpoint，已跑通）。三检查点集成版另外两个权重在 GitHub Release v1.0.0（a778de4a/e41a5468），需要时按同法 curl 预置。
- audio-separator 已 pip 安装但其模型注册表拉取有本机 SSL 问题（已用环境变量 AUDIO_SEPARATOR_MODEL_DIR + 手动 download_checks.json 绕行到列表阶段）；现管线不用它、走 CDX23/Kim 直连推理，勿再为它折腾注册表。
- 中间产物：`D:\Code\temp\zujhai_watch\bgm\`（V10）、`bgm11\`（V11，含 mix/cdx_out/kim_out）、`ab\`（A/B 样音与脚本 ab_run.py）、`splice\`（波形/频谱复验小样）。全片分离缓存可复用，改配方时不必重跑模型分离，只需重合成音轨段。

## BGM 选曲与铺乐口径（2026-12-15 现行）

- 发布版必须铺 BGM：优先**剪映曲库内选定/缓存导出**（站内授权闭环，导出的缓存文件拷进该剧 `BGM\` 防清缓存）或用户自备已授权曲目；看片版可暂不铺，但交付须注明“未铺 BGM”。
- 铺乐规格（2026-12-16 用户定版开停规则）：目标约 RMS −28dBFS（旁白下不抢人声）；**默认全片（所有解说段与所有 O 原声段）保持我们的 BGM 开启；仅当某 O 原声段同时满足“高潮片段”且“该段原片本身已有 BGM”时，才关闭我们的 BGM（整段停乐、前后各 0.5s 淡出/淡入）；其余段落一律不关我们的 BGM，不得整段静音或压到听不见。** 停乐段机检验 BGM 声部数字静音，其余段落验 BGM 声部持续开启；是否高潮＋原片自带 BGM 及最终曲目/起点/停乐段写入该剧规格锁定 json。
- 旧样板曾用剪映曲库缓存版《Time Back》从曲子 0:24 起并在高潮段停乐；**旧 BGM 文件已随工作区删除，新剧须重新选定/缓存导出**。
- 当前可用资产：`D:\Code\downloads\短剧BGM\` 现仅剩 `万金油\README_未下载清单_2026-12-13.md`（旧 Mixkit 8 首已清理）。流媒体会员/购听文件≠商用同步权，未获商用授权曲目（含 Fesliyan 未完成捐赠许可者）禁止变现发布。

### 原清单（历史留档）

- 旧 Mixkit 8 首免费商用（无需署名、禁止单独转售原文件；文件已清理）：`01-紧张悬疑对峙`（Fright Night 1:41、Echoes 3:46）、`02-催泪钢琴情感`（Silent Descent 2:40、Piano Reflections 3:19）、`03-爽点打脸逆袭`（Epical Drums 03 3:03、Driving Ambition 1:42）、`04-温馨乡村日常`（Fun at the Farm 1:46、Relaxing Country 1:50）。用户已明确：这批是通用库存乐，**不是他要的抖音短剧万金油配乐**，仅作备选。
- 万金油清单（留证 `D:\Code\downloads\短剧BGM\万金油\README_未下载清单_2026-12-13.md`，0 首合法免费下载）：高复用曲目为《囚笼》北昼（打脸/对峙）、《Morsmordre》Crazy Donkey（紧张）、《Paris》Else + 《Time Back》Bad Style 纯音乐版（悬疑/困境）、《Illusionary Daytime 幻昼》Shirfine（催泪，© 全保留）、《My Sunset》Feint（催泪），小曲五首另含《Amazon》KKK、《Fiction》、《Life Struggle 宿命》（后两首归属未核实、待确权）。剪映/抖音 APP 内搜原名试听对版使用（站内授权闭环）或走曲多多付费授权按 ID 购买（ID 清单见 README：战斗紧张高昂 1489378、Escape 1418822、暗流涌动 4778132、心跳 2651664、紧张3 2651597 等）。Fesliyan 2 首备选（Please Don't Cry/Lost Souls；历史目录已清理），捐赠取得商用许可前**禁止变现发布**。
- 待用户：在剪映里按曲名试听万金油首选（囚笼/Morsmordre）对不对味，选定后由用户自铺或交 AI 按台词窗 ducking 铺满（音量参考人声 20-30%）。版权底线：流媒体会员/购听文件 ≠ 商用同步权，发布变现前逐曲核对授权。
