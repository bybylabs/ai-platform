"""
FiftyOne 集成工具。
所有 FiftyOne 操作均为同步，调用方需用 asyncio.to_thread 包装。
FiftyOne 使用 MongoDB 存储数据集元信息（FIFTYONE_DATABASE_URI 环境变量）。
filepath 使用 MinIO 公开 URL，FiftyOne App 通过浏览器直接加载。
"""
import os
import logging

os.environ.setdefault("FIFTYONE_DATABASE_URI", "mongodb://mongodb:27017")

import fiftyone as fo

from config import settings

logger = logging.getLogger(__name__)


def _fo_dataset_name(dataset_id: str, name: str) -> str:
    """生成 FiftyOne 内部数据集名，取 UUID 前 8 位 + 清洗后的名称。"""
    clean = "".join(c if c.isalnum() or c in "-_" else "_" for c in name)[:32]
    return f"{dataset_id[:8]}_{clean}"


def create_fo_dataset(dataset_id: str, name: str) -> str:
    """创建 FiftyOne 持久化数据集，返回 fo_dataset_name。"""
    fo_name = _fo_dataset_name(dataset_id, name)
    if fo.dataset_exists(fo_name):
        return fo_name
    dataset = fo.Dataset(name=fo_name, persistent=True)
    dataset.save()
    return fo_name


def delete_fo_dataset(fo_name: str) -> None:
    if fo.dataset_exists(fo_name):
        fo.delete_dataset(fo_name)


def _build_fo_sample(
    filepath: str,
    width: int | None,
    height: int | None,
    annotation_content: list | None,
    tags: list[str],
) -> fo.Sample:
    """构建单个 FiftyOne Sample。"""
    sample = fo.Sample(filepath=filepath)

    if width and height:
        sample.metadata = fo.ImageMetadata(width=width, height=height)

    # 从 LS annotation content 解析 detections
    if annotation_content:
        detections = _parse_detections(annotation_content, width, height)
        if detections:
            sample["ground_truth"] = fo.Detections(detections=detections)

    sample.tags = tags
    return sample


def _parse_detections(
    content: list[dict],
    img_w: int | None,
    img_h: int | None,
) -> list[fo.Detection]:
    """将 LS rectanglelabels 标注转换为 FiftyOne Detection 列表。"""
    detections = []
    for result in content:
        if result.get("type") != "rectanglelabels":
            continue
        v = result.get("value", {})
        labels = v.get("rectanglelabels", [])
        if not labels:
            continue
        # LS 坐标为百分比，FiftyOne 需要归一化 [0,1]
        x = v.get("x", 0) / 100.0
        y = v.get("y", 0) / 100.0
        w = v.get("width", 0) / 100.0
        h = v.get("height", 0) / 100.0
        # FiftyOne Detection bounding_box: [x, y, w, h] top-left normalized
        detections.append(fo.Detection(
            label=labels[0],
            bounding_box=[x, y, w, h],
        ))
    return detections


def add_samples_to_fo_dataset(
    fo_name: str,
    samples_data: list[dict],
) -> None:
    """
    批量添加样本到 FiftyOne 数据集。
    samples_data 每项包含:
      filepath, width, height, annotation_content, tags
    """
    if not fo.dataset_exists(fo_name):
        logger.warning(f"FiftyOne dataset {fo_name} 不存在，跳过同步")
        return

    dataset = fo.load_dataset(fo_name)
    fo_samples = [
        _build_fo_sample(
            s["filepath"], s.get("width"), s.get("height"),
            s.get("annotation_content"), s.get("tags", [])
        )
        for s in samples_data
    ]
    dataset.add_samples(fo_samples)
    dataset.save()


def get_fo_dataset_stats(fo_name: str) -> dict:
    """返回 FiftyOne 数据集的简要统计（总样本数、标签分布）。"""
    if not fo.dataset_exists(fo_name):
        return {}
    dataset = fo.load_dataset(fo_name)
    total = len(dataset)
    label_counts: dict[str, int] = {}
    for sample in dataset:
        gt = sample.get("ground_truth")
        if gt and hasattr(gt, "detections"):
            for det in gt.detections:
                label_counts[det.label] = label_counts.get(det.label, 0) + 1
    return {"total": total, "label_distribution": label_counts}
