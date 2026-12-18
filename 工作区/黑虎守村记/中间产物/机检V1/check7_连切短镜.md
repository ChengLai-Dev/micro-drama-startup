# 连切/短镜/闪切检查报告（工具_连切与短镜检查.py）

- 时间：2026-12-18 20:37:05
- EDL：`D:\Code\opencode-workspace\短剧创业\工作区\黑虎守村记\中间产物\EDL_决策.json`
- 镜头表：`D:\Code\opencode-workspace\短剧创业\工作区\黑虎守村记\索引\镜头表.json`
- 视频：`D:\Code\opencode-workspace\短剧创业\工作区\黑虎守村记\成片\审核片_V1.mp4`
- 阈值：min_frag=8, min_gap=12, min_run_warn=24, strict_warn=False, strict_n_single_shot=False

## 判定汇总

- **结论：PASS**（exit=0）
- 段数 61 / 成片镜头 run 数 96 / 总帧 5018（167.27s @30fps）
- FAIL 0 条；可放行白名单 0 条；WARN 35 条（短 run<24帧：21；N 跨镜复核：14）；<min_run_warn 镜头合计 21 条
- N 段跨源镜 14 段；EDL 结构错误 0 条

## FAIL 失败项与修正建议

（无）
## WARN/需理由项

