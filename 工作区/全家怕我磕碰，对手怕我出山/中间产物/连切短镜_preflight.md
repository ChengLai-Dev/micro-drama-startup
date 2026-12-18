# 连切/短镜/闪切检查报告（工具_连切与短镜检查.py）

- 时间：2026-12-18 19:13:18
- EDL：`D:\Code\opencode-workspace\短剧创业\工作区\全家怕我磕碰，对手怕我出山\中间产物\EDL_决策.preflight.json`
- 镜头表：`D:\Code\opencode-workspace\短剧创业\工作区\全家怕我磕碰，对手怕我出山\索引\镜头表.json`
- 视频：`None`
- 阈值：min_frag=8, min_gap=12, min_run_warn=24, strict_warn=False, strict_n_single_shot=False

## 判定汇总

- **结论：PASS**（exit=0）
- 段数 73 / 成片镜头 run 数 102 / 总帧 4293（171.72s @25fps）
- FAIL 0 条；可放行白名单 0 条；WARN 32 条（短 run<24帧：20；N 跨镜复核：12）；<min_run_warn 镜头合计 20 条
- N 段跨源镜 12 段；EDL 结构错误 0 条

## FAIL 失败项与修正建议

（无）
## WARN/需理由项

- W01 [N_CROSS_SHOT_REVIEW] out 39–93（54 帧，1.56 s，段 N002，ep102 shotNone/None，None）：N 段跨 2 个源镜（N002）：[0, 1]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W02 [N_CROSS_SHOT_REVIEW] out 641–686（45 帧，25.64 s，段 N007，ep82 shotNone/None，None）：N 段跨 2 个源镜（N007）：[78, 79]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W03 [N_CROSS_SHOT_REVIEW] out 857–907（50 帧，34.28 s，段 N012，ep102 shotNone/None，None）：N 段跨 2 个源镜（N012）：[22, 23]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W04 [N_CROSS_SHOT_REVIEW] out 1017–1050（33 帧，40.68 s，段 N013，ep102 shotNone/None，None）：N 段跨 2 个源镜（N013）：[24, 25]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W05 [N_CROSS_SHOT_REVIEW] out 1842–1899（57 帧，73.68 s，段 N022，ep82 shotNone/None，None）：N 段跨 2 个源镜（N022）：[22, 23]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W06 [N_CROSS_SHOT_REVIEW] out 1955–1999（44 帧，78.2 s，段 N024，ep82 shotNone/None，None）：N 段跨 2 个源镜（N024）：[37, 38]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W07 [N_CROSS_SHOT_REVIEW] out 2292–2335（43 帧，91.68 s，段 N031，ep105 shotNone/None，None）：N 段跨 2 个源镜（N031）：[13, 14]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W08 [N_CROSS_SHOT_REVIEW] out 3176–3223（47 帧，127.04 s，段 N045，ep105 shotNone/None，None）：N 段跨 2 个源镜（N045）：[17, 18]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W09 [N_CROSS_SHOT_REVIEW] out 3271–3322（51 帧，130.84 s，段 N046，ep105 shotNone/None，None）：N 段跨 2 个源镜（N046）：[21, 22]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W10 [N_CROSS_SHOT_REVIEW] out 3570–3621（51 帧，142.8 s，段 N048，ep105 shotNone/None，None）：N 段跨 2 个源镜（N048）：[27, 28]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W11 [N_CROSS_SHOT_REVIEW] out 3747–3781（34 帧，149.88 s，段 N052，ep105 shotNone/None，None）：N 段跨 2 个源镜（N052）：[33, 34]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W12 [N_CROSS_SHOT_REVIEW] out 4117–4176（59 帧，164.68 s，段 N060，ep82 shotNone/None，None）：N 段跨 2 个源镜（N060）：[69, 70]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W13 [SHORT_RUN_WARN] out 77–93（16 帧，3.08 s，段 N002，ep102 shot1/44，head_fragment）：成片镜头 16 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot1 长 44，段 N002）
- W14 [SHORT_RUN_WARN] out 667–686（19 帧，26.68 s，段 N007，ep82 shot79/19，full）：成片镜头 19 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；源镜原生完整短镜，段 N007）
- W15 [SHORT_RUN_WARN] out 857–874（17 帧，34.28 s，段 N012，ep102 shot22/78，tail_fragment）：成片镜头 17 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；tail_fragment 源镜 shot22 长 78，段 N012）
- W16 [SHORT_RUN_WARN] out 1017–1034（17 帧，40.68 s，段 N013，ep102 shot24/17，full）：成片镜头 17 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；源镜原生完整短镜，段 N013）
- W17 [SHORT_RUN_WARN] out 1034–1050（16 帧，41.36 s，段 N013，ep102 shot25/26，head_fragment）：成片镜头 16 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot25 长 26，段 N013）
- W18 [SHORT_RUN_WARN] out 1399–1411（12 帧，55.96 s，段 O06，ep103 shot5/88，tail_fragment）：成片镜头 12 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；tail_fragment 源镜 shot5 长 88，段 O06）
- W19 [SHORT_RUN_WARN] out 1883–1899（16 帧，75.32 s，段 N022，ep82 shot23/38，head_fragment）：成片镜头 16 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot23 长 38，段 N022）
- W20 [SHORT_RUN_WARN] out 1980–1999（19 帧，79.2 s，段 N024，ep82 shot38/19，full）：成片镜头 19 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；源镜原生完整短镜，段 N024）
- W21 [SHORT_RUN_WARN] out 2320–2335（15 帧，92.8 s，段 N031，ep105 shot14/19，head_fragment）：成片镜头 15 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot14 长 19，段 N031）
- W22 [SHORT_RUN_WARN] out 2640–2652（12 帧，105.6 s，段 O07，ep103 shot19/34，head_fragment）：成片镜头 12 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot19 长 34，段 O07）
- W23 [SHORT_RUN_WARN] out 2828–2843（15 帧，113.12 s，段 O08，ep104 shot6/28，head_fragment）：成片镜头 15 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot6 长 28，段 O08）
- W24 [SHORT_RUN_WARN] out 3210–3223（13 帧，128.4 s，段 N045，ep105 shot18/27，head_fragment）：成片镜头 13 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot18 长 27，段 N045）
- W25 [SHORT_RUN_WARN] out 3256–3271（15 帧，130.24 s，段 O09，ep105 shot20/47，head_fragment）：成片镜头 15 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot20 长 47，段 O09）
- W26 [SHORT_RUN_WARN] out 3271–3291（20 帧，130.84 s，段 N046，ep105 shot21/37，tail_fragment）：成片镜头 20 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；tail_fragment 源镜 shot21 长 37，段 N046）
- W27 [SHORT_RUN_WARN] out 3549–3570（21 帧，141.96 s，段 N047，ep105 shot23/45，tail_fragment）：成片镜头 21 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；tail_fragment 源镜 shot23 长 45，段 N047）
- W28 [SHORT_RUN_WARN] out 3570–3588（18 帧，142.8 s，段 N048，ep105 shot27/42，tail_fragment）：成片镜头 18 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；tail_fragment 源镜 shot27 长 42，段 N048）
- W29 [SHORT_RUN_WARN] out 3769–3781（12 帧，150.76 s，段 N052，ep105 shot34/61，head_fragment）：成片镜头 12 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot34 长 61，段 N052）
- W30 [SHORT_RUN_WARN] out 4094–4117（23 帧，163.76 s，段 N059，ep105 shot37/32，head_fragment）：成片镜头 23 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot37 长 32，段 N059）
- W31 [SHORT_RUN_WARN] out 4236–4248（12 帧，169.44 s，段 O12，ep105 shot34/61，tail_fragment）：成片镜头 12 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；tail_fragment 源镜 shot34 长 61，段 O12）
- W32 [SHORT_RUN_WARN] out 4248–4269（21 帧，169.92 s，段 O12，ep105 shot35/21，full）：成片镜头 21 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；源镜原生完整短镜，段 O12）

