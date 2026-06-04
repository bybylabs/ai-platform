"""
模型轻量化：ONNX 导出 + FP16/INT8 量化 + 结构化剪枝。
所有操作均为同步，调用方需用 asyncio.to_thread。
"""
import logging
import time
from pathlib import Path

logger = logging.getLogger(__name__)


def export_to_onnx(pt_path: Path, output_path: Path, imgsz: int = 640) -> Path:
    """PyTorch .pt → ONNX FP32。使用 ultralytics 的内置导出（YOLOv8）。"""
    try:
        from ultralytics import YOLO
        model = YOLO(str(pt_path))
        model.export(format="onnx", imgsz=imgsz, dynamic=False)
        # ultralytics 导出到同目录下
        exported = pt_path.with_suffix(".onnx")
        if exported.exists():
            exported.rename(output_path)
            return output_path
    except Exception as e:
        logger.warning(f"ultralytics ONNX 导出失败，尝试通用 torch.onnx: {e}")

    # 通用 torch.onnx 导出（分类模型）
    import torch
    try:
        model = torch.load(str(pt_path), map_location="cpu")
        model.eval()
        dummy = torch.randn(1, 3, imgsz, imgsz)
        torch.onnx.export(model, dummy, str(output_path),
                          opset_version=17, input_names=["input"], output_names=["output"])
    except Exception as e:
        raise RuntimeError(f"ONNX 导出失败: {e}")
    return output_path


def quantize_fp16(onnx_path: Path, output_path: Path) -> Path:
    """ONNX FP32 → FP16 量化。"""
    from onnxmltools.utils.float16_converter import convert_float_to_float16
    import onnx
    model = onnx.load(str(onnx_path))
    fp16_model = convert_float_to_float16(model)
    import onnx
    onnx.save(fp16_model, str(output_path))
    return output_path


def quantize_int8(onnx_path: Path, output_path: Path, calibration_data_dir: Path | None = None) -> Path:
    """ONNX → INT8 动态量化（不需要校准数据集）。"""
    from onnxruntime.quantization import quantize_dynamic, QuantType
    quantize_dynamic(
        str(onnx_path),
        str(output_path),
        weight_type=QuantType.QInt8,
    )
    return output_path


def prune_model(pt_path: Path, output_path: Path, pruning_ratio: float = 0.3) -> Path:
    """
    torch.nn.utils.prune L1 非结构化剪枝，剪枝后导出 ONNX。
    仅支持包含 Conv2d 层的模型。
    """
    import torch
    import torch.nn.utils.prune as prune

    model = torch.load(str(pt_path), map_location="cpu")
    model.eval()

    # 对所有 Conv2d 层应用 L1 剪枝
    conv_layers = [(m, "weight") for m in model.modules()
                   if isinstance(m, torch.nn.Conv2d)]
    if not conv_layers:
        logger.warning("未找到 Conv2d 层，剪枝跳过，直接导出 ONNX")
    else:
        prune.global_unstructured(
            conv_layers,
            pruning_method=prune.L1Unstructured,
            amount=pruning_ratio,
        )
        # 永久化剪枝（移除 mask）
        for module, name in conv_layers:
            prune.remove(module, name)

    # 导出 ONNX
    dummy = torch.randn(1, 3, 640, 640)
    try:
        torch.onnx.export(model, dummy, str(output_path), opset_version=17)
    except Exception as e:
        raise RuntimeError(f"剪枝后 ONNX 导出失败: {e}")
    return output_path


def benchmark_onnx(onnx_path: Path, imgsz: int = 640, runs: int = 10) -> float:
    """测量 ONNX 推理延迟（ms），返回平均值。"""
    import onnxruntime as ort
    import numpy as np
    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    input_name = sess.get_inputs()[0].name
    dummy = np.random.randn(1, 3, imgsz, imgsz).astype(np.float32)

    # 预热
    for _ in range(3):
        sess.run(None, {input_name: dummy})

    start = time.perf_counter()
    for _ in range(runs):
        sess.run(None, {input_name: dummy})
    elapsed_ms = (time.perf_counter() - start) / runs * 1000
    return round(elapsed_ms, 2)
