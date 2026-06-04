"""
增强操作注册表。
每个操作声明支持的模态、标注处理方式和 Albumentations 映射。
annotation_handling:
  transform - 几何变换，自动同步变换标注坐标
  copy      - 非几何增强，直接继承原始标注
  none      - GAN 生成，不继承标注，需重新标注
"""
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ParamDef:
    type: str                        # float | int | select | bool
    default: Any
    range: list | None = None        # 数值类型的合法范围 [min, max]
    options: list | None = None      # select 类型的可选项


@dataclass
class AugOperation:
    name: str
    display_name: str
    modality: list[str]
    category: str                    # geometric | color | noise | blur | generative
    annotation_handling: str         # transform | copy | none
    params_schema: dict[str, ParamDef]
    albumentations_class: str | None = None   # Albumentations 类名


_REGISTRY: list[AugOperation] = [
    # ── 几何变换（标注坐标自动变换）──────────────────────────────────────
    # 注意：所有几何变换操作均不支持 video 模态。
    # 原因：LS videorectangle 标注是多帧时间序列 bbox，坐标变换无法自动同步，
    # 强行增强会产生坐标错位的脏数据。视频仅支持颜色/噪声/模糊增强。
    AugOperation(
        name="horizontal_flip",
        display_name="水平翻转",
        modality=["image", "radar"],
        category="geometric",
        annotation_handling="transform",
        params_schema={},
        albumentations_class="HorizontalFlip",
    ),
    AugOperation(
        name="vertical_flip",
        display_name="垂直翻转",
        modality=["image", "radar"],
        category="geometric",
        annotation_handling="transform",
        params_schema={},
        albumentations_class="VerticalFlip",
    ),
    AugOperation(
        name="rotate",
        display_name="随机旋转",
        modality=["image", "radar"],
        category="geometric",
        annotation_handling="transform",
        params_schema={
            "limit": ParamDef(type="int", default=45, range=[1, 180]),
        },
        albumentations_class="Rotate",
    ),
    AugOperation(
        name="affine",
        display_name="仿射变换（平移/缩放/错切）",
        modality=["image", "radar"],
        category="geometric",
        annotation_handling="transform",
        params_schema={
            "scale_min": ParamDef(type="float", default=0.8, range=[0.5, 1.0]),
            "scale_max": ParamDef(type="float", default=1.2, range=[1.0, 2.0]),
            "translate_percent": ParamDef(type="float", default=0.1, range=[0.0, 0.3]),
            "shear": ParamDef(type="int", default=10, range=[0, 30]),
        },
        albumentations_class="Affine",
    ),
    AugOperation(
        name="perspective",
        display_name="透视变换",
        modality=["image", "radar"],
        category="geometric",
        annotation_handling="transform",
        params_schema={
            "scale": ParamDef(type="float", default=0.05, range=[0.01, 0.2]),
        },
        albumentations_class="Perspective",
    ),
    AugOperation(
        name="random_resized_crop",
        display_name="随机裁剪缩放",
        modality=["image", "radar"],
        category="geometric",
        annotation_handling="transform",
        params_schema={
            "scale_min": ParamDef(type="float", default=0.6, range=[0.3, 0.9]),
            "scale_max": ParamDef(type="float", default=1.0, range=[0.5, 1.0]),
        },
        albumentations_class="RandomResizedCrop",
    ),
    # ── 颜色增强（直接继承标注）────────────────────────────────────────
    AugOperation(
        name="brightness_contrast",
        display_name="亮度/对比度",
        modality=["image", "video", "radar"],
        category="color",
        annotation_handling="copy",
        params_schema={
            "brightness_limit": ParamDef(type="float", default=0.2, range=[0.0, 1.0]),
            "contrast_limit": ParamDef(type="float", default=0.2, range=[0.0, 1.0]),
        },
        albumentations_class="RandomBrightnessContrast",
    ),
    AugOperation(
        name="hue_saturation_value",
        display_name="色相/饱和度/明度",
        modality=["image", "video"],
        category="color",
        annotation_handling="copy",
        params_schema={
            "hue_shift_limit": ParamDef(type="int", default=20, range=[0, 180]),
            "sat_shift_limit": ParamDef(type="int", default=30, range=[0, 100]),
            "val_shift_limit": ParamDef(type="int", default=20, range=[0, 100]),
        },
        albumentations_class="HueSaturationValue",
    ),
    AugOperation(
        name="rgb_shift",
        display_name="RGB 通道偏移",
        modality=["image", "video"],
        category="color",
        annotation_handling="copy",
        params_schema={
            "r_shift_limit": ParamDef(type="int", default=20, range=[0, 100]),
            "g_shift_limit": ParamDef(type="int", default=20, range=[0, 100]),
            "b_shift_limit": ParamDef(type="int", default=20, range=[0, 100]),
        },
        albumentations_class="RGBShift",
    ),
    AugOperation(
        name="clahe",
        display_name="自适应直方图均衡化（CLAHE）",
        modality=["image", "radar"],
        category="color",
        annotation_handling="copy",
        params_schema={
            "clip_limit": ParamDef(type="float", default=4.0, range=[1.0, 16.0]),
            "tile_grid_size": ParamDef(type="int", default=8, range=[4, 16]),
        },
        albumentations_class="CLAHE",
    ),
    AugOperation(
        name="random_gamma",
        display_name="随机 Gamma 校正",
        modality=["image", "radar"],
        category="color",
        annotation_handling="copy",
        params_schema={
            "gamma_min": ParamDef(type="int", default=80, range=[40, 100]),
            "gamma_max": ParamDef(type="int", default=120, range=[100, 200]),
        },
        albumentations_class="RandomGamma",
    ),
    # ── 噪声增强（直接继承标注）────────────────────────────────────────
    AugOperation(
        name="gaussian_noise",
        display_name="高斯噪声",
        modality=["image", "video", "radar"],
        category="noise",
        annotation_handling="copy",
        params_schema={
            "var_limit_min": ParamDef(type="float", default=10.0, range=[1.0, 50.0]),
            "var_limit_max": ParamDef(type="float", default=50.0, range=[10.0, 200.0]),
        },
        albumentations_class="GaussNoise",
    ),
    AugOperation(
        name="iso_noise",
        display_name="ISO 噪声（色彩噪声）",
        modality=["image", "video"],
        category="noise",
        annotation_handling="copy",
        params_schema={
            "color_shift": ParamDef(type="float", default=0.05, range=[0.01, 0.3]),
            "intensity": ParamDef(type="float", default=0.5, range=[0.1, 1.0]),
        },
        albumentations_class="ISONoise",
    ),
    AugOperation(
        name="multiplicative_noise",
        display_name="乘性噪声",
        modality=["image", "radar"],
        category="noise",
        annotation_handling="copy",
        params_schema={
            "multiplier_min": ParamDef(type="float", default=0.9, range=[0.5, 1.0]),
            "multiplier_max": ParamDef(type="float", default=1.1, range=[1.0, 2.0]),
        },
        albumentations_class="MultiplicativeNoise",
    ),
    # ── 模糊增强（直接继承标注）────────────────────────────────────────
    AugOperation(
        name="gaussian_blur",
        display_name="高斯模糊",
        modality=["image", "video", "radar"],
        category="blur",
        annotation_handling="copy",
        params_schema={
            "blur_limit": ParamDef(type="int", default=7, range=[3, 21]),
        },
        albumentations_class="GaussianBlur",
    ),
    AugOperation(
        name="motion_blur",
        display_name="运动模糊",
        modality=["image", "video"],
        category="blur",
        annotation_handling="copy",
        params_schema={
            "blur_limit": ParamDef(type="int", default=7, range=[3, 21]),
        },
        albumentations_class="MotionBlur",
    ),
    AugOperation(
        name="median_blur",
        display_name="中值模糊",
        modality=["image", "radar"],
        category="blur",
        annotation_handling="copy",
        params_schema={
            "blur_limit": ParamDef(type="int", default=5, range=[3, 11]),
        },
        albumentations_class="MedianBlur",
    ),
    AugOperation(
        name="jpeg_compression",
        display_name="JPEG 压缩失真",
        modality=["image"],
        category="blur",
        annotation_handling="copy",
        params_schema={
            "quality_lower": ParamDef(type="int", default=50, range=[10, 90]),
            "quality_upper": ParamDef(type="int", default=80, range=[50, 99]),
        },
        albumentations_class="ImageCompression",
    ),
    # ── GAN 生成增强（不继承标注）────────────────────────────────────────
    AugOperation(
        name="gan_generate",
        display_name="GAN 生成增强（场景迁移）",
        modality=["image", "radar"],
        category="generative",
        annotation_handling="none",
        params_schema={
            "style": ParamDef(
                type="select",
                default="day2night",
                options=["day2night", "clear2rain", "clear2fog"],
            ),
            "generate_count": ParamDef(type="int", default=5, range=[1, 20]),
        },
        albumentations_class=None,
    ),
]

# 按 name 索引
OPERATIONS_BY_NAME: dict[str, AugOperation] = {op.name: op for op in _REGISTRY}


def get_operations(modality: str | None = None) -> list[AugOperation]:
    if modality is None:
        return _REGISTRY
    return [op for op in _REGISTRY if modality in op.modality]


def get_operation(name: str) -> AugOperation | None:
    return OPERATIONS_BY_NAME.get(name)


def operation_to_dict(op: AugOperation) -> dict:
    return {
        "name": op.name,
        "display_name": op.display_name,
        "modality": op.modality,
        "category": op.category,
        "annotation_handling": op.annotation_handling,
        "params_schema": {
            k: {
                "type": v.type,
                "default": v.default,
                **({"range": v.range} if v.range is not None else {}),
                **({"options": v.options} if v.options is not None else {}),
            }
            for k, v in op.params_schema.items()
        },
    }
