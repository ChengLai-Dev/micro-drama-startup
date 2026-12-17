#!/usr/bin/env python
# 用 FLUX ReferenceMultiLatent 参考编辑: 输入=MOSS-B 坐姿原图, 只改姿势为站姿, 其余保持不变
# graph 结构复用管线 skill scripts/flux_remove_white_rim.py 的 build_graph
import json
import os
import sys
import time
import urllib.parse
import urllib.request
import uuid

HOST = "http://127.0.0.1:8188"
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.dirname(SCRIPT_DIR)
INPUT = os.path.join(OUT_DIR, "晚晚追剧日记_仓鼠MOSS-B_抱爆米花耳机_seed33333.png")

FLUX = {
    "model": "flux3-image-klein-int8-convrot.safetensors",
    "clip": "qwen3vl_4b_int8_convrot.safetensors",
    "vae": "flux2-vae.safetensors",
    "steps": 16, "cfg": 1.0, "sampler": "euler", "scheduler": "simple",
}
PROMPT = (
    "Change only the pose: the same hamster now stands upright on its hind legs with both pink feet "
    "planted on the ground, holding the same red-and-white striped popcorn bucket with both front paws "
    "at belly height. Keep the exact same hamster character design, orange-gold fluffy fur, large round "
    "ears with pink inner ears, big sparkly eyes, bulging cheek pouches, white belly, black headphones "
    "around its neck, flat cute illustration style, solid sky-blue background, centered square composition "
    "and framing unchanged except for the standing pose. Do not add sunflower seeds. Do not change colors, "
    "style or character identity."
)
SEEDS = [1001, 1002]


def post_json(path, payload):
    req = urllib.request.Request(HOST + path, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def get_json(path):
    with urllib.request.urlopen(HOST + path, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def upload_image(path):
    boundary = "----pose" + uuid.uuid4().hex
    with open(path, "rb") as f:
        content = f.read()
    body = b""
    body += ("--%s\r\nContent-Disposition: form-data; name=\"image\"; filename=\"%s\"\r\n"
             "Content-Type: image/png\r\n\r\n" % (boundary, os.path.basename(path))).encode("utf-8")
    body += content
    body += ("\r\n--%s\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n"
             "--%s--\r\n" % (boundary, boundary)).encode("utf-8")
    req = urllib.request.Request(HOST + "/upload/image", data=body,
                                 headers={"Content-Type": "multipart/form-data; boundary=%s" % boundary})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))["name"]


def build_graph(image_name, seed):
    return {
        "1": {"class_type": "UNETLoader",
              "inputs": {"unet_name": FLUX["model"], "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader",
              "inputs": {"clip_name": FLUX["clip"], "type": "flux3", "device": "default"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": FLUX["vae"]}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": PROMPT}},
        "11": {"class_type": "LoadImage", "inputs": {"image": image_name, "upload": "image"}},
        "17": {"class_type": "ReferenceMultiLatent",
               "inputs": {"positive": ["4", 0], "vae": ["3", 0],
                          "resolution": "keep resolution", "images.image0": ["11", 0]}},
        "7": {"class_type": "KSampler",
              "inputs": {"model": ["1", 0], "positive": ["17", 0], "negative": ["17", 1],
                         "latent_image": ["17", 2], "seed": seed,
                         "steps": FLUX["steps"], "cfg": FLUX["cfg"],
                         "sampler_name": FLUX["sampler"], "scheduler": FLUX["scheduler"],
                         "denoise": 1.0}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["3", 0]}},
        "9": {"class_type": "SaveImage",
              "inputs": {"images": ["8", 0], "filename_prefix": "douyin_avatar_pose_edit"}},
    }


def wait_for(prompt_id, timeout=900):
    deadline = time.time() + timeout
    while time.time() < deadline:
        hist = get_json("/history/" + prompt_id)
        if prompt_id in hist:
            status = hist[prompt_id].get("status", {})
            if status.get("status_str") == "error":
                return None, json.dumps(status.get("messages", []), ensure_ascii=False)[:800]
            for node in hist[prompt_id].get("outputs", {}).values():
                if node.get("images"):
                    return node["images"][0], None
        time.sleep(2)
    return None, "timeout"


def download(info, dest):
    qs = urllib.parse.urlencode({"filename": info["filename"],
                                  "subfolder": info.get("subfolder", ""),
                                  "type": info.get("type", "output")})
    with urllib.request.urlopen(HOST + "/view?" + qs, timeout=120) as r:
        data = r.read()
    with open(dest, "wb") as f:
        f.write(data)


def write_metadata(png_path, workflow, seed, source_name):
    from PIL import Image, PngImagePlugin

    im = Image.open(png_path)
    info = PngImagePlugin.PngInfo()
    info.add_text("prompt", json.dumps(workflow, ensure_ascii=False))
    info.add_text("ai_prompt", PROMPT)
    info.add_text("ai_negative", "")
    info.add_text("ai_seed", str(seed))
    info.add_text("ai_model", FLUX["model"])
    info.add_text("ai_params", "steps=%s cfg=%s sampler=%s scheduler=%s res=keep" % (
        FLUX["steps"], FLUX["cfg"], FLUX["sampler"], FLUX["scheduler"]))
    info.add_text("ai_workflow", "flux3 reference edit (input: MOSS-B sitting seed33333)")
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


def main():
    if not os.path.exists(INPUT):
        print("输入图不存在:", INPUT)
        return 1
    image_name = upload_image(INPUT)
    print("uploaded:", image_name, flush=True)
    for seed in SEEDS:
        t0 = time.time()
        graph = build_graph(image_name, seed)
        resp = post_json("/prompt", {"prompt": graph, "client_id": "pose-edit-standing"})
        pid = resp.get("prompt_id")
        if not pid:
            print("提交失败", resp)
            return 1
        info, err = wait_for(pid)
        elapsed = time.time() - t0
        if err:
            print("seed %d 失败 %s" % (seed, err))
            return 1
        dest = os.path.join(OUT_DIR, "晚晚追剧日记_仓鼠MOSS-B站姿参考编辑_seed%d.png" % seed)
        download(info, dest)
        write_metadata(dest, graph, seed, info.get("filename", ""))
        write_circle_preview(dest)
        with open(dest.replace(".png", ".md"), "w", encoding="utf-8") as fh:
            fh.write("asset: %s\n# MOSS-B 坐姿改站姿(参考编辑) seed=%d\n\n" % (dest, seed))
            fh.write("- 输入图: %s (MOSS坐姿原图, ReferenceMultiLatent keep resolution)\n" % INPUT)
            fh.write("- 编辑模型: flux3 reference edit, steps=16 cfg=1.0, seed=%d, %.1f秒\n\n" % (seed, elapsed))
            fh.write("## 提示词\n\n%s\n\n## workflow JSON\n\n```json\n%s\n```\n" % (
                PROMPT, json.dumps(graph, ensure_ascii=False, indent=2)))
        print("seed %d OK %.1fs -> %s" % (seed, elapsed, dest), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
