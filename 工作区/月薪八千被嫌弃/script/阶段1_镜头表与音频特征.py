# -*- coding: utf-8 -*-
# 工作区脚本 shim（自动定位剧工作区与仓库根，调用根目录通用阶段脚本；逻辑统一维护在根目录，避免按剧复制漂移）
import os, runpy, sys
_DRAMA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["DRAMA_DIR"] = _DRAMA
_ROOT = None
_cur = _DRAMA
while True:
    if os.path.isfile(os.path.join(_cur, "AGENTS.md")) and os.path.isfile(os.path.join(_cur, "tools", "剧配置.py")):
        _ROOT = _cur
        break
    _parent = os.path.dirname(_cur)
    if _parent == _cur:
        break
    _cur = _parent
if _ROOT is None:
    raise SystemExit("[shim] 找不到仓库根（需含 AGENTS.md 与 tools/剧配置.py）")
_target = os.path.join(_ROOT, "阶段1_镜头表与音频特征.py")
if not os.path.isfile(_target):
    raise SystemExit("[shim] 根目录阶段脚本不存在: " + _target)
sys.argv[0] = _target
runpy.run_path(_target, run_name="__main__")
