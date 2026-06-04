# gateway 服务模块说明

## 职责
- 统一入口：CORS、请求日志、路由转发
- **直接处理**：`/api/samples/*`（CRUD + 文件上传 + FFmpeg 视频转码）、`/api/files/*`（MinIO 文件代理）、`/api/health`
- **反向代理**：`/api/radar/*` → radar-preprocess:8002，`/api/annotation/*` → annotation:8001，`/api/augmentation/*` → augmentation:8003，`/api/datasets/*` → dataset-manager:8004，`/api/training/*` → training-manager:8005
- **动态推理路由**：`/api/training/infer/{name}` → 内存路由表，启动时从 deployment_instances 表恢复
- **WebSocket 代理**：`/api/training/jobs/{job_id}/log` 桥接到 training-manager

## 目录结构
```
gateway/
├── main.py            # FastAPI app + lifespan（路由恢复）
├── config.py          # pydantic-settings 环境变量
├── database.py        # async SQLAlchemy engine + get_db
├── models.py          # ORM：Sample、SampleTag、Annotation(只读)、DeploymentInstance
├── storage.py         # MinIO 封装
├── video_utils.py     # ffprobe 检测 + asyncio ffmpeg 转码
├── response.py        # 统一响应格式 ok() / err()
├── route_table.py     # 内存推理路由表 + DB 恢复
└── routers/
    ├── samples.py     # /api/samples/*
    ├── files.py       # /api/files/*
    ├── health.py      # /api/health
    ├── proxy.py       # 反向代理 + WebSocket 代理
    └── internal.py    # /internal/routes/register
```

## 关键约定
- 所有枚举字段在 SQLAlchemy 模型中用 String(32)，由 PostgreSQL 的 ENUM 类型约束
- MinIO 对象路径格式：`{bucket}/{year}/{month}/{sample_id}.{ext}`
- DB raw_path 存含 bucket 前缀的完整路径：`raw-data/2026/06/abc.jpg`
- 非标准视频：上传原始文件 → DB status=preprocessing → 后台 FFmpeg 转码 → 更新 processed_path 和 status=ready
- 推理路由 base_url 格式：`http://{DOCKER_HOST_ADDR}:{host_port}`，Windows 默认 host.docker.internal
- httpx client 存于 app.state.http_client，在 lifespan 中初始化和关闭
