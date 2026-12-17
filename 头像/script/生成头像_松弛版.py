#!/usr/bin/env python
# 本地管线头像生成 V2 松弛生活感版: 复用 IconBatch.build_flux 官方参数档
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
    "Relaxed candid lifestyle flat illustration, NOT a formal portrait, not centered symmetric pose. "
    "A Chinese woman in her late 20s lounging on a cozy sofa at home watching short dramas, "
    "three-quarter side view glancing back over her shoulder at the viewer with an amused surprised "
    "laughing expression, head tilted playfully. Loose low ponytail with messy strands, oversized hoodie, "
    "headphones resting around her neck, hugging a large soft cushion against her body with hands hidden "
    "behind the cushion. Waist-up close framing, face large and off-center, warm evening living-room light, "
    "soft blurred sofa and television glow in the background, lived-in cozy atmosphere, spontaneous snapshot "
    "feeling. Safe margins for circular profile-picture cropping. Clean flat illustration, warm colors. "
    "No text, no watermark, no celebrity likeness, no photorealism, no visible fingers."
)
NEGATIVE = ""
SEEDS = [40404, 50505, 60606]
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


def write_circle_preview(png_path):
    from PIL import Image, ImageDraw

    im = Image.open(png_path).convert("RGBA").resize((512, 512), Image.LANCZOS)
    mask = Image.new("L", (512, 512), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, 512, 512), fill=255)
    out = Image.new("RGBA", (512, 512), (255, 255, 255, 255))
    out.paste(im, (0, 0), mask)
    out.save(png_path.replace(".png", "_circle.png"))


def write_sidecar(png_path, seed, workflow, elapsed):
    md_path = png_path.replace(".png", ".md")
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write("asset: %s\n" % png_path)
        fh.write("# 禾禾讲故事 头像松弛版 seed=%d\n\n" % seed)
        fh.write("- 模型: flux3 (%s)\n" % FLUX["model"])
        fh.write("- 参数: steps=%s cfg=%s sampler=%s scheduler=%s 分辨率=%dx%d seed=%d\n" % (
            FLUX["steps"], FLUX["cfg"], FLUX["sampler"], FLUX["scheduler"], WIDTH, HEIGHT, seed))
        fh.write("- 耗时: %.1f秒\n\n" % elapsed)
        fh.write("## 提示词\n\n%s\n\n" % PROMPT)
        fh.write("## 负向提示词\n\n(空, FLUX官方蒸馏档)\n\n")
        fh.write("## 设计说明\n\nV2松弛生活感: 沙发侧坐回眸+抱垫子(手藏垫后避手部错误)+耳机+低马尾, 非正式肖像。\n\n")
        fh.write("## 完整 workflow JSON\n\n```json\n%s\n```\n" % json.dumps(workflow, ensure_ascii=False, indent=2))


def main():
    for seed in SEEDS:
        t0 = time.time()
        graph = build_flux(PROMPT, NEGATIVE, WIDTH, HEIGHT, seed)
        graph["10"]["inputs"]["filename_prefix"] = "douyin_avatar_hehe_relaxed"
        resp = post_json("/prompt", {"prompt": graph, "client_id": "douyin-avatar-v2"})
        prompt_id = resp.get("prompt_id")
        if not prompt_id:
            print("seed %d 提交失败: %s" % (seed, resp))
            return 1
        info, err = wait_for(prompt_id, timeout=600)
        elapsed = time.time() - t0
        if err:
            print("seed %d 失败: %s" % (seed, err))
            return 1
        dest = os.path.join(OUT_DIR, "禾禾讲故事_头像松弛版_seed%d.png" % seed)
        fetch_image(info, dest)
        write_metadata(dest, graph, seed, info.get("filename", ""))
        write_circle_preview(dest)
        write_sidecar(dest, seed, graph, elapsed)
        print("seed %d OK %.1fs -> %s" % (seed, elapsed, dest), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
