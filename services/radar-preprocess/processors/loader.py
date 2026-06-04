"""
雷达数据文件加载器。
支持 .npy / .npz / .mat，返回 numpy ndarray。
"""
from pathlib import Path
import numpy as np
import scipy.io


def load_signal(file_path: str) -> np.ndarray:
    """加载雷达原始数据，返回 numpy 数组（1D 或 2D）。"""
    suffix = Path(file_path).suffix.lower()

    if suffix == ".npy":
        data = np.load(file_path, allow_pickle=False)
        return _ensure_numeric(data)

    elif suffix == ".npz":
        npz = np.load(file_path, allow_pickle=False)
        # 优先查找语义化键名，否则取第一个
        for key in ("data", "signal", "iq", "radar", "raw"):
            if key in npz:
                return _ensure_numeric(npz[key])
        first_key = list(npz.files)[0]
        return _ensure_numeric(npz[first_key])

    elif suffix == ".mat":
        mat = scipy.io.loadmat(file_path)
        # 跳过 scipy 内部元数据变量（以 _ 开头）
        for key, val in mat.items():
            if not key.startswith("_") and isinstance(val, np.ndarray) and val.ndim >= 1:
                return _ensure_numeric(val.squeeze())
        raise ValueError("mat 文件中未找到有效数组")

    else:
        raise ValueError(f"不支持的雷达数据格式: {suffix}，支持 .npy / .npz / .mat")


def _ensure_numeric(arr: np.ndarray) -> np.ndarray:
    """确保数组为数值类型（float64 或 complex128）。"""
    if arr.dtype.kind in ("f", "c"):
        return arr
    if arr.dtype.kind in ("i", "u"):
        return arr.astype(np.float64)
    raise ValueError(f"不支持的数组类型: {arr.dtype}")
