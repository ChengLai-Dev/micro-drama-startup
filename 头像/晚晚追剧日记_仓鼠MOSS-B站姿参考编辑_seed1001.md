asset: D:\Code\opencode-workspace\短剧创业\头像\晚晚追剧日记_仓鼠MOSS-B站姿参考编辑_seed1001.png
# MOSS-B 坐姿改站姿(参考编辑) seed=1001

- 输入图: D:\Code\opencode-workspace\短剧创业\头像\晚晚追剧日记_仓鼠MOSS-B_抱爆米花耳机_seed33333.png (MOSS坐姿原图, ReferenceMultiLatent keep resolution)
- 编辑模型: flux3 reference edit, steps=16 cfg=1.0, seed=1001, 90.1秒

## 提示词

Change only the pose: the same hamster now stands upright on its hind legs with both pink feet planted on the ground, holding the same red-and-white striped popcorn bucket with both front paws at belly height. Keep the exact same hamster character design, orange-gold fluffy fur, large round ears with pink inner ears, big sparkly eyes, bulging cheek pouches, white belly, black headphones around its neck, flat cute illustration style, solid sky-blue background, centered square composition and framing unchanged except for the standing pose. Do not add sunflower seeds. Do not change colors, style or character identity.

## workflow JSON

```json
{
  "1": {
    "class_type": "UNETLoader",
    "inputs": {
      "unet_name": "flux3-image-klein-int8-convrot.safetensors",
      "weight_dtype": "default"
    }
  },
  "2": {
    "class_type": "CLIPLoader",
    "inputs": {
      "clip_name": "qwen3vl_4b_int8_convrot.safetensors",
      "type": "flux3",
      "device": "default"
    }
  },
  "3": {
    "class_type": "VAELoader",
    "inputs": {
      "vae_name": "flux2-vae.safetensors"
    }
  },
  "4": {
    "class_type": "CLIPTextEncode",
    "inputs": {
      "clip": [
        "2",
        0
      ],
      "text": "Change only the pose: the same hamster now stands upright on its hind legs with both pink feet planted on the ground, holding the same red-and-white striped popcorn bucket with both front paws at belly height. Keep the exact same hamster character design, orange-gold fluffy fur, large round ears with pink inner ears, big sparkly eyes, bulging cheek pouches, white belly, black headphones around its neck, flat cute illustration style, solid sky-blue background, centered square composition and framing unchanged except for the standing pose. Do not add sunflower seeds. Do not change colors, style or character identity."
    }
  },
  "11": {
    "class_type": "LoadImage",
    "inputs": {
      "image": "晚晚追剧日记_仓鼠MOSS-B_抱爆米花耳机_seed33333.png",
      "upload": "image"
    }
  },
  "17": {
    "class_type": "ReferenceMultiLatent",
    "inputs": {
      "positive": [
        "4",
        0
      ],
      "vae": [
        "3",
        0
      ],
      "resolution": "keep resolution",
      "images.image0": [
        "11",
        0
      ]
    }
  },
  "7": {
    "class_type": "KSampler",
    "inputs": {
      "model": [
        "1",
        0
      ],
      "positive": [
        "17",
        0
      ],
      "negative": [
        "17",
        1
      ],
      "latent_image": [
        "17",
        2
      ],
      "seed": 1001,
      "steps": 16,
      "cfg": 1.0,
      "sampler_name": "euler",
      "scheduler": "simple",
      "denoise": 1.0
    }
  },
  "8": {
    "class_type": "VAEDecode",
    "inputs": {
      "samples": [
        "7",
        0
      ],
      "vae": [
        "3",
        0
      ]
    }
  },
  "9": {
    "class_type": "SaveImage",
    "inputs": {
      "images": [
        "8",
        0
      ],
      "filename_prefix": "douyin_avatar_pose_edit"
    }
  }
}
```
