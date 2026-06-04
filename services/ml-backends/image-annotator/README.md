# image-annotator — 图像自动标注 ML Backend

实现 Label Studio ML Backend 协议，使用 **YOLOv8n + SAHI 切片推理** 对图像做目标检测，
返回 Label Studio `rectanglelabels` 格式的预标注结果。

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | /health | 健康检查，返回模型加载状态 |
| POST | /predict | 批量预测，LS ML Backend 标准协议 |

## 前置条件

**必须先下载权重，再构建 Docker 镜像：**

```bash
bash download_weights.sh        # 下载 YOLOv8n COCO 预训练权重到 weights/
docker compose build image-annotator
```

> weights/ 目录已加入 .gitignore，权重文件不提交 git。

## 本地开发运行

```bash
conda create --prefix d:/Projects/AIplatform/.envs/image-annotator python=3.10
conda activate d:/Projects/AIplatform/.envs/image-annotator
pip install -r requirements.txt
bash download_weights.sh
uvicorn main:app --host 0.0.0.0 --port 9101
```

## 运行测试

```bash
pip install pytest pytest-asyncio httpx
pytest tests/ -v
```

## 替换模型

1. 将新权重放在 `weights/yolov8n.pt`（覆盖原文件）
2. 若换为非 ultralytics 模型，修改 `predictor.py` 中的推理逻辑，保持 `predict()` 返回格式不变
3. 运行 `pytest tests/` 验证接口格式符合 LS 协议规范

## 权重说明

| 文件 | 来源 | 说明 |
|---|---|---|
| weights/yolov8n.pt | ultralytics 官方 | COCO 80类预训练，演示用 |

生产环境需在业务数据集上微调后替换。
