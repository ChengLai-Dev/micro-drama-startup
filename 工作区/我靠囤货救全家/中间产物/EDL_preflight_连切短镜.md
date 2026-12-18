# 连切/短镜/闪切检查报告（阶段4_生成EDL preflight → 工具_连切与短镜检查）

- 时间：2026-12-18 18:48:34
- EDL：`None`
- 镜头表：`D:\Code\opencode-workspace\短剧创业\工作区\我靠囤货救全家\索引\镜头表.json`
- 视频：`None`
- 阈值：min_frag=8, min_gap=12, min_run_warn=24, strict_warn=False, strict_n_single_shot=False

## 判定汇总

- **结论：PASS**（exit=0）
- 段数 55 / 成片镜头 run 数 92 / 总帧 3813（158.88s @24fps）
- FAIL 0 条；可放行白名单 0 条；WARN 29 条（短 run<24帧：19；N 跨镜复核：10）；<min_run_warn 镜头合计 19 条
- N 段跨源镜 10 段；EDL 结构错误 0 条

## FAIL 失败项与修正建议

（无）
## WARN/需理由项

- W01 [N_CROSS_SHOT_REVIEW] out 66–122（56 帧，2.75 s，段 N003，ep1 shotNone/None，None）：N 段跨 2 个源镜（N003）：[18, 19]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W02 [N_CROSS_SHOT_REVIEW] out 122–178（56 帧，5.08 s，段 N004，ep1 shotNone/None，None）：N 段跨 2 个源镜（N004）：[20, 21]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W03 [N_CROSS_SHOT_REVIEW] out 178–236（58 帧，7.42 s，段 N005，ep1 shotNone/None，None）：N 段跨 2 个源镜（N005）：[22, 23]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W04 [N_CROSS_SHOT_REVIEW] out 290–347（57 帧，12.08 s，段 N007，ep1 shotNone/None，None）：N 段跨 2 个源镜（N007）：[29, 30]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W05 [N_CROSS_SHOT_REVIEW] out 454–499（45 帧，18.92 s，段 N010，ep2 shotNone/None，None）：N 段跨 2 个源镜（N010）：[39, 40]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W06 [N_CROSS_SHOT_REVIEW] out 1156–1217（61 帧，48.17 s，段 N018，ep9 shotNone/None，None）：N 段跨 2 个源镜（N018）：[0, 1]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W07 [N_CROSS_SHOT_REVIEW] out 1217–1261（44 帧，50.71 s，段 N019，ep9 shotNone/None，None）：N 段跨 2 个源镜（N019）：[1, 2]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W08 [N_CROSS_SHOT_REVIEW] out 1454–1495（41 帧，60.58 s，段 N024，ep10 shotNone/None，None）：N 段跨 2 个源镜（N024）：[7, 8]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W09 [N_CROSS_SHOT_REVIEW] out 2441–2486（45 帧，101.71 s，段 N033，ep13 shotNone/None，None）：N 段跨 2 个源镜（N033）：[24, 25]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W10 [N_CROSS_SHOT_REVIEW] out 3643–3681（38 帧，151.79 s，段 N044，ep1 shotNone/None，None）：N 段跨 2 个源镜（N044）：[10, 11]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W11 [SHORT_RUN_WARN] out 48–66（18 帧，2.0 s，段 N002，ep1 shot6/28，middle_fragment）：成片镜头 18 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；middle_fragment 源镜 shot6 长 28，段 N002）
- W12 [SHORT_RUN_WARN] out 163–178（15 帧，6.79 s，段 N004，ep1 shot21/28，head_fragment）：成片镜头 15 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot21 长 28，段 N004）
- W13 [SHORT_RUN_WARN] out 332–347（15 帧，13.83 s，段 N007，ep1 shot30/55，head_fragment）：成片镜头 15 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot30 长 55，段 N007）
- W14 [SHORT_RUN_WARN] out 454–477（23 帧，18.92 s，段 N010，ep2 shot39/23，full）：成片镜头 23 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；源镜原生完整短镜，段 N010）
- W15 [SHORT_RUN_WARN] out 477–499（22 帧，19.88 s，段 N010，ep2 shot40/26，head_fragment）：成片镜头 22 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot40 长 26，段 N010）
- W16 [SHORT_RUN_WARN] out 1008–1031（23 帧，42.0 s，段 O001，ep5 shot10/23，full）：成片镜头 23 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；源镜原生完整短镜，段 O001）
- W17 [SHORT_RUN_WARN] out 1061–1078（17 帧，44.21 s，段 O001，ep5 shot12/41，head_fragment）：成片镜头 17 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot12 长 41，段 O001）
- W18 [SHORT_RUN_WARN] out 1454–1467（13 帧，60.58 s，段 N024，ep10 shot7/19，tail_fragment）：成片镜头 13 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；tail_fragment 源镜 shot7 长 19，段 N024）
- W19 [SHORT_RUN_WARN] out 1536–1556（20 帧，64.0 s，段 O002，ep10 shot13/33，tail_fragment）：成片镜头 20 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；tail_fragment 源镜 shot13 长 33，段 O002）
- W20 [SHORT_RUN_WARN] out 2158–2173（15 帧，89.92 s，段 O003，ep12 shot12/15，full）：成片镜头 15 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；源镜原生完整短镜，段 O003）
- W21 [SHORT_RUN_WARN] out 2330–2353（23 帧，97.08 s，段 O004，ep12 shot15/23，full）：成片镜头 23 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；源镜原生完整短镜，段 O004）
- W22 [SHORT_RUN_WARN] out 2474–2486（12 帧，103.08 s，段 N033，ep13 shot25/34，head_fragment）：成片镜头 12 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot25 长 34，段 N033）
- W23 [SHORT_RUN_WARN] out 2486–2508（22 帧，103.58 s，段 O005，ep13 shot29/22，full）：成片镜头 22 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；源镜原生完整短镜，段 O005）
- W24 [SHORT_RUN_WARN] out 2742–2764（22 帧，114.25 s，段 O006，ep14 shot20/69，tail_fragment）：成片镜头 22 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；tail_fragment 源镜 shot20 长 69，段 O006）
- W25 [SHORT_RUN_WARN] out 2832–2849（17 帧，118.0 s，段 O006，ep14 shot22/17，full）：成片镜头 17 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；源镜原生完整短镜，段 O006）
- W26 [SHORT_RUN_WARN] out 3217–3233（16 帧，134.04 s，段 O007，ep15 shot7/73，head_fragment）：成片镜头 16 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot7 长 73，段 O007）
- W27 [SHORT_RUN_WARN] out 3321–3343（22 帧，138.38 s，段 O008，ep15 shot11/22，full）：成片镜头 22 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；源镜原生完整短镜，段 O008）
- W28 [SHORT_RUN_WARN] out 3643–3658（15 帧，151.79 s，段 N044，ep1 shot10/15，full）：成片镜头 15 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；源镜原生完整短镜，段 N044）
- W29 [SHORT_RUN_WARN] out 3658–3681（23 帧，152.42 s，段 N044，ep1 shot11/55，head_fragment）：成片镜头 23 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot11 长 55，段 N044）

