# radar-annotator — 雷达图像自动标注 ML Backend

实现 Label Studio ML Backend 协议，使用 **YOLOv8n**（无 SAHI 切片）对雷达预处理图像
（时频图/距离-多普勒图）做目标检测，返回 `rectanglelabels` 格式的预标注结果。

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | /health | 健康检查 |
| POST | /predict | 批量预测，任务 data 字段为 `{"image": "url"}` |

> 注意：雷达图像先经 radar-preprocess 服务生成 PNG，再导入 Label Studio。
> 此服务接收的 URL 是 processed-data bucket 中的 PNG 图像。

## 前置条件

**必须先下载权重，再构建 Docker 镜像：**

```bash
bash download_weights.sh        # 下载 YOLOv8n COCO 预训练权重
docker compose build radar-annotator
```

## 本地开发运行

```bash
conda create --prefix d:/Projects/AIplatform/.envs/radar-annotator python=3.10
conda activate d:/Projects/AIplatform/.envs/radar-annotator
pip install -r requirements.txt
bash download_weights.sh
uvicorn main:app --host 0.0.0.0 --port 9103
```

## 运行测试

```bash
pip install pytest pytest-asyncio httpx
pytest tests/ -v
```

## 替换模型

雷达图像与自然图像域差异显著，COCO 预训练权重在雷达图上精度有限。
生产环境必须在实际雷达图像数据集上微调后替换 `weights/yolov8n.pt`。
接口格式验证通过 `pytest tests/` 确保。