- W01 [N_CROSS_SHOT_REVIEW] out 429–487（58 帧，14.3 s，段 N006，ep2 shotNone/None，None）：N 段跨 2 个源镜（N006）：[0, 1]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W02 [N_CROSS_SHOT_REVIEW] out 1978–2056（78 帧，65.93 s，段 N022，ep4 shotNone/None，None）：N 段跨 2 个源镜（N022）：[12, 13]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W03 [N_CROSS_SHOT_REVIEW] out 2639–2699（60 帧，87.97 s，段 N026，ep5 shotNone/None，None）：N 段跨 2 个源镜（N026）：[8, 9]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W04 [N_CROSS_SHOT_REVIEW] out 2773–2858（85 帧，92.43 s，段 N028，ep5 shotNone/None，None）：N 段跨 2 个源镜（N028）：[13, 14]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W05 [N_CROSS_SHOT_REVIEW] out 2858–2942（84 帧，95.27 s，段 N029，ep5 shotNone/None，None）：N 段跨 2 个源镜（N029）：[23, 24]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W06 [N_CROSS_SHOT_REVIEW] out 2942–3003（61 帧，98.07 s，段 N030，ep5 shotNone/None，None）：N 段跨 2 个源镜（N030）：[20, 21]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W07 [N_CROSS_SHOT_REVIEW] out 3039–3084（45 帧，101.3 s，段 N032，ep7 shotNone/None，None）：N 段跨 2 个源镜（N032）：[17, 18]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W08 [N_CROSS_SHOT_REVIEW] out 3084–3162（78 帧，102.8 s，段 N033，ep6 shotNone/None，None）：N 段跨 2 个源镜（N033）：[20, 21]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W09 [N_CROSS_SHOT_REVIEW] out 3236–3300（64 帧，107.87 s，段 N035，ep6 shotNone/None，None）：N 段跨 2 个源镜（N035）：[26, 27]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W10 [N_CROSS_SHOT_REVIEW] out 3720–3777（57 帧，124.0 s，段 N039，ep7 shotNone/None，None）：N 段跨 2 个源镜（N039）：[13, 14]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W11 [N_CROSS_SHOT_REVIEW] out 3777–3834（57 帧，125.9 s，段 N040，ep7 shotNone/None，None）：N 段跨 2 个源镜（N040）：[15, 16]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W12 [N_CROSS_SHOT_REVIEW] out 3834–3896（62 帧，127.8 s，段 N041，ep7 shotNone/None，None）：N 段跨 2 个源镜（N041）：[19, 20]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W13 [N_CROSS_SHOT_REVIEW] out 4293–4357（64 帧，143.1 s，段 N044，ep8 shotNone/None，None）：N 段跨 2 个源镜（N044）：[2, 3]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W14 [N_CROSS_SHOT_REVIEW] out 4669–4723（54 帧，155.63 s，段 N047，ep8 shotNone/None，None）：N 段跨 2 个源镜（N047）：[23, 24]；跨镜清单按实际帧号生成（不依赖 reason 文本），各片段均 ≥min_gap 时列 WARN/需理由（优先单镜）
- W15 [SHORT_RUN_WARN] out 429–452（23 帧，14.3 s，段 N006，ep2 shot0/24，tail_fragment）：成片镜头 23 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；tail_fragment 源镜 shot0 长 24，段 N006）
- W16 [SHORT_RUN_WARN] out 1157–1170（13 帧，38.57 s，段 O003，ep3 shot24/48，tail_fragment）：成片镜头 13 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；tail_fragment 源镜 shot24 长 48，段 O003）
- W17 [SHORT_RUN_WARN] out 1256–1271（15 帧，41.87 s，段 O003，ep3 shot26/15，full）：成片镜头 15 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；源镜原生完整短镜，段 O003）
- W18 [SHORT_RUN_WARN] out 1330–1342（12 帧，44.33 s，段 O004，ep3 shot31/34，tail_fragment）：成片镜头 12 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；tail_fragment 源镜 shot31 长 34，段 O004）
- W19 [SHORT_RUN_WARN] out 1549–1567（18 帧，51.63 s，段 O004，ep3 shot33/55，head_fragment）：成片镜头 18 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot33 长 55，段 O004）
- W20 [SHORT_RUN_WARN] out 2034–2056（22 帧，67.8 s，段 N022，ep4 shot13/45，head_fragment）：成片镜头 22 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot13 长 45，段 N022）
- W21 [SHORT_RUN_WARN] out 2111–2123（12 帧，70.37 s，段 O006，ep4 shot20/129，tail_fragment）：成片镜头 12 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；tail_fragment 源镜 shot20 长 129，段 O006）
- W22 [SHORT_RUN_WARN] out 2297–2316（19 帧，76.57 s，段 O006，ep4 shot22/48，head_fragment）：成片镜头 19 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot22 长 48，段 O006）
- W23 [SHORT_RUN_WARN] out 2447–2459（12 帧，81.57 s，段 O007，ep5 shot9/52，tail_fragment）：成片镜头 12 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；tail_fragment 源镜 shot9 长 52，段 O007）
- W24 [SHORT_RUN_WARN] out 2639–2654（15 帧，87.97 s，段 N026，ep5 shot8/88，tail_fragment）：成片镜头 15 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；tail_fragment 源镜 shot8 长 88，段 N026）
- W25 [SHORT_RUN_WARN] out 2989–3003（14 帧，99.63 s，段 N030，ep5 shot21/50，head_fragment）：成片镜头 14 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot21 长 50，段 N030）
- W26 [SHORT_RUN_WARN] out 3066–3084（18 帧，102.2 s，段 N032，ep7 shot18/34，head_fragment）：成片镜头 18 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot18 长 34，段 N032）
- W27 [SHORT_RUN_WARN] out 3278–3300（22 帧，109.27 s，段 N035，ep6 shot27/45，head_fragment）：成片镜头 22 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot27 长 45，段 N035）
- W28 [SHORT_RUN_WARN] out 3300–3312（12 帧，110.0 s，段 O008，ep6 shot27/45，tail_fragment）：成片镜头 12 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；tail_fragment 源镜 shot27 长 45，段 O008）
- W29 [SHORT_RUN_WARN] out 3479–3502（23 帧，115.97 s，段 O008，ep6 shot32/23，full）：成片镜头 23 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；源镜原生完整短镜，段 O008）
- W30 [SHORT_RUN_WARN] out 3758–3777（19 帧，125.27 s，段 N039，ep7 shot14/49，head_fragment）：成片镜头 19 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot14 长 49，段 N039）
- W31 [SHORT_RUN_WARN] out 3820–3834（14 帧，127.33 s，段 N040，ep7 shot16/57，head_fragment）：成片镜头 14 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot16 长 57，段 N040）
- W32 [SHORT_RUN_WARN] out 3880–3896（16 帧，129.33 s，段 N041，ep7 shot20/44，head_fragment）：成片镜头 16 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot20 长 44，段 N041）
- W33 [SHORT_RUN_WARN] out 4357–4369（12 帧，145.23 s，段 O011，ep8 shot8/79，tail_fragment）：成片镜头 12 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；tail_fragment 源镜 shot8 长 79，段 O011）
- W34 [SHORT_RUN_WARN] out 4537–4555（18 帧，151.23 s，段 O011，ep8 shot10/65，head_fragment）：成片镜头 18 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot10 长 65，段 O011）
- W35 [SHORT_RUN_WARN] out 4707–4723（16 帧，156.9 s，段 N047，ep8 shot24/49，head_fragment）：成片镜头 16 帧 < min_run_warn 24（规则 33 默认镜头 ≥1s 需理由；head_fragment 源镜 shot24 长 49，段 N047）

