# augmentation 服务模块说明

## 职责
- 规则增强（Albumentations）：几何变换 / 颜色增强 / 噪声 / 模糊
- GAN 增强：调用 gan-augmentor:9104 `/generate` 接口
- 标注继承：几何变换自动同步坐标，非几何直接继承，GAN 不继承
- 支持单样本预览和批量异步增强

## 目录结构

```
augmentation/
├── main.py               # FastAPI app + CORS
├── config.py             # pydantic-settings 环境变量
├── database.py           # async SQLAlchemy engine
├── models.py             # ORM: Sample(只读), Annotation(只读), AugmentedSample(写)
├── response.py           # ok() / err()
├── storage.py            # MinIO 封装
├── operations.py         # 增强操作注册表（dataclass 定义）
├── transform_utils.py    # LS 标注坐标 ↔ Albumentations bbox 转换
├── image_augmentor.py    # 图像/雷达增强逻辑（同步，asyncio.to_thread 包装）
├── video_augmentor.py    # 视频逐帧增强（ReplayCompose 保一致性）
├── task_store.py         # 内存批量任务追踪
├── Dockerfile
├── requirements.txt
└── routers/
    ├── operations.py     # GET /api/augmentation/operations
    ├── preview.py        # POST /api/augmentation/preview
    └── batch.py          # POST/GET /api/augmentation/batch
```

## 关键约定

- 增强样本写入 MinIO `augmented-data` bucket，路径格式：`augmented-data/YYYY/MM/{uuid}_aug.{ext}`
- 预览图写入 MinIO `inference-results/preview/`，预签名 URL 有效期 2 小时
- GAN 生成样本：augmented_samples.annotation_id=null, status=uploaded（需重新标注）
- 几何增强标注变换：通过 Albumentations bbox_params 自动处理，仅支持 rectanglelabels 类型
- 视频增强：使用 A.ReplayCompose 保持帧间空间一致性；几何变换不自动变换视频标注坐标
- gan_generate 操作不能用于预览接口，仅支持批量接口

## 批量任务 source 格式

```json
// 直接指定样本列表
{ "type": "samples", "sample_ids": ["uuid1", "uuid2"] }

// 从数据集获取（读 dataset_samples 表）
{ "type": "dataset", "dataset_id": "uuid" }
```

## 对外接口

```
GET  /api/augmentation/operations?modality={image|video|radar}
POST /api/augmentation/preview
POST /api/augmentation/batch
GET  /api/augmentation/batch/{task_id}
GET  /api/health
```
