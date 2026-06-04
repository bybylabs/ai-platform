"""
COCO / YOLO 格式数据集导出。
从 PostgreSQL 读取样本+标注，下载图像文件，打包 ZIP 上传 MinIO。
LS annotation content 格式 → COCO/YOLO 坐标转换在此完成。
"""
import io
import json
import zipfile
import asyncio
import logging
from pathlib import Path
from datetime import datetime, timezone
from typing import Any

import storage

logger = logging.getLogger(__name__)


# ── LS bbox → COCO/YOLO 坐标转换 ──────────────────────────────────────────

def _ls_to_yolo(x_pct: float, y_pct: float, w_pct: float, h_pct: float) -> tuple[float, float, float, float]:
    """LS 百分比坐标 → YOLO 归一化 [cx, cy, w, h]（0-1）。"""
    cx = (x_pct + w_pct / 2) / 100.0
    cy = (y_pct + h_pct / 2) / 100.0
    w = w_pct / 100.0
    h = h_pct / 100.0
    return cx, cy, w, h


def _ls_to_coco_bbox(x_pct: float, y_pct: float, w_pct: float, h_pct: float,
                     img_w: int, img_h: int) -> tuple[float, float, float, float]:
    """LS 百分比坐标 → COCO [x, y, w, h] 像素。"""
    x = x_pct / 100.0 * img_w
    y = y_pct / 100.0 * img_h
    w = w_pct / 100.0 * img_w
    h = h_pct / 100.0 * img_h
    return x, y, w, h


def _parse_ls_bboxes(content: list[dict]) -> list[dict]:
    """从 LS annotation content 提取矩形框列表。返回 [{label, x, y, w, h}]（百分比）。"""
    bboxes = []
    for result in content:
        if result.get("type") != "rectanglelabels":
            continue
        v = result.get("value", {})
        labels = v.get("rectanglelabels", [])
        if not labels:
            continue
        bboxes.append({
            "label": labels[0],
            "x": v.get("x", 0),
            "y": v.get("y", 0),
            "w": v.get("width", 0),
            "h": v.get("height", 0),
        })
    return bboxes


# ── YOLO 导出 ──────────────────────────────────────────────────────────────

def _build_yolo_zip(
    items: list[dict],
    class_names: list[str],
) -> bytes:
    """
    构建 YOLO 格式 ZIP。
    每个 item: {split, filename, image_bytes, annotation_content, width, height}
    """
    class_idx = {name: i for i, name in enumerate(class_names)}
    buf = io.BytesIO()

    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        # data.yaml
        splits_present = sorted({item["split"] for item in items})
        yaml_lines = []
        for sp in splits_present:
            yaml_lines.append(f"{sp}: ../images/{sp}")
        yaml_lines.append(f"nc: {len(class_names)}")
        yaml_lines.append(f"names: {class_names}")
        zf.writestr("data.yaml", "\n".join(yaml_lines))

        for item in items:
            split = item["split"]
            stem = Path(item["filename"]).stem
            img_bytes = item.get("image_bytes")
            content = item.get("annotation_content") or []
            img_w = item.get("width") or 640
            img_h = item.get("height") or 640

            # 图像文件
            if img_bytes:
                ext = Path(item["filename"]).suffix or ".jpg"
                zf.writestr(f"images/{split}/{stem}{ext}", img_bytes)

            # 标注文件
            bboxes = _parse_ls_bboxes(content)
            label_lines = []
            for bb in bboxes:
                cls_id = class_idx.get(bb["label"])
                if cls_id is None:
                    continue
                cx, cy, w, h = _ls_to_yolo(bb["x"], bb["y"], bb["w"], bb["h"])
                label_lines.append(f"{cls_id} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}")
            zf.writestr(f"labels/{split}/{stem}.txt", "\n".join(label_lines))

    return buf.getvalue()


# ── COCO 导出 ─────────────────────────────────────────────────────────────

def _build_coco_zip(
    items: list[dict],
    class_names: list[str],
    splits_include: list[str],
) -> bytes:
    """
    构建 COCO 格式 ZIP。
    每个 item: {split, filename, image_bytes, annotation_content, width, height}
    """
    class_categories = [{"id": i + 1, "name": n, "supercategory": "object"}
                        for i, n in enumerate(class_names)]
    class_idx = {name: i + 1 for i, name in enumerate(class_names)}

    # 按 split 分组
    split_items: dict[str, list] = {sp: [] for sp in splits_include}
    for item in items:
        sp = item["split"]
        if sp in split_items:
            split_items[sp].append(item)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for sp, sp_items in split_items.items():
            coco_images = []
            coco_annotations = []
            ann_id = 1

            for img_id, item in enumerate(sp_items, start=1):
                stem = Path(item["filename"]).stem
                img_w = item.get("width") or 640
                img_h = item.get("height") or 640
                ext = Path(item["filename"]).suffix or ".jpg"
                file_name = f"images/{sp}/{stem}{ext}"

                coco_images.append({
                    "id": img_id,
                    "file_name": file_name,
                    "width": img_w,
                    "height": img_h,
                })

                img_bytes = item.get("image_bytes")
                if img_bytes:
                    zf.writestr(file_name, img_bytes)

                content = item.get("annotation_content") or []
                for bb in _parse_ls_bboxes(content):
                    cls_id = class_idx.get(bb["label"])
                    if cls_id is None:
                        continue
                    x, y, w, h = _ls_to_coco_bbox(bb["x"], bb["y"], bb["w"], bb["h"], img_w, img_h)
                    coco_annotations.append({
                        "id": ann_id,
                        "image_id": img_id,
                        "category_id": cls_id,
                        "bbox": [round(x, 2), round(y, 2), round(w, 2), round(h, 2)],
                        "area": round(w * h, 2),
                        "iscrowd": 0,
                    })
                    ann_id += 1

            coco_json = {
                "images": coco_images,
                "annotations": coco_annotations,
                "categories": class_categories,
            }
            zf.writestr(f"annotations/instances_{sp}.json", json.dumps(coco_json, ensure_ascii=False))

    return buf.getvalue()


# ── 主入口（同步，供 asyncio.to_thread 调用）────────────────────────────

def build_export_zip(
    fmt: str,
    items: list[dict],
    class_names: list[str],
    splits_include: list[str],
) -> bytes:
    """
    fmt: "yolo" | "coco"
    items: 含 split/filename/image_bytes/annotation_content/width/height 的列表
    """
    if fmt == "yolo":
        return _build_yolo_zip(items, class_names)
    elif fmt == "coco":
        return _build_coco_zip(items, class_names, splits_include)
    else:
        raise ValueError(f"不支持的导出格式: {fmt}")


def collect_class_names(items: list[dict]) -> list[str]:
    """从所有样本的标注内容中收集类别名（去重有序）。"""
    seen: dict[str, int] = {}
    for item in items:
        content = item.get("annotation_content") or []
        for bb in _parse_ls_bboxes(content):
            if bb["label"] not in seen:
                seen[bb["label"]] = len(seen)
    return sorted(seen, key=lambda k: seen[k])
