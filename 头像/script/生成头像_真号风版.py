#!/usr/bin/env python
# 本地管线头像 V3: 按同类真号风格出5个候选(A动漫看手机/B生活淡笑/C背影氛围/D吉祥物/E文字logo)
import json
import os
import sys
import time

PIPELINE_SCRIPTS = r"D:\AIGamePipeline\ImagePipeline\scripts"
sys.path.insert(0, PIPELINE_SCRIPTS)
from IconBatch import build_flux, post_json, wait_for, fetch_image, FLUX  # noqa: E402

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.dirname(SCRIPT_DIR)
os.makedirs(OUT_DIR, exist_ok=True)
WIDTH = HEIGHT = 1024

VARIANTS = [
    ("A_动漫看手机", 70707,
     "Soft anime flat illustration avatar portrait, a young woman with long straight dark hair wearing "
     "large white over-ear headphones, sitting sideways indoors looking down at a smartphone held in both "
     "hands, calm relaxed expression with a tiny subtle smile, eyes on the phone not looking at the viewer, "
     "plain soft light background, bust portrait slightly off-center, clean simple colors, quiet cozy mood. "
     "Safe margins for circular cropping. No text, no watermark, no photorealism."),
    ("B_生活自拍淡笑", 80808,
     "Semi-realistic lifestyle illustration in candid selfie style, a young East Asian woman with long black "
     "hair wearing a white knit top, sitting by a cafe window, gentle closed-mouth smile glancing slightly "
     "to the side rather than posing straight at the camera, soft natural window light, warm blurred cafe "
     "background, relaxed everyday snapshot feeling, head and shoulders fill most of the frame, face off-center. "
     "Safe margins for circular cropping. No text, no watermark, no celebrity likeness."),
    ("C_背影氛围", 90909,
     "Warm lifestyle flat illustration seen from behind, a young woman with long dark hair in a low ponytail "
     "sitting on a sofa seen from a three-quarter back view watching a television drama, holding a warm mug, "
     "face not visible, cozy evening living room with a small plant and soft lamp light, peaceful homey "
     "atmosphere, subject fills the center, safe margins for circular cropping. No text, no watermark, "
     "no visible face."),
    ("D_吉祥物仓鼠", 11111,
     "Cute chibi mascot flat illustration, a round fluffy golden hamster sitting on a small cushion hugging "
     "a bucket of popcorn, tiny headphones resting around its neck, big sparkly eyes looking up with a happy "
     "expression, solid soft sky-blue background, centered mascot filling most of the frame, clean sticker "
     "illustration style. No text, no watermark."),
]


def write_metadata(png_path, workflow, prompt, seed, source_name):
    from PIL import Image, PngImagePlugin

    im = Image.open(png_path)
    info = PngImagePlugin.PngInfo()
    info.add_text("prompt", json.dumps(workflow, ensure_ascii=False))
    info.add_text("ai_prompt", prompt)
    info.add_text("ai_negative", "")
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


def write_sidecar(png_path, label, prompt, seed, workflow, elapsed):
    md_path = png_path.replace(".png", ".md")
    with open(md_path, "w", encoding="utf-8") as fh:
        fh.write("asset: %s\n" % png_path)
        fh.write("# 晚晚追剧日记 头像候选 %s seed=%d\n\n" % (label, seed))
        fh.write("- 模型: flux3 (%s), steps=%s cfg=%s\n" % (FLUX["model"], FLUX["steps"], FLUX["cfg"]))
        fh.write("- 耗时: %.1f秒\n\n## 提示词\n\n%s\n\n## workflow JSON\n\n```json\n%s\n```\n" % (
            elapsed, prompt, json.dumps(workflow, ensure_ascii=False, indent=2)))


def make_text_logo():
    from PIL import Image, ImageDraw, ImageFont

    size = 1024
    im = Image.new("RGB", (size, size), (253, 246, 231))
    d = ImageDraw.Draw(im)
    # 底部暖橙色圆弧装饰(圆形裁切安全区内)
    d.ellipse((-200, 760, 1224, 1500), fill=(251, 191, 36))
    # 播放按钮图形: 圆角电视框 + 三角
    d.rounded_rectangle((362, 150, 662, 340), radius=36, outline=(120, 53, 15), width=18)
    d.polygon([(472, 210), (472, 285), (550, 247)], fill=(234, 88, 12))
    d.line([(512, 340), (512, 392)], fill=(120, 53, 15), width=16)

    def font_for(px, bold=True):
        for p in ([r"C:\Windows\Fonts\msyhbd.ttc", r"C:\Windows\Fonts\msyh.ttc"] if bold else
                  [r"C:\Windows\Fonts\msyh.ttc"]):
            if os.path.exists(p):
                return ImageFont.truetype(p, px)
        return ImageFont.load_default()

    def centered(text, y, fnt, fill):
        bbox = d.textbbox((0, 0), text, font=fnt)
        tw = bbox[2] - bbox[0]
        d.text(((size - tw) // 2, y), text, font=fnt, fill=fill)

    centered("晚晚追剧日记", 430, font_for(118), (69, 26, 3))
    centered("一起追剧到大结局", 600, font_for(52, bold=False), (146, 64, 14))
    dest = os.path.join(OUT_DIR, "晚晚追剧日记_头像E_文字logo.png")
    im.save(dest)
    write_circle_preview(dest)
    with open(dest.replace(".png", ".md"), "w", encoding="utf-8") as fh:
        fh.write("asset: %s\n# 晚晚追剧日记 头像候选 E_文字logo\n\n程序排字(PIL, 微软雅黑粗体), 无AI生成文字, 避免错字。\n" % dest)
    print("E_文字logo OK ->", dest, flush=True)


def main():
    for label, seed, prompt in VARIANTS:
        t0 = time.time()
        graph = build_flux(prompt, "", WIDTH, HEIGHT, seed)
        graph["10"]["inputs"]["filename_prefix"] = "douyin_avatar_v3"
        resp = post_json("/prompt", {"prompt": graph, "client_id": "douyin-avatar-v3"})
        prompt_id = resp.get("prompt_id")
        if not prompt_id:
            print(label, "提交失败", resp)
            return 1
        info, err = wait_for(prompt_id, timeout=600)
        elapsed = time.time() - t0
        if err:
            print(label, "失败", err)
            return 1
        dest = os.path.join(OUT_DIR, "晚晚追剧日记_头像%s_seed%d.png" % (label, seed))
        fetch_image(info, dest)
        write_metadata(dest, graph, prompt, seed, info.get("filename", ""))
        write_circle_preview(dest)
        write_sidecar(dest, label, prompt, seed, graph, elapsed)
        print("%s OK %.1fs -> %s" % (label, elapsed, dest), flush=True)
    make_text_logo()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
