"""返回支持的处理类型及参数 schema（静态元数据）。"""
from fastapi import APIRouter
from response import ok

router = APIRouter()

_PROCESS_TYPES = [
    {
        "type": "spectrogram",
        "name": "时频图（STFT）",
        "description": "对雷达时域信号做短时傅里叶变换，生成时频图像",
        "params_schema": {
            "window_size": {
                "type": "int",
                "default": 256,
                "options": [128, 256, 512],
                "description": "FFT 窗口长度（采样点数）",
            },
            "overlap": {
                "type": "float",
                "default": 0.5,
                "range": [0.0, 0.9],
                "description": "相邻窗口重叠比例",
            },
            "colormap": {
                "type": "select",
                "default": "viridis",
                "options": ["viridis", "jet", "gray", "plasma"],
                "description": "伪彩色映射方案",
            },
        },
    },
    {
        "type": "range_doppler",
        "name": "距离-多普勒图（RD Map）",
        "description": "对 FMCW 雷达数据做二维 FFT，生成距离-速度热图",
        "params_schema": {
            "range_bins": {
                "type": "int",
                "default": 256,
                "description": "距离维 FFT 点数",
            },
            "doppler_bins": {
                "type": "int",
                "default": 128,
                "description": "多普勒维 FFT 点数",
            },
        },
    },
]


@router.get("/api/radar/process-types")
async def get_process_types():
    return ok(_PROCESS_TYPES)
