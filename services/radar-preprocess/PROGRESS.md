# radar-preprocess 服务开发进度

## 一、已完成功能清单

| 文件 | 功能 |
|---|---|
| main.py | FastAPI app，/api/health |
| config.py | 读 postgres/minio/gateway_public_url |
| database.py | async SQLAlchemy |
| models.py | Sample（仅更新 status + processed_path） |
| storage.py | get_object_bytes / upload_bytes |
| task_store.py | 内存任务追踪（create/update/get） |
| processors/loader.py | 加载 .npy/.npz/.mat → numpy，按语义键名优先查找 |
| processors/spectrogram.py | STFT 时频图，matplotlib Agg backend，支持实/复信号 |
| processors/range_doppler.py | 二维 FFT RD 图，1D 信号自动 reshape |
| routers/preprocess.py | POST 触发异步任务 / GET 查询状态，下载原始文件→处理→上传 PNG |
| routers/process_types.py | 静态元数据（参数 schema） |

## 二、关键设计决策

1. **matplotlib.use("Agg")** 在模块顶层设置，防止 headless 容器因找不到 display 报错
2. **CPU 密集操作用 asyncio.to_thread**：scipy/matplotlib 均为阻塞调用
3. **processed_path 优先存 spectrogram**：用于标注流程导入 LS（annotation 服务读取此字段）
4. **任务状态存内存**：服务重启后任务记录丢失，可接受（demo 阶段）
5. **多处理类型结果**：全量返回在 task_store.results 中；DB 只存 primary（spectrogram > 其他）

## 三、遗留问题

- 仅支持 .npy/.npz/.mat，自定义格式 parser 接口预留但未实现
- STFT 参数默认值对演示信号够用，实际部署需根据采样率调整
- 任务追踪应持久化（Redis 或 DB 表），防重启丢失

## 四、对外实际接口

```
POST /api/radar/preprocess         {sample_id, process_types, params}
GET  /api/radar/preprocess/{task_id}
GET  /api/radar/process-types
GET  /api/health
```

## 五、下游模块注意事项

- annotation 服务导入雷达样本到 LS 时，使用 `samples.processed_path`（不是 raw_path）
- 雷达样本 `status=uploaded` 时**不能**直接进入标注流程，必须先完成预处理
- processed-data bucket 已设置 public-read（annotation 服务的 URL 方案依赖此设置）

## 启动说明片段

**前置条件**：PostgreSQL healthy + MinIO healthy（processed-data bucket 已创建）

**启动命令**：
```bash
docker compose up -d radar-preprocess
# 或本地：
conda activate D:/Projects/AIplatform/.envs/radar-preprocess
cd services/radar-preprocess
uvicorn main:app --host 0.0.0.0 --port 8002
```

**验证方法**：
```bash
curl http://localhost:8002/api/health
curl http://localhost:8002/api/radar/process-types
```

**常见问题**：
- `ModuleNotFoundError: matplotlib` → 确认 requirements.txt 中包含 matplotlib
- 中文标签显示为方块 → 已改用英文标签（headless 环境无中文字体）
