asset: D:\Code\opencode-workspace\短剧创业\头像\晚晚追剧日记_仓鼠MOSS-B_抱爆米花耳机_seed33333.png
# 晚晚追剧日记 仓鼠MOSS版 B_抱爆米花耳机 seed=33333

- 模型: moss (moss_image_sft_int8_convrot.safetensors), steps=25 cfg=2.5 sampler=er_sde scheduler=simple SLG=22
- 负向: nsfw, worst quality, bad anatomy, watermark, jpeg artifact
- 耗时: 127.0秒

## 提示词

Cute chibi flat illustration avatar of a golden hamster, unmistakably a golden hamster: perfectly round small ears on top sides of a huge round head (round ears, NOT pointed cat ears), two enormous bulging cheek pouches on both sides of the face stuffed full, short snout with a small pink nose, long thin white whiskers, tiny pink front paws, plump spherical chubby body with no visible neck, tiny tail hidden, adorable cute chibi mascot illustration, big sparkly eyes, happy cheerful tiny smile, sitting on a small round cushion facing the viewer, hugging a red-and-white striped popcorn bucket against its belly, small headphones resting around its neck below the chin so the round ears stay fully visible, solid soft sky-blue background, centered, hamster fills most of the frame. Safe margins for circular cropping. No text, no watermark, no pointed ears.

## workflow JSON

```json
{
  "1": {
    "class_type": "UNETLoader",
    "inputs": {
      "unet_name": "moss_image_sft_int8_convrot.safetensors",
      "weight_dtype": "default"
    }
  },
  "2": {
    "class_type": "CLIPLoader",
    "inputs": {
      "clip_name": "qwen3.5_9b_w4a8_gptq.safetensors",
      "type": "moss_image",
      "device": "default"
    }
  },
  "3": {
    "class_type": "CLIPTextEncode",
    "inputs": {
      "text": "Cute chibi flat illustration avatar of a golden hamster, unmistakably a golden hamster: perfectly round small ears on top sides of a huge round head (round ears, NOT pointed cat ears), two enormous bulging cheek pouches on both sides of the face stuffed full, short snout with a small pink nose, long thin white whiskers, tiny pink front paws, plump spherical chubby body with no visible neck, tiny tail hidden, adorable cute chibi mascot illustration, big sparkly eyes, happy cheerful tiny smile, sitting on a small round cushion facing the viewer, hugging a red-and-white striped popcorn bucket against its belly, small headphones resting around its neck below the chin so the round ears stay fully visible, solid soft sky-blue background, centered, hamster fills most of the frame. Safe margins for circular cropping. No text, no watermark, no pointed ears.",
      "clip": [
        "2",
        0
      ]
    }
  },
  "4": {
    "class_type": "CLIPTextEncode",
    "inputs": {
      "text": "nsfw, worst quality, bad anatomy, watermark, jpeg artifact",
      "clip": [
        "2",
        0
      ]
    }
  },
  "5": {
    "class_type": "EmptyFlux2LatentImage",
    "inputs": {
      "width": 1024,
      "height": 1024,
      "batch_size": 1
    }
  },
  "6": {
    "class_type": "SkipLayerGuidanceDiTSimple",
    "inputs": {
      "model": [
        "1",
        0
      ],
      "double_layers": "",
      "single_layers": "22",
      "start_percent": 0.0,
      "end_percent": 0.5
    }
  },
  "7": {
    "class_type": "KSampler",
    "inputs": {
      "model": [
        "6",
        0
      ],
      "seed": 33333,
      "steps": 25,
      "cfg": 2.5,
      "sampler_name": "er_sde",
      "scheduler": "simple",
      "positive": [
        "3",
        0
      ],
      "negative": [
        "4",
        0
      ],
      "latent_image": [
        "5",
        0
      ],
      "denoise": 1.0
    }
  },
  "8": {
    "class_type": "VAELoader",
    "inputs": {
      "vae_name": "flux2-vae_small.safetensors"
    }
  },
  "9": {
    "class_type": "VAEDecode",
    "inputs": {
      "samples": [
        "7",
        0
      ],
      "vae": [
        "8",
        0
      ]
    }
  },
  "10": {
    "class_type": "SaveImage",
    "inputs": {
      "images": [
        "9",
        0
      ],
      "filename_prefix": "douyin_avatar_hamster_moss"
    }
  }
}
```