## <min_run_warn 成片镜头清单（含 FAIL 与 WARN，便于核对）

| # | out 起-止 | 帧数 | 时间s | 段 | ep | shot/长 | 类型 | 状态 |
|---|---|---|---|---|---|---|---|---|
| 1 | 48–66 | 18 | 2.00 | N002 | ep01 | shot6/28 | middle_fragment | WARN |
| 5 | 163–178 | 15 | 6.79 | N004 | ep01 | shot21/28 | head_fragment | WARN |
| 10 | 332–347 | 15 | 13.83 | N007 | ep01 | shot30/55 | head_fragment | WARN |
| 13 | 454–477 | 23 | 18.92 | N010 | ep02 | shot39/23 | full | WARN |
| 14 | 477–499 | 22 | 19.88 | N010 | ep02 | shot40/26 | head_fragment | WARN |
| 25 | 1008–1031 | 23 | 42.00 | O001 | ep05 | shot10/23 | full | WARN |
| 27 | 1061–1078 | 17 | 44.21 | O001 | ep05 | shot12/41 | head_fragment | WARN |
| 36 | 1454–1467 | 13 | 60.58 | N024 | ep10 | shot7/19 | tail_fragment | WARN |
| 39 | 1536–1556 | 20 | 64.00 | O002 | ep10 | shot13/33 | tail_fragment | WARN |
| 49 | 2158–2173 | 15 | 89.92 | O003 | ep12 | shot12/15 | full | WARN |
| 53 | 2330–2353 | 23 | 97.08 | O004 | ep12 | shot15/23 | full | WARN |
| 57 | 2474–2486 | 12 | 103.08 | N033 | ep13 | shot25/34 | head_fragment | WARN |
| 58 | 2486–2508 | 22 | 103.58 | O005 | ep13 | shot29/22 | full | WARN |
| 65 | 2742–2764 | 22 | 114.25 | O006 | ep14 | shot20/69 | tail_fragment | WARN |
| 67 | 2832–2849 | 17 | 118.00 | O006 | ep14 | shot22/17 | full | WARN |
| 77 | 3217–3233 | 16 | 134.04 | O007 | ep15 | shot7/73 | head_fragment | WARN |
| 80 | 3321–3343 | 22 | 138.38 | O008 | ep15 | shot11/22 | full | WARN |
| 87 | 3643–3658 | 15 | 151.79 | N044 | ep01 | shot10/15 | full | WARN |
| 88 | 3658–3681 | 23 | 152.42 | N044 | ep01 | shot11/55 | head_fragment | WARN |