## <min_run_warn 成片镜头清单（含 FAIL 与 WARN，便于核对）

| # | out 起-止 | 帧数 | 时间s | 段 | ep | shot/长 | 类型 | 状态 |
|---|---|---|---|---|---|---|---|---|
| 2 | 77–93 | 16 | 3.08 | N002 | ep102 | shot1/44 | head_fragment | WARN |
| 14 | 667–686 | 19 | 26.68 | N007 | ep82 | shot79/19 | full | WARN |
| 19 | 857–874 | 17 | 34.28 | N012 | ep102 | shot22/78 | tail_fragment | WARN |
| 23 | 1017–1034 | 17 | 40.68 | N013 | ep102 | shot24/17 | full | WARN |
| 24 | 1034–1050 | 16 | 41.36 | N013 | ep102 | shot25/26 | head_fragment | WARN |
| 31 | 1399–1411 | 12 | 55.96 | O06 | ep103 | shot5/88 | tail_fragment | WARN |
| 41 | 1883–1899 | 16 | 75.32 | N022 | ep82 | shot23/38 | head_fragment | WARN |
| 44 | 1980–1999 | 19 | 79.20 | N024 | ep82 | shot38/19 | full | WARN |
| 52 | 2320–2335 | 15 | 92.80 | N031 | ep105 | shot14/19 | head_fragment | WARN |
| 58 | 2640–2652 | 12 | 105.60 | O07 | ep103 | shot19/34 | head_fragment | WARN |
| 62 | 2828–2843 | 15 | 113.12 | O08 | ep104 | shot6/28 | head_fragment | WARN |
| 72 | 3210–3223 | 13 | 128.40 | N045 | ep105 | shot18/27 | head_fragment | WARN |
| 74 | 3256–3271 | 15 | 130.24 | O09 | ep105 | shot20/47 | head_fragment | WARN |
| 75 | 3271–3291 | 20 | 130.84 | N046 | ep105 | shot21/37 | tail_fragment | WARN |
| 82 | 3549–3570 | 21 | 141.96 | N047 | ep105 | shot23/45 | tail_fragment | WARN |
| 83 | 3570–3588 | 18 | 142.80 | N048 | ep105 | shot27/42 | tail_fragment | WARN |
| 88 | 3769–3781 | 12 | 150.76 | N052 | ep105 | shot34/61 | head_fragment | WARN |
| 95 | 4094–4117 | 23 | 163.76 | N059 | ep105 | shot37/32 | head_fragment | WARN |
| 99 | 4236–4248 | 12 | 169.44 | O12 | ep105 | shot34/61 | tail_fragment | WARN |
| 100 | 4248–4269 | 21 | 169.92 | O12 | ep105 | shot35/21 | full | WARN |