## <min_run_warn 成片镜头清单（含 FAIL 与 WARN，便于核对）

| # | out 起-止 | 帧数 | 时间s | 段 | ep | shot/长 | 类型 | 状态 |
|---|---|---|---|---|---|---|---|---|
| 9 | 429–452 | 23 | 14.30 | N006 | ep02 | shot0/24 | tail_fragment | WARN |
| 23 | 1157–1170 | 13 | 38.57 | O003 | ep03 | shot24/48 | tail_fragment | WARN |
| 25 | 1256–1271 | 15 | 41.87 | O003 | ep03 | shot26/15 | full | WARN |
| 27 | 1330–1342 | 12 | 44.33 | O004 | ep03 | shot31/34 | tail_fragment | WARN |
| 29 | 1549–1567 | 18 | 51.63 | O004 | ep03 | shot33/55 | head_fragment | WARN |
| 37 | 2034–2056 | 22 | 67.80 | N022 | ep04 | shot13/45 | head_fragment | WARN |
| 39 | 2111–2123 | 12 | 70.37 | O006 | ep04 | shot20/129 | tail_fragment | WARN |
| 41 | 2297–2316 | 19 | 76.57 | O006 | ep04 | shot22/48 | head_fragment | WARN |
| 44 | 2447–2459 | 12 | 81.57 | O007 | ep05 | shot9/52 | tail_fragment | WARN |
| 47 | 2639–2654 | 15 | 87.97 | N026 | ep05 | shot8/88 | tail_fragment | WARN |
| 55 | 2989–3003 | 14 | 99.63 | N030 | ep05 | shot21/50 | head_fragment | WARN |
| 58 | 3066–3084 | 18 | 102.20 | N032 | ep07 | shot18/34 | head_fragment | WARN |
| 63 | 3278–3300 | 22 | 109.27 | N035 | ep06 | shot27/45 | head_fragment | WARN |
| 64 | 3300–3312 | 12 | 110.00 | O008 | ep06 | shot27/45 | tail_fragment | WARN |
| 69 | 3479–3502 | 23 | 115.97 | O008 | ep06 | shot32/23 | full | WARN |
| 74 | 3758–3777 | 19 | 125.27 | N039 | ep07 | shot14/49 | head_fragment | WARN |
| 76 | 3820–3834 | 14 | 127.33 | N040 | ep07 | shot16/57 | head_fragment | WARN |
| 78 | 3880–3896 | 16 | 129.33 | N041 | ep07 | shot20/44 | head_fragment | WARN |
| 86 | 4357–4369 | 12 | 145.23 | O011 | ep08 | shot8/79 | tail_fragment | WARN |
| 88 | 4537–4555 | 18 | 151.23 | O011 | ep08 | shot10/65 | head_fragment | WARN |
| 92 | 4707–4723 | 16 | 156.90 | N047 | ep08 | shot24/49 | head_fragment | WARN |

## N 段跨源镜清单（按实际帧号计算，不依赖 reason 文本）

