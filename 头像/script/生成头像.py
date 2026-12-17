#!/usr/bin/env python
# 本地管线头像生成: 复用 ImagePipeline/scripts/IconBatch.py 的 FLUX 官方参数档
# 产出: 头像/*.png(1024) + 同名 .md 提示词存档 + *_circle.png 圆形裁切预览
import json
import os
import sys
import time

PIPELINE_SCRIPTS = r"D:\AIGamePipeline\ImagePipeline\scripts"
sys.path.insert(0, PIPELINE_SCRIPTS)
from IconBatch import build_flux, post_json, wait_for, fetch_image, FLUX  # noqa: E402

OUT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.makedirs(OUT_DIR, exist_ok=True)

PROMPT = (
    "Warm healing 2D flat illustration avatar portrait, head-and-shoulders portrait "
    "cropped at upper chest, no hands visible. A friendly Chinese woman around 30 years old, "
    "round soft face, shoulder-length black hair, gentle warm smile looking at the viewer, "
    "wearing a beige knit sweater. Cozy warm yellow window-light, plain warm cream solid "
    "background. Subject centered with safe margins for circular profile-picture cropping, "
    "head and shoulders fill about 65 percent of the frame. Clean flat vector-like illustration, "
    "soft warm colors. No text, no watermark, no celebrity likeness, no photorealism, "
    "no deformed hands, no extra fingers."
)
NEGATIVE = ""
SEEDS = [10101, 20202, 30303]
WIDTH = HEIGHT = 1024


def write_metadata(png_path, workflow, seed, source_name):
    from PIL import Image, PngImagePlugin

    im = Image.open(png_path)
    info = PngImagePlugin.PngInfo()
    info.add_text("prompt", json.dumps(workflow, ensure_ascii=False))
    info.add_text("ai_prompt", PROMPT)
    info.add_text("ai_negative", NEGATIVE)
    info.add_text("ai_seed", str(seed))
    info.add_text("ai_model", FLUX["model"])
    info.add_text("ai_params", "steps=%s cfg=%s sampler=%s scheduler=%s res=%dx%d" % (
        FLUX["steps"], FLUX["cfg"], FLUX["sampler"], FLUX["scheduler"], WIDTH, HEIGHT))
    info.add_text("ai_workflow", "text2img")
    info.add_text("ai_source", source_name)
    info.add_text("ai_asset", png_path)
    im.save(png_path, pnginfo=info)
    return im.size


def write_circle_preview(png_path):
    from PIL import Image, ImageDraw

    im = Image.open(png_path).convert("RGBA")
    size = 512
    im = im.resize((size, size), Image.LANCZOS)
    mask = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(mask)
    d.ellipse((0, 0, size, size), fill=255)
    out = Image.new("RGBA", (size, size), (255, 255, 255, 255))
    out.paste(im, (0, 0), mask)
    preview = png_path.replace(".png", "_circle.png")
    out.save(preview)
    return preview


def write_sidecar(png_path, seed, workflow, elapsed):
    md_path = png_path.replace(".png", ".md")
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write("asset: %s\n" % png_path)
        fh.write("# 禾禾讲故事 头像 seed=%d\n\n" % seed)
        fh.write("- 模型: flux3 (%s)\n" % FLUX["model"])
        fh.write("- 参数: steps=%s cfg=%s sampler=%s scheduler=%s 分辨率=%dx%d seed=%d\n" % (
            FLUX["steps"], FLUX["cfg"], FLUX["sampler"], FLUX["scheduler"], WIDTH, HEIGHT, seed))
        fh.write("- 耗时: %.1f秒\n\n" % elapsed)
        fh.write("## 提示词\n\n%s\n\n" % PROMPT)
        fh.write("## 负向提示词\n\n(空, FLUX官方蒸馏档)\n\n")
        fh.write("## 后处理\n\n圆形裁切预览 *_circle.png 仅供检查, 原图1024x1024上传抖音时由平台裁圆。\n\n")
        fh.write("## 完整 workflow JSON\n\n```json\n%s\n```\n" % json.dumps(workflow, ensure_ascii=False, indent=2))
    return md_path


def main():
    for seed in SEEDS:
        t0 = time.time()
        graph = build_flux(PROMPT, NEGATIVE, WIDTH, HEIGHT, seed)
        graph["10"]["inputs"]["filename_prefix"] = "douyin_avatar_hehe"
        resp = post_json("/prompt", {"prompt": graph, "client_id": "douyin-avatar"})
        prompt_id = resp.get("prompt_id")
        if not prompt_id:
            print("seed %d 提交失败: %s" % (seed, resp))
            return 1
        info, err = wait_for(prompt_id, timeout=600)
        elapsed = time.time() - t0
        if err:
            print("seed %d 失败: %s" % (seed, err))
            return 1
        dest = os.path.join(OUT_DIR, "禾禾讲故事_头像_seed%d.png" % seed)
        fetch_image(info, dest)
        write_metadata(dest, graph, seed, info.get("filename", ""))
        write_circle_preview(dest)
        write_sidecar(dest, seed, graph, elapsed)
        print("seed %d OK %.1fs -> %s" % (seed, elapsed, dest), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