## N 段跨源镜清单（按实际帧号计算，不依赖 reason 文本）

- N003 out 66–122（56 帧）ep01 源 f707–763：跨 2 镜 [18, 19]；短残片 run：[]；单镜候选：ep01 shot14 [543,599) 长56帧 → 取 f543–598
- N004 out 122–178（56 帧）ep01 源 f766–822：跨 2 镜 [20, 21]；短残片 run：[]；单镜候选：ep01 shot26 [985,1050) 长65帧 → 取 f989–1044
- N005 out 178–236（58 帧）ep01 源 f835–893：跨 2 镜 [22, 23]；短残片 run：[]；单镜候选：ep01 shot26 [985,1050) 长65帧 → 取 f988–1045
- N007 out 290–347（57 帧）ep01 源 f1150–1207：跨 2 镜 [29, 30]；短残片 run：[]；单镜候选：ep01 shot27 [1050,1124) 长74帧 → 取 f1058–1114
- N010 out 454–499（45 帧）ep02 源 f1405–1450：跨 2 镜 [39, 40]；短残片 run：[]；单镜候选：ep02 shot42 [1478,1538) 长60帧 → 取 f1485–1529
- N018 out 1156–1217（61 帧）ep09 源 f0–61：跨 2 镜 [0, 1]；短残片 run：[]；单镜候选：ep09 shot12 [543,610) 长67帧 → 取 f546–606
- N019 out 1217–1261（44 帧）ep09 源 f61–105：跨 2 镜 [1, 2]；短残片 run：[]；单镜候选：ep09 shot1 [53,102) 长49帧 → 取 f55–98
- N024 out 1454–1495（41 帧）ep10 源 f345–386：跨 2 镜 [7, 8]；短残片 run：[]；单镜候选：ep10 shot6 [287,339) 长52帧 → 取 f292–332
- N033 out 2441–2486（45 帧）ep13 源 f1070–1115：跨 2 镜 [24, 25]；短残片 run：[]；单镜候选：ep13 shot26 [1137,1188) 长51帧 → 取 f1140–1184
- N044 out 3643–3681（38 帧）ep01 源 f417–455：跨 2 镜 [10, 11]；短残片 run：[]；单镜候选：ep01 shot11 [432,487) 长55帧 → 取 f440–477

## 视频独立复核（OpenCV 帧差）

（未执行视频复核：--no-video 或未提供视频）

## 全片成片镜头 run 表（92 条）