- N006 out 429–487（58 帧）ep02 源 f1–59：跨 2 镜 [0, 1]；短残片 run：[]；单镜候选：ep02 shot6 [245,318) 长73帧 → 取 f252–309
- N022 out 1978–2056（78 帧）ep04 源 f847–925：跨 2 镜 [12, 13]；短残片 run：[]；单镜候选：ep04 shot7 [574,664) 长90帧 → 取 f580–657
- N026 out 2639–2699（60 帧）ep05 源 f688–748：跨 2 镜 [8, 9]；短残片 run：[]；单镜候选：ep05 shot10 [755,906) 长151帧 → 取 f800–859
- N028 out 2773–2858（85 帧）ep05 源 f1001–1086：跨 2 镜 [13, 14]；短残片 run：[]；单镜候选：ep05 shot15 [1135,1223) 长88帧 → 取 f1136–1220
- N029 out 2858–2942（84 帧）ep05 源 f1649–1733：跨 2 镜 [23, 24]；短残片 run：[]；单镜候选：ep05 shot17 [1310,1416) 长106帧 → 取 f1321–1404
- N030 out 2942–3003（61 帧）ep05 源 f1514–1575：跨 2 镜 [20, 21]；短残片 run：[]；单镜候选：ep05 shot18 [1416,1481) 长65帧 → 取 f1418–1478
- N032 out 3039–3084（45 帧）ep07 源 f1225–1270：跨 2 镜 [17, 18]；短残片 run：[]；单镜候选：ep07 shot16 [1168,1225) 长57帧 → 取 f1174–1218
- N033 out 3084–3162（78 帧）ep06 源 f1277–1355：跨 2 镜 [20, 21]；短残片 run：[]；单镜候选：ep06 shot23 [1461,1550) 长89帧 → 取 f1466–1543
- N035 out 3236–3300（64 帧）ep06 源 f1631–1695：跨 2 镜 [26, 27]；短残片 run：[]；单镜候选：ep06 shot25 [1567,1631) 长64帧 → 取 f1567–1630
- N039 out 3720–3777（57 帧）ep07 源 f1038–1095：跨 2 镜 [13, 14]；短残片 run：[]；单镜候选：ep07 shot16 [1168,1225) 长57帧 → 取 f1168–1224
- N040 out 3777–3834（57 帧）ep07 源 f1125–1182：跨 2 镜 [15, 16]；短残片 run：[]；单镜候选：ep07 shot16 [1168,1225) 长57帧 → 取 f1168–1224
- N041 out 3834–3896（62 帧）ep07 源 f1286–1348：跨 2 镜 [19, 20]；短残片 run：[]；单镜候选：ep07 shot21 [1376,1451) 长75帧 → 取 f1382–1443
- N044 out 4293–4357（64 帧）ep08 源 f53–117：跨 2 镜 [2, 3]；短残片 run：[]；单镜候选：ep08 shot6 [197,460) 长263帧 → 取 f296–359
- N047 out 4669–4723（54 帧）ep08 源 f1753–1807：跨 2 镜 [23, 24]；短残片 run：[]；单镜候选：ep08 shot22 [1683,1753) 长70帧 → 取 f1691–1744

## 视频独立复核（OpenCV 帧差）

