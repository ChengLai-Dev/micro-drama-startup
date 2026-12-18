# -*- coding: utf-8 -*-
# 阶段0 素材标准化（确定性程序；通用：不写死剧名/集数/源命名/规格）
# 用法:
#   python 阶段0_素材清单.py --drama-dir 工作区\<剧名>
#   python script\阶段0_素材清单.py          （工作区脚本 shim 自动设 DRAMA_DIR）
# 输出: <剧>\分析\素材清单.json（含 drama=目录名、source_pattern、每集实测规格）
import argparse
import json
import os
import sys

REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
if os.path.join(REPO_ROOT, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(REPO_ROOT, "tools"))
from 剧配置 import resolve_drama_dir, drama_name, discover_sources, probe_video, find_repo_root  # noqa: E402

try:
    REPO_ROOT = find_repo_root()
except SystemExit:
    pass


def main(argv=None):
    ap = argparse.ArgumentParser(description="阶段0 素材标准化：扫描原片并按 ffprobe 实测写 分析\\素材清单.json")
    ap.add_argument("--drama-dir", default=None, help="剧工作区目录（默认环境变量 DRAMA_DIR / 当前剧）")
    args = ap.parse_args(argv)
    drama_dir = resolve_drama_dir(args.drama_dir, script_file=__file__, repo_root=REPO_ROOT)
    src_dir = os.path.join(drama_dir, "原片")
    out_path = os.path.join(drama_dir, "分析", "素材清单.json")
    disc = discover_sources(drama_dir)
    if not disc["sources"]:
        raise SystemExit("[阶段0] 原片目录找不到剧集文件: %s" % src_dir)
    episodes = []
    for ep_num in disc["episodes"]:
        path = disc["sources"][ep_num]
        pr = probe_video(path)
        episodes.append({
            "ep": ep_num,
            "file": os.path.basename(path),
            "path": path,
            "duration": pr["duration"],
            "nb_frames": pr["nb_frames"],
            "width": pr["width"],
            "height": pr["height"],
            "fps": pr["fps"],
            "vcodec": pr["vcodec"],
            "acodec": pr["acodec"],
            "sample_rate": pr["sample_rate"],
            "channels": pr["channels"],
            "bitrate": pr["bitrate"],
            "has_subtitle_track": pr["has_subtitle_track"],
            "size": os.path.getsize(path),
        })
        print("ep%02d %s dur=%.3fs frames=%d %dx%d %.2ffps audio=%s" % (
            ep_num, os.path.basename(path), pr["duration"], pr["nb_frames"],
            pr["width"], pr["height"], pr["fps"], pr["acodec"]), flush=True)
    out = {
        "drama": drama_name(drama_dir),
        "source_pattern": disc["pattern"],
        "episode_count": len(episodes),
        "spec_summary": {
            "width": sorted(set(e["width"] for e in episodes)),
            "height": sorted(set(e["height"] for e in episodes)),
            "fps": sorted(set(round(e["fps"], 3) for e in episodes)),
            "acodec": sorted(set(str(e["acodec"]) for e in episodes)),
            "has_subtitle_track": any(e["has_subtitle_track"] for e in episodes),
            "total_duration": round(sum(e["duration"] for e in episodes), 3),
            "total_frames": sum(e["nb_frames"] for e in episodes),
        },
        "episodes": episodes,
    }
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("DONE ->", out_path)
    print("summary:", json.dumps(out["spec_summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