## N 段跨源镜清单（按实际帧号计算，不依赖 reason 文本）

- N002 out 39–93（54 帧）ep102 源 f0–54：跨 2 镜 [0, 1]；短残片 run：[]；单镜候选：ep102 shot6 [248,357) 长109帧 → 取 f275–328
- N007 out 641–686（45 帧）ep82 源 f3595–3640：跨 2 镜 [78, 79]；短残片 run：[]；单镜候选：ep82 shot76 [3498,3576) 长78帧 → 取 f3514–3558
- N012 out 857–907（50 帧）ep102 源 f1330–1380：跨 2 镜 [22, 23]；短残片 run：[]；单镜候选：ep102 shot22 [1269,1347) 长78帧 → 取 f1283–1332
- N013 out 1017–1050（33 帧）ep102 源 f1384–1417：跨 2 镜 [24, 25]；短残片 run：[]；单镜候选：ep102 shot23 [1347,1384) 长37帧 → 取 f1349–1381
- N022 out 1842–1899（57 帧）ep82 源 f935–992：跨 2 镜 [22, 23]；短残片 run：[]；单镜候选：ep82 shot21 [840,935) 长95帧 → 取 f859–915
- N024 out 1955–1999（44 帧）ep82 源 f1435–1479：跨 2 镜 [37, 38]；短残片 run：[]；单镜候选：ep82 shot40 [1499,1549) 长50帧 → 取 f1502–1545
- N031 out 2292–2335（43 帧）ep105 源 f629–672：跨 2 镜 [13, 14]；短残片 run：[]；单镜候选：ep105 shot12 [567,629) 长62帧 → 取 f576–618
- N045 out 3176–3223（47 帧）ep105 源 f759–806：跨 2 镜 [17, 18]；短残片 run：[]；单镜候选：ep105 shot16 [699,759) 长60帧 → 取 f705–751
- N046 out 3271–3322（51 帧）ep105 源 f941–992：跨 2 镜 [21, 22]；短残片 run：[]；单镜候选：ep105 shot22 [961,1073) 长112帧 → 取 f991–1041
- N048 out 3570–3621（51 帧）ep105 源 f1240–1291：跨 2 镜 [27, 28]；短残片 run：[]；单镜候选：ep105 shot31 [1373,1435) 长62帧 → 取 f1378–1428
- N052 out 3747–3781（34 帧）ep105 源 f1542–1576：跨 2 镜 [33, 34]；短残片 run：[]；单镜候选：ep105 shot34 [1564,1625) 长61帧 → 取 f1577–1610
- N060 out 4117–4176（59 帧）ep82 源 f3259–3318：跨 2 镜 [69, 70]；短残片 run：[]；单镜候选：ep82 shot65 [3081,3174) 长93帧 → 取 f3098–3156

