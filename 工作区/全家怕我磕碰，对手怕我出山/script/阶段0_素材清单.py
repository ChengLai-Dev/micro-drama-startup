# -*- coding: utf-8 -*-
# 阶段0 素材标准化（确定性程序）
# 用法: python script\阶段0_素材清单.py
# 输出: 分析\素材清单.json
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT, "原片")
OUT_PATH = os.path.join(ROOT, "分析", "素材清单.json")
DRAMA = "全家怕我磕碰，对手怕我出山"


def probe(path):
    cmd = [
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", path,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if r.returncode != 0:
        raise RuntimeError("ffprobe failed: %s\n%s" % (path, r.stderr))
    return json.loads(r.stdout)


def parse_fps(s):
    if "/" in s:
        a, b = s.split("/")
        return float(a) / float(b) if float(b) else 0.0
    return float(s)


def main():
    episodes = []
    files = []
    for name in os.listdir(SRC_DIR):
        if name.lower().endswith(".mp4") and name.startswith("第") and name.endswith("集.mp4"):
            ep_num = int(name[1:name.index("集")])
            files.append((ep_num, name))
    files.sort()
    for ep_num, name in files:
        path = os.path.join(SRC_DIR, name)
        info = probe(path)
        fmt = info["format"]
        v = next(s for s in info["streams"] if s["codec_type"] == "video")
        a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
        sub = [s for s in info["streams"] if s["codec_type"] == "subtitle"]
        fps = parse_fps(v.get("r_frame_rate", "0/1"))
        dur = float(fmt.get("duration", 0))
        nb_frames = int(v.get("nb_frames", 0)) if v.get("nb_frames") else int(round(dur * fps))
        episodes.append({
            "ep": ep_num,
            "file": name,
            "path": path,
            "duration": round(dur, 3),
            "nb_frames": nb_frames,
            "width": int(v["width"]),
            "height": int(v["height"]),
            "fps": round(fps, 4),
            "vcodec": v.get("codec_name"),
            "bitrate": int(fmt.get("bit_rate", 0)),
            "acodec": a.get("codec_name") if a else None,
            "sample_rate": int(a.get("sample_rate", 0)) if a else None,
            "channels": int(a.get("channels", 0)) if a else None,
            "has_subtitle_track": bool(sub),
            "size": os.path.getsize(path),
        })
        print("ep%02d %s dur=%.3fs frames=%d %dx%d %.2ffps audio=%s sub=%s" % (
            ep_num, name, dur, nb_frames, episodes[-1]["width"], episodes[-1]["height"],
            fps, episodes[-1]["acodec"], bool(sub)), flush=True)

    out = {
        "drama": DRAMA,
        "episode_count": len(episodes),
        "spec_summary": {
            "width": sorted(set(e["width"] for e in episodes)),
            "height": sorted(set(e["height"] for e in episodes)),
            "fps": sorted(set(e["fps"] for e in episodes)),
            "acodec": sorted(set(str(e["acodec"]) for e in episodes)),
            "has_subtitle_track": any(e["has_subtitle_track"] for e in episodes),
            "total_duration": round(sum(e["duration"] for e in episodes), 3),
            "total_frames": sum(e["nb_frames"] for e in episodes),
        },
        "episodes": episodes,
    }
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("DONE ->", OUT_PATH)
    print("summary:", json.dumps(out["spec_summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
