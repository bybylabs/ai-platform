# radar-preprocess 服务模块说明

## 职责
接收已上传的雷达原始数据文件（.npy/.npz/.mat），异步执行信号处理，生成时频图或距离-多普勒图（PNG），结果写 MinIO processed-data，并更新 PostgreSQL samples 表。

## 接口
- `POST /api/radar/preprocess` — 触发异步预处理，返回 task_id
- `GET  /api/radar/preprocess/{task_id}` — 查询任务状态和结果路径
- `GET  /api/radar/process-types` — 获取支持的处理类型及参数 schema

## 目录结构
```
radar-preprocess/
├── main.py
├── config.py
├── database.py
├── models.py           # 只有 Sample 模型（只更新 status + processed_path）
├── storage.py
├── task_store.py       # 内存任务追踪（demo 可接受）
├── processors/
│   ├── loader.py       # 加载 .npy/.npz/.mat → numpy array
│   ├── spectrogram.py  # STFT 时频图（matplotlib Agg backend）
│   └── range_doppler.py # 距离-多普勒图
└── routers/
    ├── preprocess.py
    └── process_types.py
```

## 关键约定
- matplotlib 必须在模块顶部 `matplotlib.use('Agg')` 以避免 headless 环境报错
- CPU 密集型（scipy/matplotlib）统一用 `asyncio.to_thread` 包装
- 任务状态存内存 task_store；sample 状态更新写 PostgreSQL
- processed_path 优先存 spectrogram 路径（用于标注流程导入 LS）
- 多处理类型结果存 task_store.results，全量返回给调用方