## 视频独立复核（OpenCV 帧差）

（未执行视频复核：--no-video 或未提供视频）

## 全片成片镜头 run 表（102 条）

| # | out 起-止 | 帧数 | 时间s | 段 | ep | 源帧起-止 | 源镜/长 | fragment_type | 状态 |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0–39 | 39 | 0.0 | N001 | ep102 | f128–167 | shot3/45 | middle_fragment | OK |
| 1 | 39–77 | 38 | 1.56 | N002 | ep102 | f0–38 | shot0/38 | full | OK |
| 2 | 77–93 | 16 | 3.08 | N002 | ep102 | f38–54 | shot1/44 | head_fragment | WARN |
| 3 | 93–141 | 48 | 3.72 | O01 | ep102 | f278–326 | shot6/109 | middle_fragment | OK |
| 4 | 141–192 | 51 | 5.64 | N003 | ep102 | f406–457 | shot8/75 | head_fragment | OK |
| 5 | 192–240 | 48 | 7.68 | N004 | ep102 | f481–529 | shot9/50 | head_fragment | OK |
| 6 | 240–298 | 58 | 9.6 | O02 | ep102 | f615–673 | shot12/69 | tail_fragment | OK |
| 7 | 298–344 | 46 | 11.92 | O02 | ep102 | f673–719 | shot13/46 | full | OK |
| 8 | 344–418 | 74 | 13.76 | O02 | ep102 | f719–793 | shot14/74 | full | OK |
| 9 | 418–522 | 104 | 16.72 | O02 | ep102 | f793–897 | shot15/104 | full | OK |
| 10 | 522–546 | 24 | 20.88 | O02 | ep102 | f897–921 | shot16/56 | head_fragment | OK |
| 11 | 546–601 | 55 | 21.84 | N005 | ep82 | f436–491 | shot11/71 | head_fragment | OK |
| 12 | 601–641 | 40 | 24.04 | N006 | ep82 | f217–257 | shot6/80 | head_fragment | OK |
| 13 | 641–667 | 26 | 25.64 | N007 | ep82 | f3595–3621 | shot78/26 | full | OK |
| 14 | 667–686 | 19 | 26.68 | N007 | ep82 | f3621–3640 | shot79/19 | full | WARN |
| 15 | 686–733 | 47 | 27.44 | N008 | ep82 | f3848–3895 | shot86/73 | head_fragment | OK |
| 16 | 733–774 | 41 | 29.32 | N009 | ep82 | f4189–4230 | shot91/94 | head_fragment | OK |
| 17 | 774–833 | 59 | 30.96 | N010 | ep82 | f4497–4556 | shot96/74 | head_fragment | OK |
| 18 | 833–857 | 24 | 33.32 | N011 | ep102 | f531–555 | shot10/24 | full | OK |
| 19 | 857–874 | 17 | 34.28 | N012 | ep102 | f1330–1347 | shot22/78 | tail_fragment | WARN |
| 20 | 874–907 | 33 | 34.96 | N012 | ep102 | f1347–1380 | shot23/37 | head_fragment | OK |
| 21 | 907–956 | 49 | 36.28 | O03 | ep102 | f1220–1269 | shot21/52 | tail_fragment | OK |
| 22 | 956–1017 | 61 | 38.24 | O03 | ep102 | f1269–1330 | shot22/78 | head_fragment | OK |
| 23 | 1017–1034 | 17 | 40.68 | N013 | ep102 | f1384–1401 | shot24/17 | full | WARN |
| 24 | 1034–1050 | 16 | 41.36 | N013 | ep102 | f1401–1417 | shot25/26 | head_fragment | WARN |
| 25 | 1050–1086 | 36 | 42.0 | N014 | ep103 | f275–311 | shot4/108 | head_fragment | OK |
| 26 | 1086–1134 | 48 | 43.44 | O04 | ep102 | f1598–1646 | shot27/65 | tail_fragment | OK |
| 27 | 1134–1188 | 54 | 45.36 | O04 | ep102 | f1646–1700 | shot28/54 | full | OK |
| 28 | 1188–1233 | 45 | 47.52 | N015 | ep103 | f383–428 | shot5/88 | head_fragment | OK |
| 29 | 1233–1345 | 112 | 49.32 | O05 | ep103 | f64–176 | shot1/117 | middle_fragment | OK |
| 30 | 1345–1399 | 54 | 53.8 | N016 | ep103 | f679–733 | shot9/77 | head_fragment | OK |
| 31 | 1399–1411 | 12 | 55.96 | O06 | ep103 | f459–471 | shot5/88 | tail_fragment | WARN |
| 32 | 1411–1444 | 33 | 56.44 | O06 | ep103 | f471–504 | shot6/33 | full | OK |
| 33 | 1444–1546 | 102 | 57.76 | O06 | ep103 | f504–606 | shot7/102 | full | OK |
| 34 | 1546–1570 | 24 | 61.84 | O06 | ep103 | f606–630 | shot8/73 | head_fragment | OK |
| 35 | 1570–1628 | 58 | 62.8 | N017 | ep103 | f793–851 | shot11/119 | head_fragment | OK |
| 36 | 1628–1681 | 53 | 65.12 | N018 | ep82 | f31–84 | shot1/53 | full | OK |
| 37 | 1681–1733 | 52 | 67.24 | N019 | ep82 | f1180–1232 | shot31/52 | full | OK |
| 38 | 1733–1791 | 58 | 69.32 | N020 | ep82 | f840–898 | shot21/95 | head_fragment | OK |
| 39 | 1791–1842 | 51 | 71.64 | N021 | ep82 | f1298–1349 | shot34/61 | head_fragment | OK |
| 40 | 1842–1883 | 41 | 73.68 | N022 | ep82 | f935–976 | shot22/41 | full | OK |
| 41 | 1883–1899 | 16 | 75.32 | N022 | ep82 | f976–992 | shot23/38 | head_fragment | WARN |
| 42 | 1899–1955 | 56 | 75.96 | N023 | ep82 | f1738–1794 | shot43/59 | head_fragment | OK |
| 43 | 1955–1980 | 25 | 78.2 | N024 | ep82 | f1435–1460 | shot37/25 | full | OK |
| 44 | 1980–1999 | 19 | 79.2 | N024 | ep82 | f1460–1479 | shot38/19 | full | WARN |
| 45 | 1999–2053 | 54 | 79.96 | N025 | ep82 | f1602–1656 | shot42/136 | head_fragment | OK |
| 46 | 2053–2105 | 52 | 82.12 | N026 | ep82 | f4571–4623 | shot97/86 | head_fragment | OK |
| 47 | 2105–2143 | 38 | 84.2 | N027 | ep102 | f953–991 | shot17/40 | head_fragment | OK |
| 48 | 2143–2200 | 57 | 85.72 | N028 | ep102 | f1078–1135 | shot20/139 | head_fragment | OK |
| 49 | 2200–2247 | 47 | 88.0 | N029 | ep103 | f311–358 | shot4/108 | middle_fragment | OK |
| 50 | 2247–2292 | 45 | 89.88 | N030 | ep105 | f92–137 | shot2/74 | head_fragment | OK |
| 51 | 2292–2320 | 28 | 91.68 | N031 | ep105 | f629–657 | shot13/28 | full | OK |
| 52 | 2320–2335 | 15 | 92.8 | N031 | ep105 | f657–672 | shot14/19 | head_fragment | WARN |
| 53 | 2335–2374 | 39 | 93.4 | N032 | ep102 | f357–396 | shot7/49 | head_fragment | OK |
| 54 | 2374–2419 | 45 | 94.96 | N033 | ep105 | f308–353 | shot6/53 | head_fragment | OK |
| 55 | 2419–2465 | 46 | 96.76 | N034 | ep103 | f1075–1121 | shot15/65 | head_fragment | OK |
| 56 | 2465–2514 | 49 | 98.6 | N035 | ep104 | f534–583 | shot11/61 | head_fragment | OK |
| 57 | 2514–2640 | 126 | 100.56 | O07 | ep103 | f1207–1333 | shot18/126 | full | OK |
| 58 | 2640–2652 | 12 | 105.6 | O07 | ep103 | f1333–1345 | shot19/34 | head_fragment | WARN |
| 59 | 2652–2704 | 52 | 106.08 | N036 | ep103 | f1468–1520 | shot22/58 | head_fragment | OK |
| 60 | 2704–2797 | 93 | 108.16 | O08 | ep104 | f194–287 | shot4/93 | full | OK |
| 61 | 2797–2828 | 31 | 111.88 | O08 | ep104 | f287–318 | shot5/31 | full | OK |
| 62 | 2828–2843 | 15 | 113.12 | O08 | ep104 | f318–333 | shot6/28 | head_fragment | WARN |
| 63 | 2843–2895 | 52 | 113.72 | N037 | ep104 | f595–647 | shot12/57 | head_fragment | OK |
| 64 | 2895–2928 | 33 | 115.8 | N038 | ep104 | f346–379 | shot7/62 | head_fragment | OK |
| 65 | 2928–2964 | 36 | 117.12 | N039 | ep104 | f764–800 | shot15/41 | head_fragment | OK |
| 66 | 2964–3015 | 51 | 118.56 | N040 | ep104 | f696–747 | shot14/68 | head_fragment | OK |
| 67 | 3015–3054 | 39 | 120.6 | N041 | ep104 | f1178–1217 | shot24/57 | head_fragment | OK |
| 68 | 3054–3084 | 30 | 122.16 | N042 | ep105 | f0–30 | shot0/70 | head_fragment | OK |
| 69 | 3084–3116 | 32 | 123.36 | N043 | ep105 | f247–279 | shot5/61 | head_fragment | OK |
| 70 | 3116–3176 | 60 | 124.64 | N044 | ep105 | f699–759 | shot16/60 | full | OK |
| 71 | 3176–3210 | 34 | 127.04 | N045 | ep105 | f759–793 | shot17/34 | full | OK |
| 72 | 3210–3223 | 13 | 128.4 | N045 | ep105 | f793–806 | shot18/27 | head_fragment | WARN |
| 73 | 3223–3256 | 33 | 128.92 | O09 | ep105 | f844–877 | shot19/57 | tail_fragment | OK |
| 74 | 3256–3271 | 15 | 130.24 | O09 | ep105 | f877–892 | shot20/47 | head_fragment | WARN |
| 75 | 3271–3291 | 20 | 130.84 | N046 | ep105 | f941–961 | shot21/37 | tail_fragment | WARN |
| 76 | 3291–3403 | 112 | 131.64 | N046,O10 | ep105 | f961–1073 | shot22/112 | full | OK |
| 77 | 3403–3427 | 24 | 136.12 | O10 | ep105 | f1073–1097 | shot23/45 | head_fragment | OK |
| 78 | 3427–3455 | 28 | 137.08 | O11 | ep105 | f1118–1146 | shot24/28 | full | OK |
| 79 | 3455–3486 | 31 | 138.2 | O11 | ep105 | f1146–1177 | shot25/31 | full | OK |
| 80 | 3486–3525 | 39 | 139.44 | O11 | ep105 | f1177–1216 | shot26/39 | full | OK |
| 81 | 3525–3549 | 24 | 141.0 | O11 | ep105 | f1216–1240 | shot27/42 | head_fragment | OK |
| 82 | 3549–3570 | 21 | 141.96 | N047 | ep105 | f1097–1118 | shot23/45 | tail_fragment | WARN |
| 83 | 3570–3588 | 18 | 142.8 | N048 | ep105 | f1240–1258 | shot27/42 | tail_fragment | WARN |
| 84 | 3588–3621 | 33 | 143.52 | N048 | ep105 | f1258–1291 | shot28/35 | head_fragment | OK |
| 85 | 3621–3662 | 41 | 144.84 | N049 | ep105 | f1293–1334 | shot29/47 | head_fragment | OK |
| 86 | 3662–3703 | 41 | 146.48 | N050 | ep105 | f567–608 | shot12/62 | head_fragment | OK |
| 87 | 3703–3769 | 66 | 148.12 | N051,N052 | ep105 | f1498–1564 | shot33/66 | full | OK |
| 88 | 3769–3781 | 12 | 150.76 | N052 | ep105 | f1564–1576 | shot34/61 | head_fragment | WARN |
| 89 | 3781–3829 | 48 | 151.24 | N053 | ep105 | f361–409 | shot7/48 | full | OK |
| 90 | 3829–3890 | 61 | 153.16 | N054 | ep104 | f1117–1178 | shot23/61 | full | OK |
| 91 | 3890–3931 | 41 | 155.6 | N055 | ep104 | f652–693 | shot13/44 | head_fragment | OK |
| 92 | 3931–3985 | 54 | 157.24 | N056 | ep105 | f1373–1427 | shot31/62 | head_fragment | OK |
| 93 | 3985–4041 | 56 | 159.4 | N057 | ep105 | f1435–1491 | shot32/63 | head_fragment | OK |
| 94 | 4041–4094 | 53 | 161.64 | N058 | ep105 | f501–554 | shot11/66 | head_fragment | OK |
| 95 | 4094–4117 | 23 | 163.76 | N059 | ep105 | f1679–1702 | shot37/32 | head_fragment | WARN |
| 96 | 4117–4146 | 29 | 164.68 | N060 | ep82 | f3259–3288 | shot69/29 | full | OK |
| 97 | 4146–4176 | 30 | 165.84 | N060 | ep82 | f3288–3318 | shot70/35 | head_fragment | OK |
| 98 | 4176–4236 | 60 | 167.04 | N061 | ep82 | f2844–2904 | shot63/134 | head_fragment | OK |
| 99 | 4236–4248 | 12 | 169.44 | O12 | ep105 | f1613–1625 | shot34/61 | tail_fragment | WARN |
| 100 | 4248–4269 | 21 | 169.92 | O12 | ep105 | f1625–1646 | shot35/21 | full | WARN |
| 101 | 4269–4293 | 24 | 170.76 | O12 | ep105 | f1646–1670 | shot36/33 | head_fragment | OK |