- 解码帧数 5018；参数：{"resize": [108, 192], "gray_mad_threshold": 25.0, "changed_pixel_pct_threshold": 25.0, "changed_pixel_delta": 25, "crop_bottom_frac": 0.0, "sensitivity_note": "降低 vid_mad/vid_pct 更敏感但动作误报增多；默认 25/25 在 1080x1920 24fps 母带实测可检出全部声明切点"}；预测切点 95，检出候选 107，匹配 91
- 漏检预测切点 4；视频多出候选切点 16（默认 WARN，视频侧误报不单独判 FAIL）
- 漏检：[{"pred_frame": 670, "reason": "not_detected_by_video_threshold"}, {"pred_frame": 2699, "reason": "not_detected_by_video_threshold"}, {"pred_frame": 3300, "reason": "not_detected_by_video_threshold"}, {"pred_frame": 4839, "reason": "not_detected_by_video_threshold"}]
- 多出候选（前30）：[{"frame": 457, "time_s": 19.04, "mad": 29.39, "changed_pct": 38.03, "classification": "video_extra_peak_inside_run（多为源片内动作/软切；默认 WARN，需时看图复核）"}, {"frame": 462, "time_s": 19.25, "mad": 25.71, "changed_pct": 32.8, "classification": "video_extra_peak_inside_run（多为源片内动作/软切；默认 WARN，需时看图复核）"}, {"frame": 467, "time_s": 19.46, "mad": 26.9, "changed_pct": 33.95, "classification": "video_extra_peak_inside_run（多为源片内动作/软切；默认 WARN，需时看图复核）"}, {"frame": 471, "time_s": 19.62, "mad": 34.23, "changed_pct": 42.58, "classification": "video_extra_peak_inside_run（多为源片内动作/软切；默认 WARN，需时看图复核）"}, {"frame": 476, "time_s": 19.83, "mad": 31.66, "changed_pct": 40.46, "classification": "video_extra_peak_inside_run（多为源片内动作/软切；默认 WARN，需时看图复核）"}, {"frame": 481, "time_s": 20.04, "mad": 29.22, "changed_pct": 39.43, "classification": "video_extra_peak_inside_run（多为源片内动作/软切；默认 WARN，需时看图复核）"}, {"frame": 486, "time_s": 20.25, "mad": 28.2, "changed_pct": 34.91, "classification": "video_extra_peak_inside_run（多为源片内动作/软切；默认 WARN，需时看图复核）"}, {"frame": 3362, "time_s": 140.08, "mad": 37.71, "changed_pct": 50.0, "classification": "video_extra_peak_inside_run（多为源片内动作/软切；默认 WARN，需时看图复核）"}, {"frame": 3363, "time_s": 140.12, "mad": 25.04, "changed_pct": 31.39, "classification": "video_extra_peak_inside_run（多为源片内动作/软切；默认 WARN，需时看图复核）"}, {"frame": 3367, "time_s": 140.29, "mad": 37.06, "changed_pct": 50.02, "classification": "video_extra_peak_inside_run（多为源片内动作/软切；默认 WARN，需时看图复核）"}, {"frame": 3371, "time_s": 140.46, "mad": 31.47, "changed_pct": 41.38, "classification": "video_extra_peak_inside_run（多为源片内动作/软切；默认 WARN，需时看图复核）"}, {"frame": 3372, "time_s": 140.5, "mad": 31.36, "changed_pct": 42.03, "classification": "video_extra_peak_inside_run（多为源片内动作/软切；默认 WARN，需时看图复核）"}, {"frame": 3375, "time_s": 140.62, "mad": 26.93, "changed_pct": 33.4, "classification": "video_extra_peak_inside_run（多为源片内动作/软切；默认 WARN，需时看图复核）"}, {"frame": 3400, "time_s": 141.67, "mad": 51.48, "changed_pct": 67.77, "classification": "video_extra_peak_inside_run（多为源片内动作/软切；默认 WARN，需时看图复核）"}, {"frame": 4548, "time_s": 189.5, "mad": 51.64, "changed_pct": 70.19, "classification": "video_extra_peak_inside_run（多为源片内动作/软切；默认 WARN，需时看图复核）"}, {"frame": 4724, "time_s": 196.83, "mad": 32.28, "changed_pct": 50.91, "classification": "video_extra_peak_inside_run（多为源片内动作/软切；默认 WARN，需时看图复核）"}]
- 声明闪切对（预测切点间距<min_gap）：0 条
- 未声明强稳定闪切对：0

## 全片成片镜头 run 表（96 条）

