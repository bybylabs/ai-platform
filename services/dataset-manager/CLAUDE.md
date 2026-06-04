# dataset-manager 服务模块说明

## 职责
- 数据集 CRUD（PostgreSQL 元数据 + FiftyOne 可视化同步）
- 向数据集添加原始/增强样本（GAN status=uploaded 样本拒绝）
- 样本过滤查询（标签 / 标注状态 / split）
- 跨数据集构建子数据集
- 导出 COCO/YOLO 格式，打包 ZIP 上传 MinIO，记录版本

## 目录结构

```
dataset-manager/
├── main.py
├── config.py
├── database.py
├── models.py           # Dataset/DatasetSample/DatasetVersion/Sample/Annotation/AugmentedSample/SampleTag
├── response.py
├── storage.py
├── fiftyone_utils.py   # FiftyOne Python 库封装（同步，调用方用 asyncio.to_thread）
├── export_utils.py     # COCO/YOLO 格式构建 + ZIP 打包
├── task_store.py       # 内存导出任务追踪
├── Dockerfile
├── requirements.txt
└── routers/
    ├── datasets.py     # POST/GET /api/datasets, GET /{id}, GET /{id}/browse
    ├── samples.py      # POST /{id}/samples, POST /{id}/samples/filter, POST /{id}/create-subset
    └── export.py       # POST /{id}/export, GET /export/{version_id}
```

## 关键约定

- FiftyOne 数据集名：`{dataset_id[:8]}_{clean_name}[:32]`
- FiftyOne sample.filepath = MinIO 公开 URL（`{MINIO_PUBLIC_URL}/{raw_path}`）
- FiftyOne App 直接暴露 `:5151`，browse_url 固定返回 `http://localhost:5151`
- 导出任务 version_id 同时作为 task_id（内存和 DB 双重持久化）
- 导出 ZIP 上传到 `datasets/{year}/{month}/{version_id}_{version}_{fmt}.zip`
- 增强样本的标注：优先读 `annotation_transform.transformed_content`（几何变换后坐标），次之查 `annotations` 表

## 对外接口

```
POST /api/datasets
GET  /api/datasets                    ?page&page_size
GET  /api/datasets/{dataset_id}
GET  /api/datasets/{dataset_id}/browse
POST /api/datasets/{dataset_id}/samples
POST /api/datasets/{dataset_id}/samples/filter
POST /api/datasets/{dataset_id}/create-subset
POST /api/datasets/{dataset_id}/export
GET  /api/datasets/export/{version_id}
GET  /api/health
```
