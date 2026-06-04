# gateway 服务开发进度

## 一、已完成功能清单

| 文件 | 功能 |
|---|---|
| main.py | FastAPI app，lifespan（httpx client + 路由表恢复），CORS，路由注册顺序 |
| config.py | pydantic-settings，含 GATEWAY_PUBLIC_URL / MINIO_PUBLIC_URL / DOCKER_HOST_ADDR |
| database.py | async SQLAlchemy engine + get_db |
| models.py | Sample / SampleTag / Annotation（只读）/ DeploymentInstance，枚举用 String 避免建类型冲突 |
| storage.py | MinIO 封装：upload_bytes / upload_file_path / get_object_bytes / delete_object / get_presigned_url |
| video_utils.py | ffprobe 检测格式 / is_h264_mp4 / transcode_to_h264（asyncio subprocess） |
| route_table.py | 内存推理路由表，startup 从 deployment_instances 表恢复 |
| routers/samples.py | POST upload / GET list / GET search / GET detail / DELETE / POST+DELETE tags |
| routers/files.py | GET /api/files/download（代理 MinIO）/ GET /api/files/thumbnail（Pillow 缩放） |
| routers/health.py | 并发检查所有下游服务 + PostgreSQL |
| routers/proxy.py | HTTP 反向代理（httpx）+ WebSocket 训练日志桥接 + /api/training/infer/{name} 动态路由 |
| routers/internal.py | POST /internal/routes/register + /remove |

## 二、关键设计决策

1. **枚举列用 String 而非 SAEnum**：避免 SQLAlchemy 重复创建已存在的 PostgreSQL ENUM 类型（init.sql 已建）
2. **文件服务代理 MinIO**（而非 presigned redirect）：避免容器内外 URL 不一致问题
3. **视频缩略图为 null**：不提取视频帧缩略图，雷达用 processed_path 生成
4. **单 worker uvicorn**：保证内存路由表一致性
5. **DOCKER_HOST_ADDR 配置化**：Windows=host.docker.internal，Linux=172.17.0.1

## 三、遗留问题

- 视频上传时读全量 bytes 到内存，大文件应改为 streaming 写 MinIO
- /api/files/download 代理大视频时内存占用高，生产需改为流式或 presigned redirect
- 健康检查调用全部下游服务可能超时，可加 timeout=3s 熔断（已加）

## 四、对外实际接口

```
POST /api/samples/upload           multipart/form-data
GET  /api/samples                  ?modality&status&page&page_size
GET  /api/samples/search           ?tags=a,b&modality&page&page_size
GET  /api/samples/{id}
DELETE /api/samples/{id}
POST /api/samples/{id}/tags
DELETE /api/samples/{id}/tags
GET  /api/files/download           ?path=bucket/year/month/file.ext
GET  /api/files/thumbnail          ?path=...&width=200
GET  /api/health
POST /internal/routes/register     {instance_name, host_port}
POST /internal/routes/remove       {instance_name}
/api/radar/*     → 代理 radar-preprocess:8002
/api/annotation/* → 代理 annotation:8001
/api/augmentation/* → 代理 augmentation:8003
/api/datasets/*  → 代理 dataset-manager:8004
/api/training/*  → 代理 training-manager:8005（除 /infer/{name}）
WS /api/training/jobs/{id}/log     → 代理 training-manager WebSocket
POST /api/training/infer/{name}    → 内存路由表动态转发
```

## 五、下游模块注意事项

- annotation 服务的 Webhook URL 必须是 `http://annotation:8001/api/annotation/webhook`（Docker 内网）
- training-manager 部署推理容器后需 POST `/internal/routes/register` 通知 gateway
- 所有微服务必须暴露 `GET /api/health` 接口（返回统一格式）

## 启动说明片段

**前置条件**：PostgreSQL healthy + MinIO healthy

**启动命令**：
```bash
# Docker 方式（推荐）
docker compose up -d gateway

# 本地开发
conda activate D:/Projects/AIplatform/.envs/gateway
cd services/gateway
uvicorn main:app --host 0.0.0.0 --port 8000 --workers 1
```

**验证方法**：
```bash
curl http://localhost:8000/api/health
# 期望：{"code":0,"data":{"gateway":"ok",...}}
```

**常见问题**：
- FFmpeg 未找到 → 确保 Docker 镜像已 apt install ffmpeg，本地开发需系统级安装
- 路由表恢复失败 → 检查 PostgreSQL 连接，启动时 warning 但不阻断
