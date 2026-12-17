#!/usr/bin/env python
# 本地管线头像 V6: MOSS-B 同款风格, 姿势改站姿(抱爆米花站立), 同提示词换3个seed
import json
import os
import sys
import time

PIPELINE_SCRIPTS = r"D:\AIGamePipeline\ImagePipeline\scripts"
sys.path.insert(0, PIPELINE_SCRIPTS)
from IconBatch import build_moss, post_json, wait_for, fetch_image, MOSS  # noqa: E402

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.dirname(SCRIPT_DIR)
os.makedirs(OUT_DIR, exist_ok=True)
WIDTH = HEIGHT = 1024
NEGATIVE = "nsfw, worst quality, bad anatomy, watermark, jpeg artifact"

PROMPT = (
    "Cute chibi flat illustration avatar of a golden hamster standing upright on its hind legs facing the "
    "viewer, both tiny pink hind feet planted side by side on the ground, plump round upright body. "
    "Unmistakably a golden hamster: perfectly round small ears on top sides of a huge round head "
    "(round ears, NOT pointed cat ears), two enormous bulging cheek pouches on both sides of the face "
    "stuffed full, short snout with a small pink nose, long thin white whiskers, tiny pink front paws. "
    "Adorable cute chibi mascot illustration, big sparkly eyes, happy cheerful tiny smile, holding a "
    "red-and-white striped popcorn bucket with both tiny front paws at belly height, small headphones "
    "resting around its neck below the chin so the round ears stay fully visible, solid soft sky-blue "
    "background, centered whole hamster filling most of the frame, soft shadow under its feet. "
    "Safe margins for circular cropping. No text, no watermark, no pointed ears, not sitting, not lying down."
)
SEEDS = [66666, 77777, 88888]


def write_metadata(png_path, workflow, seed, source_name):
    from PIL import Image, PngImagePlugin

    im = Image.open(png_path)
    info = PngImagePlugin.PngInfo()
    info.add_text("prompt", json.dumps(workflow, ensure_ascii=False))
    info.add_text("ai_prompt", PROMPT)
    info.add_text("ai_negative", NEGATIVE)
    info.add_text("ai_seed", str(seed))
    info.add_text("ai_model", MOSS["model"])
    info.add_text("ai_params", "steps=%s cfg=%s sampler=%s scheduler=%s slg=%s res=%dx%d" % (
        MOSS["steps"], MOSS["cfg"], MOSS["sampler"], MOSS["scheduler"], MOSS["slg_single"], WIDTH, HEIGHT))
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
        fh.write("# 晚晚追剧日记 仓鼠MOSS-B站姿版 seed=%d\n\n" % seed)
        fh.write("- 模型: moss (%s), steps=%s cfg=%s sampler=%s scheduler=%s SLG=%s\n" % (
            MOSS["model"], MOSS["steps"], MOSS["cfg"], MOSS["sampler"], MOSS["scheduler"], MOSS["slg_single"]))
        fh.write("- 负向: %s\n- 耗时: %.1f秒\n\n## 提示词\n\n%s\n\n## workflow JSON\n\n```json\n%s\n```\n" % (
            NEGATIVE, elapsed, PROMPT, json.dumps(workflow, ensure_ascii=False, indent=2)))


def main():
    for seed in SEEDS:
        t0 = time.time()
        graph = build_moss(PROMPT, NEGATIVE, WIDTH, HEIGHT, seed)
        graph["10"]["inputs"]["filename_prefix"] = "douyin_avatar_hamster_moss_standing"
        resp = post_json("/prompt", {"prompt": graph, "client_id": "douyin-hamster-moss-standing"})
        prompt_id = resp.get("prompt_id")
        if not prompt_id:
            print("seed %d 提交失败 %s" % (seed, resp))
            return 1
        info, err = wait_for(prompt_id, timeout=900)
        elapsed = time.time() - t0
        if err:
            print("seed %d 失败 %s" % (seed, err))
            return 1
        dest = os.path.join(OUT_DIR, "晚晚追剧日记_仓鼠MOSS-B站姿_seed%d.png" % seed)
        fetch_image(info, dest)
        write_metadata(dest, graph, seed, info.get("filename", ""))
        write_circle_preview(dest)
        write_sidecar(dest, seed, graph, elapsed)
        print("seed %d OK %.1fs -> %s" % (seed, elapsed, dest), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
