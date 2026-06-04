"""
距离-多普勒（RD Map）图生成器。
输入期望为 2D 数组：slow_time × fast_time（即 chirps × samples_per_chirp）。
1D 信号会自动 reshape。
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from io import BytesIO
import numpy as np


def generate(
    signal: np.ndarray,
    range_bins: int = 256,
    doppler_bins: int = 128,
) -> bytes:
    """
    生成距离-多普勒图 PNG bytes。
    """
    matrix = _to_2d(signal, range_bins, doppler_bins)

    # Range FFT（快时间轴，axis=1）
    range_fft = np.fft.fft(matrix, n=range_bins, axis=1)

    # Doppler FFT（慢时间轴，axis=0），fftshift 将零频移至中心
    rd_map = np.fft.fftshift(
        np.fft.fft(range_fft, n=doppler_bins, axis=0),
        axes=0,
    )

    rd_db = 20 * np.log10(np.abs(rd_map) + 1e-10)

    fig, ax = plt.subplots(figsize=(10, 8), dpi=120)
    img = ax.imshow(
        rd_db,
        aspect="auto",
        origin="lower",
        cmap="jet",
        interpolation="nearest",
    )
    ax.set_xlabel("Range Bin")
    ax.set_ylabel("Doppler Bin")
    ax.set_title("Range-Doppler Map (RD Map)")
    fig.colorbar(img, ax=ax, label="Magnitude (dB)")
    plt.tight_layout()

    buf = BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight")
    plt.close(fig)
    buf.seek(0)
    return buf.read()


def _to_2d(signal: np.ndarray, range_bins: int, doppler_bins: int) -> np.ndarray:
    """将信号规整为 2D（chirps × samples）。"""
    if signal.ndim == 2:
        return signal

    # 1D 信号：按 range_bins 折叠
    flat = signal.flatten()
    n_chirps = max(1, len(flat) // range_bins)
    usable = n_chirps * range_bins
    return flat[:usable].reshape(n_chirps, range_bins)
