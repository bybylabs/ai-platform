"""
Label Studio 标注坐标变换工具。
几何增强时将 LS 标注 → Albumentations bbox → 变换后还原为 LS 格式。

LS rectanglelabels 坐标约定：
  x, y          图像左上角偏移百分比（0-100）
  width, height 框尺寸百分比（0-100）
  original_width / original_height 为标注时图像实际像素尺寸

变换后若图像尺寸变化（如 RandomResizedCrop），需用新尺寸重新计算百分比。
"""
import copy
import numpy as np
import albumentations as A


def _ls_result_to_bbox(result: dict, img_w: int, img_h: int) -> tuple[float, float, float, float]:
    """LS 单个 result 转为像素绝对坐标 (x_min, y_min, x_max, y_max)。"""
    v = result["value"]
    x_min = v["x"] / 100.0 * img_w
    y_min = v["y"] / 100.0 * img_h
    x_max = (v["x"] + v["width"]) / 100.0 * img_w
    y_max = (v["y"] + v["height"]) / 100.0 * img_h
    # 裁剪到图像边界（浮点误差保护）
    x_min = max(0.0, min(x_min, img_w))
    y_min = max(0.0, min(y_min, img_h))
    x_max = max(0.0, min(x_max, img_w))
    y_max = max(0.0, min(y_max, img_h))
    return x_min, y_min, x_max, y_max


def _bbox_to_ls_value(x_min: float, y_min: float, x_max: float, y_max: float,
                      new_w: int, new_h: int, original_value: dict) -> dict:
    """像素绝对坐标还原为 LS value 字段（百分比）。"""
    v = copy.deepcopy(original_value)
    v["x"] = x_min / new_w * 100.0
    v["y"] = y_min / new_h * 100.0
    v["width"] = (x_max - x_min) / new_w * 100.0
    v["height"] = (y_max - y_min) / new_h * 100.0
    # rotation 在几何变换后设为 0（Albumentations 直接处理旋转）
    v["rotation"] = 0
    return v


def transform_annotation(
    annotation_content: list[dict],
    transform: A.BasicTransform,
    img_w: int,
    img_h: int,
    image_array: np.ndarray,
) -> tuple[list[dict], int, int, np.ndarray]:
    """
    对 LS 标注坐标应用 Albumentations 几何变换，同时对图像应用相同变换。
    返回 (变换后的 annotation_content, 新图像宽, 新图像高, 变换后图像 ndarray)。
    仅处理 rectanglelabels 类型；其余类型直接保留。
    """
    rect_results = [r for r in annotation_content if r.get("type") == "rectanglelabels"]
    other_results = [r for r in annotation_content if r.get("type") != "rectanglelabels"]

    if not rect_results:
        # 无矩形框标注，直接对图像应用变换
        result = transform(image=image_array)
        new_h, new_w = result["image"].shape[:2]
        return annotation_content, new_w, new_h, result["image"]

    # 构建 bboxes 列表（PASCAL_VOC 格式 + 分类标签占位）
    bboxes = []
    labels = []
    for r in rect_results:
        x_min, y_min, x_max, y_max = _ls_result_to_bbox(r, img_w, img_h)
        # 过滤面积为 0 的无效框
        if x_max > x_min and y_max > y_min:
            bboxes.append((x_min, y_min, x_max, y_max))
            labels.append(r["value"].get("rectanglelabels", ["unknown"]))

    # 用 bbox_params 包装 transform，保证 bboxes 随图像一起变换
    composed = A.Compose(
        [transform],
        bbox_params=A.BboxParams(
            format="pascal_voc",
            label_fields=["class_labels"],
            min_area=1.0,
            min_visibility=0.1,
        ),
    )
    transformed = composed(image=image_array, bboxes=bboxes, class_labels=labels)
    new_h, new_w = transformed["image"].shape[:2]
    new_bboxes = transformed["bboxes"]
    new_labels = transformed["class_labels"]

    # 还原为 LS 格式
    new_rect_results = []
    for i, (bbox, label) in enumerate(zip(new_bboxes, new_labels)):
        x_min, y_min, x_max, y_max = bbox
        original_r = rect_results[i] if i < len(rect_results) else rect_results[-1]
        new_r = copy.deepcopy(original_r)
        new_r["value"] = _bbox_to_ls_value(x_min, y_min, x_max, y_max, new_w, new_h, original_r["value"])
        new_r["original_width"] = new_w
        new_r["original_height"] = new_h
        # 更新 labels
        if label:
            new_r["value"]["rectanglelabels"] = label if isinstance(label, list) else [label]
        new_rect_results.append(new_r)

    return new_rect_results + other_results, new_w, new_h, transformed["image"]


