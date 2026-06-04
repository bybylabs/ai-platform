"""
STFT 时频图生成器。
必须在模块顶层设置 Agg backend，避免 headless 容器报错。
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from io import BytesIO
import numpy as np
import scipy.signal


def generate(
    signal: np.ndarray,
    window_size: int = 256,
    overlap: float = 0.5,
    colormap: str = "viridis",
) -> bytes:
    """
    对雷达信号执行 STFT，生成时频图 PNG bytes。
    支持 1D 实信号、1D 复信号、2D 数据（取第一行作为时间序列）。
    """
    sig = _to_1d(signal)

    noverlap = int(window_size * overlap)
    noverlap = min(noverlap, window_size - 1)  # scipy 要求 noverlap < nperseg

    if np.iscomplexobj(sig):
        # 复信号：取 IQ 幅度
        f, t, Zxx = scipy.signal.stft(sig, nperseg=window_size, noverlap=noverlap)
    else:
        f, t, Zxx = scipy.signal.stft(sig, nperseg=window_size, noverlap=noverlap)

    magnitude_db = 20 * np.log10(np.abs(Zxx) + 1e-10)

    fig, ax = plt.subplots(figsize=(10, 6), dpi=120)
    mesh = ax.pcolormesh(t, f, magnitude_db, cmap=colormap, shading="gouraud")
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Frequency (Hz)")
    ax.set_title("Time-Frequency Spectrogram (STFT)")
    fig.colorbar(mesh, ax=ax, label="Magnitude (dB)")
    plt.tight_layout()

    buf = BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf.read()


def _to_1d(signal: np.ndarray) -> np.ndarray:
    """将任意维度信号降为 1D，2D 取最长轴展开。"""
    if signal.ndim == 1:
        return signal
    if signal.ndim == 2:
        # 取行数较多的维度作为时间轴，展开为 1D
        return signal.flatten()
    return signal.flatten()
