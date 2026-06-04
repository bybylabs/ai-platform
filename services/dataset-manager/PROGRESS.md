# dataset-manager 服务开发进度

## 一、已完成功能清单

| 文件 | 功能 |
|---|---|
| config.py | pydantic-settings，含 fiftyone_database_uri |
| database.py | async SQLAlchemy engine + get_db |
| models.py | Dataset / DatasetSample / DatasetVersion / Sample / Annotation / AugmentedSample / SampleTag |
| response.py | ok() / err() |
| storage.py | MinIO 上传/下载/预签名；public_url 工具函数 |
| fiftyone_utils.py | create/delete FiftyOne dataset；add_samples_to_fo_dataset；_parse_detections（LS → FiftyOne Detection） |
| export_utils.py | LS bbox → YOLO / COCO 坐标转换；build_yolo_zip / build_coco_zip；collect_class_names |
| task_store.py | 内存导出任务追踪（ExportTask dataclass） |
| routers/datasets.py | POST /api/datasets；GET /api/datasets；GET /{id}（含样本/标签/类别统计）；GET /{id}/browse |
| routers/samples.py | POST /{id}/samples（含 FiftyOne 异步同步）；POST /{id}/samples/filter；POST /{id}/create-subset |
| routers/export.py | POST /{id}/export（后台异步下载图像+构建 ZIP+上传 MinIO）；GET /export/{id}（内存+DB 双重查询） |
| main.py | FastAPI app，设置 FIFTYONE_DATABASE_URI 环境变量 |
| Dockerfile | python:3.10-slim + libgl1；FiftyOne 单独一层便于缓存 |
| requirements.txt | fiftyone==0.25.2 + sqlalchemy 2.0 + asyncpg |

## 二、关键设计决策

1. **FiftyOne 操作全部同步** — FiftyOne Python SDK 无 async 接口，所有 FO 调用均通过 `asyncio.to_thread` 包装，不阻塞事件循环。
2. **FiftyOne filepath 使用 MinIO 公开 URL** — FiftyOne App 在浏览器中渲染样本缩略图，filepath 需使用浏览器可访问的 URL（`{MINIO_PUBLIC_URL}/{path}`）；raw-data/processed-data/augmented-data 均已设 public-read。
3. **browse_url 固定返回 `http://localhost:5151`** — FiftyOne App 直接暴露端口，不做 FastAPI 代理，前端 iframe 直接加载。
4. **导出任务 version_id = task_id** — 避免维护两套 ID 映射；内存任务丢失（重启）后可从 dataset_versions 表恢复状态。
5. **导出时真实下载图像** — 导出 ZIP 包含实际图像文件，training-manager 解压后可直接训练。演示规模（数百张）可接受，生产环境应改为流式传输。
6. **增强样本标注优先用 transformed_content** — 几何变换后 augmented_samples.annotation_transform 里存有变换后 LS 格式坐标，导出时直接用，避免坐标错位。
7. **样本过滤在 Python 层完成** — 演示规模下够用，避免复杂的多表 JOIN SQL。
8. **FiftyOne 同步异步化** — add_samples_to_fo_dataset 在 BackgroundTasks 中执行，不阻塞 API 响应。

## 三、遗留问题

- 样本过滤（filter）在 Python 层逐行遍历，大数据集下性能差；生产环境应改为 SQL JOIN + 分页。
- FiftyOne App `:5151` 固定 URL，多用户场景下无法区分数据集（演示阶段可接受）。
- 导出图像下载串行（一张一张），应改为并发下载（asyncio.gather）。
- 导出任务内存存储，重启后任务状态丢失（可从 dataset_versions 表兜底查询，已实现）。

## 四、对外实际接口

```
POST /api/datasets                              {name, description, modality, task_type}
GET  /api/datasets                              ?page&page_size
GET  /api/datasets/{dataset_id}                 含 stats（total/split/annotated_ratio/class_distribution/...）
GET  /api/datasets/{dataset_id}/browse          → {browse_url: "http://localhost:5151"}
POST /api/datasets/{dataset_id}/samples         {sample_ids, augmented_sample_ids, split}
POST /api/datasets/{dataset_id}/samples/filter  {tags, annotation_status, split, include_augmented, page, page_size}
POST /api/datasets/{dataset_id}/create-subset   {name, filter, target_split}
POST /api/datasets/{dataset_id}/export          {format, split_include, version_name}
GET  /api/datasets/export/{version_id}
GET  /api/health
```

## 五、下游模块（training-manager）注意事项

- 数据集导出 ZIP 路径格式：`datasets/{year}/{month}/{version_id}_{version}_{fmt}.zip`
- ZIP 内部结构：YOLO → `data.yaml + images/{split}/ + labels/{split}/`；COCO → `annotations/instances_{split}.json + images/{split}/`
- `GET /api/datasets/export/{version_id}` 返回 download_url（预签名，72 小时有效），training-manager 用此 URL 下载数据集包
- dataset_versions 表 `export_status` 字段：`exporting` | `completed` | `failed`

## 启动说明片段

**前置条件**：
1. PostgreSQL healthy
2. MinIO healthy（datasets bucket 已创建）
3. MongoDB healthy（FiftyOne 数据库，:27017）
4. 环境变量 `FIFTYONE_DATABASE_URI=mongodb://mongodb:27017` 已设置（docker-compose 中已配置）

**启动命令**：
```bash
# Docker
docker compose build dataset-manager fiftyone-app
docker compose up -d dataset-manager fiftyone-app

# 本地开发
conda create --prefix D:/Projects/AIplatform/.envs/dataset-manager python=3.10 -y
conda activate D:/Projects/AIplatform/.envs/dataset-manager
pip install -r services/dataset-manager/requirements.txt
cd services/dataset-manager
uvicorn main:app --host 0.0.0.0 --port 8004 --reload
```

**验证方法**：
```bash
curl http://localhost:8004/api/health
curl http://localhost:8004/api/datasets
curl http://localhost:5151   # FiftyOne App（需单独启动 fiftyone-app 容器）
```

**常见问题**：
- FiftyOne 连接 MongoDB 失败 → 检查 FIFTYONE_DATABASE_URI 和 mongodb 容器是否 healthy
- `fo.dataset_exists` 报错 → FiftyOne 版本与 MongoDB 版本兼容性问题，检查 fiftyone==0.25.2 是否支持 mongo:6
- 导出 ZIP 为空 → 检查 MinIO augmented-data/raw-data bucket 是否 public-read，以及图像路径是否正确
