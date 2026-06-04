# video-annotator — 视频自动标注 ML Backend

实现 Label Studio ML Backend 协议，使用 **YOLOv8n + ByteTrack** 对视频做多目标跟踪，
返回 Label Studio `videorectangle sequence` 格式的预标注结果（关键帧序列，LS 自动插值补帧）。

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | /health | 健康检查 |
| POST | /predict | 批量预测，任务 data 字段为 `{"video": "url"}` |

## 前置条件

**必须先下载权重，再构建 Docker 镜像：**

```bash
bash download_weights.sh        # 下载 YOLOv8n COCO 预训练权重
docker compose build video-annotator
```

## 本地开发运行

```bash
conda create --prefix d:/Projects/AIplatform/.envs/video-annotator python=3.10
conda activate d:/Projects/AIplatform/.envs/video-annotator
pip install -r requirements.txt
bash download_weights.sh
uvicorn main:app --host 0.0.0.0 --port 9102
```

## 运行测试

```bash
pip install pytest pytest-asyncio httpx
pytest tests/ -v
```

## 关键帧策略

默认每 5 帧取一个关键帧（`KEYFRAME_INTERVAL=5`），Label Studio 在关键帧之间自动做线性插值。
可在 `predictor.py` 中修改 `KEYFRAME_INTERVAL` 调整标注密度。

## 替换模型

修改 `predictor.py` 中的 `_predict_video_sync()` 函数，保持返回格式（LS videorectangle）不变，
运行 `pytest tests/` 验证格式合规性。