def build_albumentations_transform(
    operation_name: str, params: dict,
    img_w: int | None = None, img_h: int | None = None,
) -> A.BasicTransform:
    """根据操作名称和参数构建 Albumentations 变换对象。img_w/img_h 供 random_resized_crop 等需要尺寸的操作使用。"""
    p = params or {}

    transforms_map = {
        "horizontal_flip": lambda: A.HorizontalFlip(p=1.0),
        "vertical_flip": lambda: A.VerticalFlip(p=1.0),
        "rotate": lambda: A.Rotate(
            limit=p.get("limit", 45),
            border_mode=0,
            p=1.0,
        ),
        "affine": lambda: A.Affine(
            scale=(p.get("scale_min", 0.8), p.get("scale_max", 1.2)),
            translate_percent=(-p.get("translate_percent", 0.1), p.get("translate_percent", 0.1)),
            shear=(-p.get("shear", 10), p.get("shear", 10)),
            p=1.0,
        ),
        "perspective": lambda: A.Perspective(
            scale=(0.01, p.get("scale", 0.05)),
            p=1.0,
        ),
        "random_resized_crop": lambda: A.RandomResizedCrop(
            height=img_h or 640,
            width=img_w or 640,
            scale=(p.get("scale_min", 0.6), p.get("scale_max", 1.0)),
            p=1.0,
        ),
        "brightness_contrast": lambda: A.RandomBrightnessContrast(
            brightness_limit=p.get("brightness_limit", 0.2),
            contrast_limit=p.get("contrast_limit", 0.2),
            p=1.0,
        ),
        "hue_saturation_value": lambda: A.HueSaturationValue(
            hue_shift_limit=p.get("hue_shift_limit", 20),
            sat_shift_limit=p.get("sat_shift_limit", 30),
            val_shift_limit=p.get("val_shift_limit", 20),
            p=1.0,
        ),
        "rgb_shift": lambda: A.RGBShift(
            r_shift_limit=p.get("r_shift_limit", 20),
            g_shift_limit=p.get("g_shift_limit", 20),
            b_shift_limit=p.get("b_shift_limit", 20),
            p=1.0,
        ),
        "clahe": lambda: A.CLAHE(
            clip_limit=p.get("clip_limit", 4.0),
            tile_grid_size=(p.get("tile_grid_size", 8), p.get("tile_grid_size", 8)),
            p=1.0,
        ),
        "random_gamma": lambda: A.RandomGamma(
            gamma_limit=(p.get("gamma_min", 80), p.get("gamma_max", 120)),
            p=1.0,
        ),
        "gaussian_noise": lambda: A.GaussNoise(
            var_limit=(p.get("var_limit_min", 10.0), p.get("var_limit_max", 50.0)),
            p=1.0,
        ),
        "iso_noise": lambda: A.ISONoise(
            color_shift=(0.01, p.get("color_shift", 0.05)),
            intensity=(0.1, p.get("intensity", 0.5)),
            p=1.0,
        ),
        "multiplicative_noise": lambda: A.MultiplicativeNoise(
            multiplier=(p.get("multiplier_min", 0.9), p.get("multiplier_max", 1.1)),
            p=1.0,
        ),
        "gaussian_blur": lambda: A.GaussianBlur(
            blur_limit=(3, p.get("blur_limit", 7)),
            p=1.0,
        ),
        "motion_blur": lambda: A.MotionBlur(
            blur_limit=p.get("blur_limit", 7),
            p=1.0,
        ),
        "median_blur": lambda: A.MedianBlur(
            blur_limit=p.get("blur_limit", 5),
            p=1.0,
        ),
        "jpeg_compression": lambda: A.ImageCompression(
            quality_lower=p.get("quality_lower", 50),
            quality_upper=p.get("quality_upper", 80),
            p=1.0,
        ),
    }

    builder = transforms_map.get(operation_name)
    if builder is None:
        raise ValueError(f"未知的增强操作: {operation_name}")
    return builder()


def build_replay_compose(pipeline_cfg: list[dict]) -> A.ReplayCompose:
    """
    将 pipeline 配置构建为 A.ReplayCompose，用于视频逐帧一致增强。
    跳过 GAN 操作（由上层处理）。
    """
    transforms = []
    for step in pipeline_cfg:
        op_name = step["operation"]
        op_params = step.get("params", {})
        if op_name == "gan_generate":
            continue
        t = build_albumentations_transform(op_name, op_params)
        transforms.append(t)
    return A.ReplayCompose(transforms)
