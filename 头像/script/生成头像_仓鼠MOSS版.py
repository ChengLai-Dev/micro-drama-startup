#!/usr/bin/env python
# 本地管线头像 V5: MOSS 重跑仓鼠特征版4个(保留圆耳朵/鼓腮帮/胡须/瓜子等物种特征, 加回大眼睛坐垫可爱感)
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

SPECIES = (
    "unmistakably a golden hamster: perfectly round small ears on top sides of a huge round head "
    "(round ears, NOT pointed cat ears), two enormous bulging cheek pouches on both sides of the face "
    "stuffed full, short snout with a small pink nose, long thin white whiskers, tiny pink front paws, "
    "plump spherical chubby body with no visible neck, tiny tail hidden"
)
CUTE = (
    "adorable cute chibi mascot illustration, big sparkly eyes, happy cheerful tiny smile, "
    "sitting on a small round cushion facing the viewer"
)

VARIANTS = [
    ("A_塞满腮帮", 22222,
     "Cute chibi flat illustration avatar of a golden hamster, " + SPECIES + ", " + CUTE +
     ", holding a big striped sunflower seed up to its mouth with tiny paws, cheek pouches visibly stuffed "
     "with more sunflower seeds peeking out, solid soft sky-blue background, centered, hamster head fills "
     "70 percent of the frame. Safe margins for circular cropping. "
     "No text, no watermark, no headphones, no pointed ears."),
    ("B_抱爆米花耳机", 33333,
     "Cute chibi flat illustration avatar of a golden hamster, " + SPECIES + ", " + CUTE +
     ", hugging a red-and-white striped popcorn bucket against its belly, small headphones resting around "
     "its neck below the chin so the round ears stay fully visible, solid soft sky-blue background, centered, "
     "hamster fills most of the frame. Safe margins for circular cropping. "
     "No text, no watermark, no pointed ears."),
    ("C_Q版大头", 44444,
     "Adorable super-deformed chibi sticker illustration of a golden hamster with an enormous round head and "
     "a tiny round body, " + SPECIES +
     ", big sparkly squinting happy eyes, two front paws holding a giant sunflower seed against its chest, "
     "one tiny buck tooth peeking out, solid soft mint-green background, head fills 75 percent of the frame. "
     "Safe margins for circular cropping. No text, no watermark, no pointed ears."),
    ("D_站姿抱种子", 55555,
     "Cute stylized illustration of a golden hamster standing upright on its hind legs facing the viewer, " +
     SPECIES +
     ", big sparkly eyes, holding a big striped sunflower seed with both tiny front paws at chest height, "
     "long white whiskers clearly visible, solid soft peach background, whole hamster centered filling most "
     "of the frame. Safe margins for circular cropping. No text, no watermark, no pointed ears."),
]


def write_metadata(png_path, workflow, prompt, seed, source_name):
    from PIL import Image, PngImagePlugin

    im = Image.open(png_path)
    info = PngImagePlugin.PngInfo()
    info.add_text("prompt", json.dumps(workflow, ensure_ascii=False))
    info.add_text("ai_prompt", prompt)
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


def write_sidecar(png_path, label, prompt, seed, workflow, elapsed):
    md_path = png_path.replace(".png", ".md")
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write("asset: %s\n" % png_path)
        fh.write("# 晚晚追剧日记 仓鼠MOSS版 %s seed=%d\n\n" % (label, seed))
        fh.write("- 模型: moss (%s), steps=%s cfg=%s sampler=%s scheduler=%s SLG=%s\n" % (
            MOSS["model"], MOSS["steps"], MOSS["cfg"], MOSS["sampler"], MOSS["scheduler"], MOSS["slg_single"]))
        fh.write("- 负向: %s\n- 耗时: %.1f秒\n\n## 提示词\n\n%s\n\n## workflow JSON\n\n```json\n%s\n```\n" % (
            NEGATIVE, elapsed, prompt, json.dumps(workflow, ensure_ascii=False, indent=2)))


def main():
    for label, seed, prompt in VARIANTS:
        t0 = time.time()
        graph = build_moss(prompt, NEGATIVE, WIDTH, HEIGHT, seed)
        graph["10"]["inputs"]["filename_prefix"] = "douyin_avatar_hamster_moss"
        resp = post_json("/prompt", {"prompt": graph, "client_id": "douyin-hamster-moss"})
        prompt_id = resp.get("prompt_id")
        if not prompt_id:
            print(label, "提交失败", resp)
            return 1
        info, err = wait_for(prompt_id, timeout=900)
        elapsed = time.time() - t0
        if err:
            print(label, "失败", err)
            return 1
        dest = os.path.join(OUT_DIR, "晚晚追剧日记_仓鼠MOSS-%s_seed%d.png" % (label, seed))
        fetch_image(info, dest)
        write_metadata(dest, graph, prompt, seed, info.get("filename", ""))
        write_circle_preview(dest)
        write_sidecar(dest, label, prompt, seed, graph, elapsed)
        print("%s OK %.1fs -> %s" % (label, elapsed, dest), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
