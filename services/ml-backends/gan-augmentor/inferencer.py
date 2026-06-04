"""
GAN 增强推理器。
- 若对应风格权重存在：加载 CycleGAN 生成器推理。
- 若权重不存在：降级为 PIL 色彩变换（演示流程用）。
生成时加微小噪声，使同一输入可产生略有差异的多张输出。
"""
import logging
from io import BytesIO
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

from generator import ResnetGenerator, load_generator

logger = logging.getLogger(__name__)

WEIGHTS_DIR = Path("weights")
AVAILABLE_STYLES = ["day2night", "clear2rain", "clear2fog"]

# 已加载的生成器缓存 {style: ResnetGenerator | None}
_generators: dict[str, ResnetGenerator | None] = {}


def _load_style(style: str) -> ResnetGenerator | None:
    weights_path = WEIGHTS_DIR / style / "G_AB.pth"
    if weights_path.exists():
        try:
            gen = load_generator(str(weights_path))
            logger.info("加载 CycleGAN 权重: %s", weights_path)
            return gen
        except Exception as e:
            logger.warning("权重加载失败 style=%s: %s，将使用降级模式", style, e)
    else:
        logger.info("权重不存在 %s，使用 PIL 降级模式", weights_path)
    return None


def get_generator(style: str) -> ResnetGenerator | None:
    if style not in _generators:
        _generators[style] = _load_style(style)
    return _generators[style]


def _cyclegan_generate(gen: ResnetGenerator, img_arr: np.ndarray, noise_std: float = 0.05) -> np.ndarray:
    """CycleGAN 推理，加噪声扰动实现一输入多输出。"""
    import torch

    # 加噪声
    noisy = img_arr.astype(np.float32) + np.random.normal(0, noise_std * 255, img_arr.shape).astype(np.float32)
    noisy = np.clip(noisy, 0, 255).astype(np.uint8)

    # 预处理：normalize to [-1, 1]
    tensor = torch.from_numpy(noisy).permute(2, 0, 1).unsqueeze(0).float() / 127.5 - 1.0

    with torch.no_grad():
        out = gen(tensor)

    # 后处理：[-1, 1] → [0, 255]
    out_arr = ((out.squeeze(0).permute(1, 2, 0).numpy() + 1.0) * 127.5).clip(0, 255).astype(np.uint8)
    return out_arr


def _pil_fallback(img_arr: np.ndarray, style: str, noise_std: float = 0.05) -> np.ndarray:
    """无权重时的 PIL 降级：通过色彩变换模拟风格迁移（仅演示流程）。"""
    # 加噪声扰动
    noisy = img_arr.astype(np.float32) + np.random.normal(0, noise_std * 255, img_arr.shape)
    noisy = np.clip(noisy, 0, 255).astype(np.uint8)
    img = Image.fromarray(noisy)

    if style == "day2night":
        img = ImageEnhance.Brightness(img).enhance(0.45)
        img = ImageEnhance.Color(img).enhance(0.25)
        img = ImageEnhance.Contrast(img).enhance(1.2)
    elif style == "clear2rain":
        img = ImageEnhance.Contrast(img).enhance(0.65)
        img = ImageEnhance.Brightness(img).enhance(0.85)
        img = img.filter(ImageFilter.GaussianBlur(radius=0.6))
    elif style == "clear2fog":
        img = ImageEnhance.Brightness(img).enhance(1.35)
        img = ImageEnhance.Contrast(img).enhance(0.45)
        img = ImageEnhance.Color(img).enhance(0.5)

    return np.array(img)


def generate_one(img_arr: np.ndarray, style: str) -> np.ndarray:
    """生成一张增强图像（CycleGAN 或 PIL 降级）。"""
    gen = get_generator(style)
    if gen is not None:
        return _cyclegan_generate(gen, img_arr)
    return _pil_fallback(img_arr, style)


def image_to_bytes(img_arr: np.ndarray) -> bytes:
    """numpy RGB 数组 → JPEG bytes。"""
    buf = BytesIO()
    Image.fromarray(img_arr).save(buf, format="JPEG", quality=90)
    return buf.getvalue()