| # | out 起-止 | 帧数 | 时间s | 段 | ep | 源帧起-止 | 源镜/长 | fragment_type | 状态 |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0–48 | 48 | 0.0 | N001 | ep13 | f930–978 | shot20/73 | tail_fragment | OK |
| 1 | 48–66 | 18 | 2.0 | N002 | ep01 | f281–299 | shot6/28 | middle_fragment | WARN |
| 2 | 66–95 | 29 | 2.75 | N003 | ep01 | f707–736 | shot18/29 | full | OK |
| 3 | 95–122 | 27 | 3.96 | N003 | ep01 | f736–763 | shot19/30 | head_fragment | OK |
| 4 | 122–163 | 41 | 5.08 | N004 | ep01 | f766–807 | shot20/41 | full | OK |
| 5 | 163–178 | 15 | 6.79 | N004 | ep01 | f807–822 | shot21/28 | head_fragment | WARN |
| 6 | 178–209 | 31 | 7.42 | N005 | ep01 | f835–866 | shot22/31 | full | OK |
| 7 | 209–236 | 27 | 8.71 | N005 | ep01 | f866–893 | shot23/42 | head_fragment | OK |
| 8 | 236–290 | 54 | 9.83 | N006 | ep01 | f1050–1104 | shot27/74 | head_fragment | OK |
| 9 | 290–332 | 42 | 12.08 | N007 | ep01 | f1150–1192 | shot29/42 | full | OK |
| 10 | 332–347 | 15 | 13.83 | N007 | ep01 | f1192–1207 | shot30/55 | head_fragment | WARN |
| 11 | 347–402 | 55 | 14.46 | N008 | ep14 | f589–644 | shot13/66 | head_fragment | OK |
| 12 | 402–454 | 52 | 16.75 | N009 | ep04 | f396–448 | shot12/66 | head_fragment | OK |
| 13 | 454–477 | 23 | 18.92 | N010 | ep02 | f1405–1428 | shot39/23 | full | WARN |
| 14 | 477–499 | 22 | 19.88 | N010 | ep02 | f1428–1450 | shot40/26 | head_fragment | WARN |
| 15 | 499–547 | 48 | 20.79 | N011 | ep05 | f0–48 | shot0/56 | head_fragment | OK |
| 16 | 547–597 | 50 | 22.79 | N012 | ep06 | f533–583 | shot12/51 | head_fragment | OK |
| 17 | 597–645 | 48 | 24.88 | N013 | ep04 | f1183–1231 | shot31/57 | head_fragment | OK |
| 18 | 645–698 | 53 | 26.88 | N014 | ep05 | f97–150 | shot2/56 | tail_fragment | OK |
| 19 | 698–757 | 59 | 29.08 | N015 | ep05 | f572–631 | shot13/82 | head_fragment | OK |
| 20 | 757–786 | 29 | 31.54 | O001 | ep05 | f227–256 | shot5/29 | full | OK |
| 21 | 786–852 | 66 | 32.75 | O001 | ep05 | f256–322 | shot6/66 | full | OK |
| 22 | 852–926 | 74 | 35.5 | O001 | ep05 | f322–396 | shot7/74 | full | OK |
| 23 | 926–952 | 26 | 38.58 | O001 | ep05 | f396–422 | shot8/26 | full | OK |
| 24 | 952–1008 | 56 | 39.67 | O001 | ep05 | f422–478 | shot9/56 | full | OK |
| 25 | 1008–1031 | 23 | 42.0 | O001 | ep05 | f478–501 | shot10/23 | full | WARN |
| 26 | 1031–1061 | 30 | 42.96 | O001 | ep05 | f501–531 | shot11/30 | full | OK |
| 27 | 1061–1078 | 17 | 44.21 | O001 | ep05 | f531–548 | shot12/41 | head_fragment | WARN |
| 28 | 1078–1103 | 25 | 44.92 | N016 | ep05 | f844–869 | shot18/26 | head_fragment | OK |
| 29 | 1103–1156 | 53 | 45.96 | N017 | ep16 | f0–53 | shot0/65 | head_fragment | OK |
| 30 | 1156–1209 | 53 | 48.17 | N018 | ep09 | f0–53 | shot0/53 | full | OK |
| 31 | 1209–1258 | 49 | 50.38 | N018,N019 | ep09 | f53–102 | shot1/49 | full | OK |
| 32 | 1258–1311 | 53 | 52.42 | N019,N020 | ep09 | f102–155 | shot2/53 | full | OK |
| 33 | 1311–1350 | 39 | 54.62 | N021 | ep09 | f193–232 | shot4/51 | head_fragment | OK |
| 34 | 1350–1401 | 51 | 56.25 | N022 | ep09 | f552–603 | shot12/67 | middle_fragment | OK |
| 35 | 1401–1454 | 53 | 58.38 | N023 | ep09 | f330–383 | shot7/57 | middle_fragment | OK |
| 36 | 1454–1467 | 13 | 60.58 | N024 | ep10 | f345–358 | shot7/19 | tail_fragment | WARN |
| 37 | 1467–1495 | 28 | 61.12 | N024 | ep10 | f358–386 | shot8/29 | head_fragment | OK |
| 38 | 1495–1536 | 41 | 62.29 | N025 | ep11 | f1226–1267 | shot25/49 | head_fragment | OK |
| 39 | 1536–1556 | 20 | 64.0 | O002 | ep10 | f527–547 | shot13/33 | tail_fragment | WARN |
| 40 | 1556–1595 | 39 | 64.83 | O002 | ep10 | f547–586 | shot14/39 | full | OK |
| 41 | 1595–1667 | 72 | 66.46 | O002 | ep10 | f586–658 | shot15/72 | full | OK |
| 42 | 1667–1707 | 40 | 69.46 | O002 | ep10 | f658–698 | shot16/40 | full | OK |
| 43 | 1707–1783 | 76 | 71.12 | N026,N027 | ep11 | f838–914 | shot18/77 | head_fragment | OK |
| 44 | 1783–1837 | 54 | 74.29 | N028 | ep10 | f1238–1292 | shot27/62 | tail_fragment | OK |
| 45 | 1837–1893 | 56 | 76.54 | N029 | ep12 | f278–334 | shot6/65 | middle_fragment | OK |
| 46 | 1893–1953 | 60 | 78.88 | N030 | ep12 | f419–479 | shot8/120 | tail_fragment | OK |
| 47 | 1953–2062 | 109 | 81.38 | O003 | ep12 | f593–702 | shot10/109 | full | OK |
| 48 | 2062–2158 | 96 | 85.92 | O003 | ep12 | f702–798 | shot11/96 | full | OK |
| 49 | 2158–2173 | 15 | 89.92 | O003 | ep12 | f798–813 | shot12/15 | full | WARN |
| 50 | 2173–2209 | 36 | 90.54 | O003 | ep12 | f813–849 | shot13/36 | full | OK |
| 51 | 2209–2268 | 59 | 92.04 | N031 | ep13 | f45–104 | shot2/72 | head_fragment | OK |
| 52 | 2268–2330 | 62 | 94.5 | O004 | ep12 | f849–911 | shot14/62 | full | OK |
| 53 | 2330–2353 | 23 | 97.08 | O004 | ep12 | f911–934 | shot15/23 | full | WARN |
| 54 | 2353–2384 | 31 | 98.04 | O004 | ep12 | f934–965 | shot16/31 | full | OK |
| 55 | 2384–2441 | 57 | 99.33 | N032 | ep13 | f829–886 | shot19/76 | head_fragment | OK |
| 56 | 2441–2474 | 33 | 101.71 | N033 | ep13 | f1070–1103 | shot24/33 | full | OK |
| 57 | 2474–2486 | 12 | 103.08 | N033 | ep13 | f1103–1115 | shot25/34 | head_fragment | WARN |
| 58 | 2486–2508 | 22 | 103.58 | O005 | ep13 | f1276–1298 | shot29/22 | full | WARN |
| 59 | 2508–2545 | 37 | 104.5 | O005 | ep13 | f1298–1335 | shot30/37 | full | OK |
| 60 | 2545–2581 | 36 | 106.04 | O005 | ep13 | f1335–1371 | shot31/48 | head_fragment | OK |
| 61 | 2581–2615 | 34 | 107.54 | N034 | ep14 | f186–220 | shot5/40 | head_fragment | OK |
| 62 | 2615–2652 | 37 | 108.96 | N035 | ep14 | f282–319 | shot7/54 | middle_fragment | OK |
| 63 | 2652–2706 | 54 | 110.5 | N036 | ep14 | f426–480 | shot11/89 | head_fragment | OK |
| 64 | 2706–2742 | 36 | 112.75 | N037 | ep14 | f515–551 | shot12/74 | head_fragment | OK |
| 65 | 2742–2764 | 22 | 114.25 | O006 | ep14 | f903–925 | shot20/69 | tail_fragment | WARN |
| 66 | 2764–2832 | 68 | 115.17 | O006 | ep14 | f925–993 | shot21/68 | full | OK |
| 67 | 2832–2849 | 17 | 118.0 | O006 | ep14 | f993–1010 | shot22/17 | full | WARN |
| 68 | 2849–2887 | 38 | 118.71 | O006 | ep14 | f1010–1048 | shot23/38 | full | OK |
| 69 | 2887–2950 | 63 | 120.29 | O006 | ep14 | f1048–1111 | shot24/63 | full | OK |
| 70 | 2950–2996 | 46 | 122.92 | O006 | ep14 | f1111–1157 | shot25/46 | full | OK |
| 71 | 2996–3035 | 39 | 124.83 | O006 | ep14 | f1157–1196 | shot26/39 | full | OK |
| 72 | 3035–3064 | 29 | 126.46 | O006 | ep14 | f1196–1225 | shot27/42 | head_fragment | OK |
| 73 | 3064–3099 | 35 | 127.67 | N038 | ep15 | f44–79 | shot1/38 | head_fragment | OK |
| 74 | 3099–3144 | 45 | 129.12 | N039 | ep15 | f116–161 | shot3/50 | head_fragment | OK |
| 75 | 3144–3173 | 29 | 131.0 | N040 | ep15 | f166–195 | shot4/56 | head_fragment | OK |
| 76 | 3173–3217 | 44 | 132.21 | O007 | ep15 | f240–284 | shot6/44 | full | OK |
| 77 | 3217–3233 | 16 | 134.04 | O007 | ep15 | f284–300 | shot7/73 | head_fragment | WARN |
| 78 | 3233–3286 | 53 | 134.71 | N041 | ep15 | f357–410 | shot8/60 | head_fragment | OK |
| 79 | 3286–3321 | 35 | 136.92 | O008 | ep15 | f462–497 | shot10/47 | tail_fragment | OK |
| 80 | 3321–3343 | 22 | 138.38 | O008 | ep15 | f497–519 | shot11/22 | full | WARN |
| 81 | 3343–3397 | 54 | 139.29 | O008 | ep15 | f519–573 | shot12/54 | full | OK |
| 82 | 3397–3442 | 45 | 141.54 | O008 | ep15 | f573–618 | shot13/45 | full | OK |
| 83 | 3442–3521 | 79 | 143.42 | O008 | ep15 | f618–697 | shot14/79 | full | OK |
| 84 | 3521–3573 | 52 | 146.71 | O008 | ep15 | f697–749 | shot15/52 | full | OK |
| 85 | 3573–3605 | 32 | 148.88 | N042 | ep16 | f65–97 | shot1/70 | head_fragment | OK |
| 86 | 3605–3643 | 38 | 150.21 | N043 | ep01 | f0–38 | shot0/44 | head_fragment | OK |
| 87 | 3643–3658 | 15 | 151.79 | N044 | ep01 | f417–432 | shot10/15 | full | WARN |
| 88 | 3658–3681 | 23 | 152.42 | N044 | ep01 | f432–455 | shot11/55 | head_fragment | WARN |
| 89 | 3681–3720 | 39 | 153.38 | N045 | ep01 | f374–413 | shot9/43 | head_fragment | OK |
| 90 | 3720–3771 | 51 | 155.0 | N046 | ep15 | f755–806 | shot16/59 | middle_fragment | OK |
| 91 | 3771–3813 | 42 | 157.12 | O009 | ep15 | f1002–1044 | shot21/56 | head_fragment | OK |

