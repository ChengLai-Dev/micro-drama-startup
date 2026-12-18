# -*- coding: utf-8 -*-
import importlib.util, os, sys
spec = importlib.util.spec_from_file_location("oan", r"D:\Code\opencode-workspace\短剧创业\工作区\全家怕我磕碰，对手怕我出山\script\阶段4_O定帧分析.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
jobs = [
    ("O01", 102, 250, 390),
    ("O02a", 102, 540, 700),
    ("O02b", 102, 880, 1000),
    ("O03", 102, 1180, 1360),
    ("O04", 102, 1540, 1720),
    ("O05", 103, 20, 220),
    ("O06", 103, 470, 640),
    ("O07", 103, 1160, 1360),
    ("O08", 104, 170, 340),
    ("O09", 105, 800, 950),
    ("O10", 105, 920, 1090),
    ("O11", 105, 1070, 1240),
    ("O12", 105, 1580, 1700),
]
for tag, ep, f0, f1 in jobs:
    res, out_dir = m.analyze(ep, f0, f1, tag, make_tile=True)
