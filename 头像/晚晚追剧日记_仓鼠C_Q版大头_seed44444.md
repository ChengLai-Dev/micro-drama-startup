asset: D:\Code\opencode-workspace\短剧创业\头像\晚晚追剧日记_仓鼠C_Q版大头_seed44444.png
# 晚晚追剧日记 仓鼠特征版 C_Q版大头 seed=44444

- 模型: flux3 (flux3-image-klein-int8-convrot.safetensors), steps=16 cfg=1.0
- 耗时: 58.7秒

## 提示词

Adorable super-deformed chibi sticker illustration of a golden hamster with an enormous round head and a tiny round body, unmistakably a golden hamster: perfectly round small ears on top sides of a huge round head (round ears, NOT pointed cat ears), two enormous bulging cheek pouches on both sides of the face stuffed full, short snout with a small pink nose, long thin white whiskers, tiny pink front paws, plump spherical chubby body with no visible neck, tiny tail hidden, two front paws holding a giant sunflower seed against its chest, one tiny buck tooth peeking out, happy squinting smile, solid soft mint-green background, head fills 75 percent of the frame. Safe margins for circular cropping. No text, no watermark, no pointed ears.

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
    "class_type": "ModelSamplingFlux",
    "inputs": {
      "model": [
        "1",
        0
      ],
      "max_shift": 2.772588722239781,
      "base_shift": 2.772588722239781,
      "width": 1024,
      "height": 1024
    }
  },
  "3": {
    "class_type": "CLIPLoader",
    "inputs": {
      "clip_name": "qwen3vl_4b_int8_convrot.safetensors",
      "type": "flux3",
      "device": "default"
    }
  },
  "4": {
    "class_type": "CLIPTextEncode",
    "inputs": {
      "text": "Adorable super-deformed chibi sticker illustration of a golden hamster with an enormous round head and a tiny round body, unmistakably a golden hamster: perfectly round small ears on top sides of a huge round head (round ears, NOT pointed cat ears), two enormous bulging cheek pouches on both sides of the face stuffed full, short snout with a small pink nose, long thin white whiskers, tiny pink front paws, plump spherical chubby body with no visible neck, tiny tail hidden, two front paws holding a giant sunflower seed against its chest, one tiny buck tooth peeking out, happy squinting smile, solid soft mint-green background, head fills 75 percent of the frame. Safe margins for circular cropping. No text, no watermark, no pointed ears.",
      "clip": [
        "3",
        0
      ]
    }
  },
  "5": {
    "class_type": "CLIPTextEncode",
    "inputs": {
      "text": "",
      "clip": [
        "3",
        0
      ]
    }
  },
  "6": {
    "class_type": "EmptyFlux2LatentImage",
    "inputs": {
      "width": 1024,
      "height": 1024,
      "batch_size": 1
    }
  },
  "7": {
    "class_type": "KSampler",
    "inputs": {
      "model": [
        "2",
        0
      ],
      "seed": 44444,
      "steps": 16,
      "cfg": 1.0,
      "sampler_name": "euler",
      "scheduler": "simple",
      "positive": [
        "4",
        0
      ],
      "negative": [
        "5",
        0
      ],
      "latent_image": [
        "6",
        0
      ],
      "denoise": 1.0
    }
  },
  "8": {
    "class_type": "VAELoader",
    "inputs": {
      "vae_name": "flux2-vae.safetensors"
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
      "filename_prefix": "douyin_avatar_hamster_v4"
    }
  }
}
```