| # | out 起-止 | 帧数 | 时间s | 段 | ep | 源帧起-止 | 源镜/长 | fragment_type | 状态 |
|---|---|---|---|---|---|---|---|---|---|
| 0 | 0–64 | 64 | 0.0 | N001 | ep01 | f0–64 | shot0/193 | head_fragment | OK |
| 1 | 64–113 | 49 | 2.13 | N002 | ep01 | f1090–1139 | shot15/59 | middle_fragment | OK |
| 2 | 113–158 | 45 | 3.77 | O001 | ep01 | f1193–1238 | shot17/45 | full | OK |
| 3 | 158–185 | 27 | 5.27 | O001 | ep01 | f1238–1265 | shot18/27 | full | OK |
| 4 | 185–210 | 25 | 6.17 | O001 | ep01 | f1265–1290 | shot19/25 | full | OK |
| 5 | 210–285 | 75 | 7.0 | O001 | ep01 | f1290–1365 | shot20/75 | full | OK |
| 6 | 285–336 | 51 | 9.5 | N003 | ep01 | f655–706 | shot9/87 | middle_fragment | OK |
| 7 | 336–373 | 37 | 11.2 | N004 | ep01 | f890–927 | shot13/57 | middle_fragment | OK |
| 8 | 373–429 | 56 | 12.43 | N005 | ep01 | f1425–1481 | shot22/81 | middle_fragment | OK |
| 9 | 429–452 | 23 | 14.3 | N006 | ep02 | f1–24 | shot0/24 | tail_fragment | WARN |
| 10 | 452–487 | 35 | 15.07 | N006 | ep02 | f24–59 | shot1/53 | head_fragment | OK |
| 11 | 487–560 | 73 | 16.23 | N007 | ep02 | f245–318 | shot6/73 | full | OK |
| 12 | 560–603 | 43 | 18.67 | N008 | ep02 | f351–394 | shot8/78 | head_fragment | OK |
| 13 | 603–670 | 67 | 20.1 | N009 | ep02 | f927–994 | shot18/195 | head_fragment | OK |
| 14 | 670–737 | 67 | 22.33 | N010 | ep02 | f1015–1082 | shot18/195 | middle_fragment | OK |
| 15 | 737–793 | 56 | 24.57 | N011 | ep02 | f1210–1266 | shot21/73 | middle_fragment | OK |
| 16 | 793–860 | 67 | 26.43 | O002 | ep02 | f1275–1342 | shot22/67 | full | OK |
| 17 | 860–889 | 29 | 28.67 | O002 | ep02 | f1342–1371 | shot23/29 | full | OK |
| 18 | 889–946 | 57 | 29.63 | N012 | ep02 | f1733–1790 | shot31/144 | head_fragment | OK |
| 19 | 946–1003 | 57 | 31.53 | N013 | ep02 | f1950–2007 | shot33/103 | middle_fragment | OK |
| 20 | 1003–1043 | 40 | 33.43 | N014 | ep03 | f570–610 | shot8/54 | middle_fragment | OK |
| 21 | 1043–1108 | 65 | 34.77 | N015 | ep03 | f1408–1473 | shot23/117 | head_fragment | OK |
| 22 | 1108–1157 | 49 | 36.93 | N016 | ep03 | f1300–1349 | shot21/56 | head_fragment | OK |
| 23 | 1157–1170 | 13 | 38.57 | O003 | ep03 | f1560–1573 | shot24/48 | tail_fragment | WARN |
| 24 | 1170–1256 | 86 | 39.0 | O003 | ep03 | f1573–1659 | shot25/86 | full | OK |
| 25 | 1256–1271 | 15 | 41.87 | O003 | ep03 | f1659–1674 | shot26/15 | full | WARN |
| 26 | 1271–1330 | 59 | 42.37 | N017 | ep04 | f20–79 | shot0/173 | middle_fragment | OK |
| 27 | 1330–1342 | 12 | 44.33 | O004 | ep03 | f1939–1951 | shot31/34 | tail_fragment | WARN |
| 28 | 1342–1549 | 207 | 44.73 | O004 | ep03 | f1951–2158 | shot32/207 | full | OK |
| 29 | 1549–1567 | 18 | 51.63 | O004 | ep03 | f2158–2176 | shot33/55 | head_fragment | WARN |
| 30 | 1567–1633 | 66 | 52.23 | N018 | ep04 | f290–356 | shot3/88 | middle_fragment | OK |
| 31 | 1633–1671 | 38 | 54.43 | O005 | ep04 | f373–411 | shot4/38 | full | OK |
| 32 | 1671–1767 | 96 | 55.7 | O005 | ep04 | f411–507 | shot5/96 | full | OK |
| 33 | 1767–1842 | 75 | 58.9 | N019 | ep04 | f1385–1460 | shot20/129 | middle_fragment | OK |
| 34 | 1842–1908 | 66 | 61.4 | N020 | ep05 | f1223–1289 | shot16/87 | head_fragment | OK |
| 35 | 1908–1978 | 70 | 63.6 | N021 | ep04 | f580–650 | shot7/90 | middle_fragment | OK |
| 36 | 1978–2034 | 56 | 65.93 | N022 | ep04 | f847–903 | shot12/56 | full | OK |
| 37 | 2034–2056 | 22 | 67.8 | N022 | ep04 | f903–925 | shot13/45 | head_fragment | WARN |
| 38 | 2056–2111 | 55 | 68.53 | N023 | ep04 | f1306–1361 | shot19/76 | middle_fragment | OK |
| 39 | 2111–2123 | 12 | 70.37 | O006 | ep04 | f1493–1505 | shot20/129 | tail_fragment | WARN |
| 40 | 2123–2297 | 174 | 70.77 | O006 | ep04 | f1505–1679 | shot21/174 | full | OK |
| 41 | 2297–2316 | 19 | 76.57 | O006 | ep04 | f1679–1698 | shot22/48 | head_fragment | WARN |
| 42 | 2316–2388 | 72 | 77.2 | N024 | ep05 | f1135–1207 | shot15/88 | head_fragment | OK |
| 43 | 2388–2447 | 59 | 79.6 | N025 | ep05 | f618–677 | shot8/88 | middle_fragment | OK |
| 44 | 2447–2459 | 12 | 81.57 | O007 | ep05 | f743–755 | shot9/52 | tail_fragment | WARN |
| 45 | 2459–2610 | 151 | 81.97 | O007 | ep05 | f755–906 | shot10/151 | full | OK |
| 46 | 2610–2639 | 29 | 87.0 | O007 | ep05 | f906–935 | shot11/29 | full | OK |
| 47 | 2639–2654 | 15 | 87.97 | N026 | ep05 | f688–703 | shot8/88 | tail_fragment | WARN |
| 48 | 2654–2699 | 45 | 88.47 | N026 | ep05 | f703–748 | shot9/52 | head_fragment | OK |
| 49 | 2699–2773 | 74 | 89.97 | N027 | ep05 | f1310–1384 | shot17/106 | head_fragment | OK |
| 50 | 2773–2824 | 51 | 92.43 | N028 | ep05 | f1001–1052 | shot13/51 | full | OK |
| 51 | 2824–2858 | 34 | 94.13 | N028 | ep05 | f1052–1086 | shot14/83 | head_fragment | OK |
| 52 | 2858–2897 | 39 | 95.27 | N029 | ep05 | f1649–1688 | shot23/39 | full | OK |
| 53 | 2897–2942 | 45 | 96.57 | N029 | ep05 | f1688–1733 | shot24/66 | head_fragment | OK |
| 54 | 2942–2989 | 47 | 98.07 | N030 | ep05 | f1514–1561 | shot20/47 | full | OK |
| 55 | 2989–3003 | 14 | 99.63 | N030 | ep05 | f1561–1575 | shot21/50 | head_fragment | WARN |
| 56 | 3003–3039 | 36 | 100.1 | N031 | ep05 | f1611–1647 | shot22/38 | head_fragment | OK |
| 57 | 3039–3066 | 27 | 101.3 | N032 | ep07 | f1225–1252 | shot17/27 | full | OK |
| 58 | 3066–3084 | 18 | 102.2 | N032 | ep07 | f1252–1270 | shot18/34 | head_fragment | WARN |
| 59 | 3084–3132 | 48 | 102.8 | N033 | ep06 | f1277–1325 | shot20/48 | full | OK |
| 60 | 3132–3162 | 30 | 104.4 | N033 | ep06 | f1325–1355 | shot21/67 | head_fragment | OK |
| 61 | 3162–3236 | 74 | 105.4 | N034 | ep06 | f1461–1535 | shot23/89 | head_fragment | OK |
| 62 | 3236–3278 | 42 | 107.87 | N035 | ep06 | f1631–1673 | shot26/42 | full | OK |
| 63 | 3278–3300 | 22 | 109.27 | N035 | ep06 | f1673–1695 | shot27/45 | head_fragment | WARN |
| 64 | 3300–3312 | 12 | 110.0 | O008 | ep06 | f1706–1718 | shot27/45 | tail_fragment | WARN |
| 65 | 3312–3358 | 46 | 110.4 | O008 | ep06 | f1718–1764 | shot28/46 | full | OK |
| 66 | 3358–3401 | 43 | 111.93 | O008 | ep06 | f1764–1807 | shot29/43 | full | OK |
| 67 | 3401–3426 | 25 | 113.37 | O008 | ep06 | f1807–1832 | shot30/25 | full | OK |
| 68 | 3426–3479 | 53 | 114.2 | O008 | ep06 | f1832–1885 | shot31/53 | full | OK |
| 69 | 3479–3502 | 23 | 115.97 | O008 | ep06 | f1885–1908 | shot32/23 | full | WARN |
| 70 | 3502–3562 | 60 | 116.73 | N036 | ep07 | f545–605 | shot9/115 | middle_fragment | OK |
| 71 | 3562–3643 | 81 | 118.73 | N037 | ep07 | f783–864 | shot11/94 | head_fragment | OK |
| 72 | 3643–3720 | 77 | 121.43 | N038 | ep07 | f890–967 | shot12/161 | middle_fragment | OK |
| 73 | 3720–3758 | 38 | 124.0 | N039 | ep07 | f1038–1076 | shot13/38 | full | OK |
| 74 | 3758–3777 | 19 | 125.27 | N039 | ep07 | f1076–1095 | shot14/49 | head_fragment | WARN |
| 75 | 3777–3820 | 43 | 125.9 | N040 | ep07 | f1125–1168 | shot15/43 | full | OK |
| 76 | 3820–3834 | 14 | 127.33 | N040 | ep07 | f1168–1182 | shot16/57 | head_fragment | WARN |
| 77 | 3834–3880 | 46 | 127.8 | N041 | ep07 | f1286–1332 | shot19/46 | full | OK |
| 78 | 3880–3896 | 16 | 129.33 | N041 | ep07 | f1332–1348 | shot20/44 | head_fragment | WARN |
| 79 | 3896–3957 | 61 | 129.87 | O009 | ep07 | f1390–1451 | shot21/75 | tail_fragment | OK |
| 80 | 3957–4038 | 81 | 131.9 | O009,N042 | ep07 | f1451–1532 | shot22/183 | head_fragment | OK |
| 81 | 4038–4158 | 120 | 134.6 | O010 | ep07 | f1731–1851 | shot25/146 | tail_fragment | OK |
| 82 | 4158–4221 | 63 | 138.6 | O010 | ep07 | f1851–1914 | shot26/63 | full | OK |
| 83 | 4221–4293 | 72 | 140.7 | N043 | ep08 | f380–452 | shot6/263 | middle_fragment | OK |
| 84 | 4293–4322 | 29 | 143.1 | N044 | ep08 | f53–82 | shot2/29 | full | OK |
| 85 | 4322–4357 | 35 | 144.07 | N044 | ep08 | f82–117 | shot3/46 | head_fragment | OK |
| 86 | 4357–4369 | 12 | 145.23 | O011 | ep08 | f613–625 | shot8/79 | tail_fragment | WARN |
| 87 | 4369–4537 | 168 | 145.63 | O011 | ep08 | f625–793 | shot9/168 | full | OK |
| 88 | 4537–4555 | 18 | 151.23 | O011 | ep08 | f793–811 | shot10/65 | head_fragment | WARN |
| 89 | 4555–4614 | 59 | 151.83 | N045 | ep08 | f470–529 | shot7/86 | middle_fragment | OK |
| 90 | 4614–4669 | 55 | 153.8 | N046 | ep08 | f1160–1215 | shot17/73 | middle_fragment | OK |
| 91 | 4669–4707 | 38 | 155.63 | N047 | ep08 | f1753–1791 | shot23/38 | full | OK |
| 92 | 4707–4723 | 16 | 156.9 | N047 | ep08 | f1791–1807 | shot24/49 | head_fragment | WARN |
| 93 | 4723–4777 | 54 | 157.43 | N048 | ep08 | f1685–1739 | shot22/70 | middle_fragment | OK |
| 94 | 4777–4839 | 62 | 159.23 | N049 | ep08 | f1385–1447 | shot19/189 | middle_fragment | OK |
| 95 | 4839–5018 | 179 | 161.3 | O012 | ep08 | f1944–2123 | shot25/283 | tail_fragment | OK |

