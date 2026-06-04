"""
图像/雷达图像增强核心逻辑。
输入: 图像字节流 + 操作流水线配置 + 可选标注内容
输出: 增强后图像字节流 + 变换后标注内容 + 元数据
"""
import copy
import io
from typing import Any
import numpy as np
from PIL import Image
from operations import get_operation
from transform_utils import build_albumentations_transform, transform_annotation


def _decode_image(image_bytes: bytes) -> tuple[np.ndarray, str]:
    """解码图像字节为 numpy RGB 数组，并返回格式字符串 (JPEG/PNG)。"""
    pil_img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    fmt = pil_img.format or "JPEG"
    return np.array(pil_img), fmt


def _encode_image(array: np.ndarray, fmt: str) -> bytes:
    """numpy RGB 数组编码为图像字节。"""
    pil_img = Image.fromarray(array)
    buf = io.BytesIO()
    save_fmt = fmt if fmt in ("PNG", "JPEG", "TIFF") else "JPEG"
    pil_img.save(buf, format=save_fmt)
    return buf.getvalue()


def apply_pipeline(
    image_bytes: bytes,
    pipeline_cfg: list[dict],
    annotation_content: list[dict] | None = None,
    img_w: int | None = None,
    img_h: int | None = None,
) -> tuple[bytes, list[dict] | None, dict[str, Any]]:
    """
    对图像应用增强流水线。

    Returns:
        augmented_bytes: 增强后图像字节
        transformed_annotation: 变换后标注（几何变换时坐标已更新），非几何/GAN 时为原始引用
        metadata: {"new_width": int, "new_height": int, "annotation_handling": str}
                  annotation_handling 为 "transform" | "copy" | "none"
    """
    img_array, fmt = _decode_image(image_bytes)
    current_h, current_w = img_array.shape[:2]
    if img_w is None:
        img_w = current_w
    if img_h is None:
        img_h = current_h

    current_annotation = copy.deepcopy(annotation_content) if annotation_content else None
    overall_handling = "copy"   # 默认非几何

    for step in pipeline_cfg:
        op_name = step["operation"]
        op_params = step.get("params", {})
        op_def = get_operation(op_name)

        if op_name == "gan_generate":
            # GAN 操作不在此处理，由 batch 路由直接调用 gan-augmentor
            overall_handling = "none"
            continue

        handling = op_def.annotation_handling if op_def else "copy"

        # 几何变换：标注坐标随图像变换，图像由 transform_annotation 一并处理
        if handling == "transform":
            overall_handling = "transform"
            import albumentations as A
            t = build_albumentations_transform(op_name, op_params, current_w, current_h)
            if current_annotation:
                new_annotation, new_w, new_h, img_array = transform_annotation(
                    current_annotation, t, current_w, current_h, img_array
                )
                current_annotation = new_annotation
            else:
                result = A.Compose([t])(image=img_array)
                img_array = result["image"]
            current_h, current_w = img_array.shape[:2]
        else:
            # 非几何：只变换图像，标注不变
            import albumentations as A
            t = build_albumentations_transform(op_name, op_params, current_w, current_h)
            result = A.Compose([t])(image=img_array)
            img_array = result["image"]
            current_h, current_w = img_array.shape[:2]

    augmented_bytes = _encode_image(img_array, fmt)
    return augmented_bytes, current_annotation, {
        "new_width": current_w,
        "new_height": current_h,
        "annotation_handling": overall_handling,
        "format": fmt,
    }
