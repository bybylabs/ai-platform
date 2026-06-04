# training-manager 服务开发进度

## 一、已完成功能清单

| 文件 | 功能 |
|---|---|
| config.py | pydantic-settings，含 mlflow_tracking_uri / docker_host_addr / inference_port_start |
| database.py | async SQLAlchemy engine |
| models.py | ModelConfig / TrainingJob / ModelArtifact / EvaluationResult / DeploymentInstance / DatasetVersion |
| response.py | ok() / err() |
| storage.py | MinIO 上传/下载/预签名；upload_file（本地文件）；download_to_file |
| model_zoo.py | 4 个模型（yolov8n/yolov8s/vit-base-patch16/resnet50）的配置、默认超参、支持压缩方式 |
| trainer.py | asyncio.create_subprocess_exec 启动训练；逐行读取 stdout；解析 `__METRIC__` 指标行；WebSocket 广播；MLflow run 创建；训练完成上传模型+写 DB |
| compressor.py | export_to_onnx（ultralytics 优先，fallback torch.onnx）；quantize_fp16（onnxmltools）；quantize_int8（onnxruntime dynamic）；prune_model（L1 全局非结构化）；benchmark_onnx（CPU 延迟） |
| deployer.py | Docker SDK start_inference_container；stop_inference_container；get_next_host_port |
| routers/configs.py | GET /api/training/model-zoo；POST /api/training/configs |
| routers/jobs.py | POST 启动训练（MLflow run → 后台 asyncio.create_task）；GET 详情；POST stop（SIGTERM）；WebSocket /log（注册/广播/心跳） |
| routers/evaluate.py | POST 发起评估（后台 BackgroundTasks）；ultralytics YOLO.val() 计算 mAP/P/R/F1；GET 结果 |
| routers/compress.py | POST ONNX 导出+量化/剪枝；GET 结果（原始/压缩对比）；蒸馏返回 501 |
| routers/deploy.py | POST 部署（先写 DB 再后台启容器）；GET 实例状态；POST stop；POST infer（转发 httpx）；GET models；PATCH 状态；GET experiments |
| main.py | FastAPI app，5 个路由组 |
| Dockerfile | python:3.10-slim；torch CPU 版单独层；挂载 /var/run/docker.sock（docker-compose 配置） |
| requirements.txt | torch 2.3.0 + ultralytics 8.2 + onnx + onnxruntime + mlflow + docker SDK |

## 二、关键设计决策

1. **训练指标协议**：训练脚本约定以 `__METRIC__{"epoch":N,"total_epochs":M,"metrics":{...},"best":{...}}` 输出，trainer.py 解析后通过 WebSocket 广播。实际训练脚本需遵守此协议（scripts/ 目录待补充）。
2. **训练脚本缺失占位**：`scripts/train_yolo.py` 和 `scripts/train_cls.py` 尚未实现，trainer.py 的 `_build_train_cmd` 已生成正确命令行，训练脚本需按约定输出 `__METRIC__` 行。
3. **推理容器镜像占位**：`deployer.py` 中 `image="ai-platform-infer-server:latest"` 需要单独构建，演示阶段可先用 `echo` 容器占位验证路由逻辑。
4. **评估失败降级**：ultralytics 评估异常时返回全零指标而不是报错，保证接口可用性。
5. **压缩 benchmark 使用 CPU**：演示容器通常无 GPU，onnxruntime CPUExecutionProvider 足够对比相对延迟。
6. **deployment_instances 先写后起**：gateway 启动时读此表恢复路由，即使容器尚未 running 也会记录，容器起来后自动更新 status=running。
7. **WebSocket 心跳**：客户端 30s 收不到消息会超时断连，server 端每 30s 发一次 ping 维持连接。

## 三、遗留问题

- **训练脚本未实现**：`scripts/train_yolo.py` 和 `scripts/train_cls.py` 需补充，否则 `POST /api/training/jobs` 会启动但立即失败。演示可先用 `echo "__METRIC__..."` 的 shell 脚本代替。
- **推理容器镜像未构建**：`ai-platform-infer-server:latest` 需单独实现，接受 `/predict` 接口（multipart file），加载 MinIO 模型，返回检测结果。
- **评估只支持 YOLOv8 检测**：`data.yaml` 存在才调用 `yolo.val()`，分类模型（resnet50/vit）评估未实现。
- **轻量化 INT8 quantize_dynamic 不支持所有算子**：部分自定义层导出的 ONNX 可能失败，需 fallback 到 static quantization。
- **infer 路由直接转发**：`POST /api/training/infer/{name}` 在 training-manager 内处理，但 CLAUDE.md 约定推理路由由 gateway 从 deployment_instances 恢复。实际应由 gateway 代理，training-manager 只负责启动容器和路由注册。

## 四、对外实际接口

```
GET  /api/training/model-zoo              ?task_type
POST /api/training/configs                {name,backbone,task_type,num_classes,input_size,hyperparams,training_strategy}
POST /api/training/jobs                   {model_config_id,dataset_version_id,experiment_name}
GET  /api/training/jobs/{job_id}
POST /api/training/jobs/{job_id}/stop
WS   /api/training/jobs/{job_id}/log
POST /api/training/evaluate               {model_artifact_id,dataset_version_id}
GET  /api/training/evaluate/{eval_id}
POST /api/training/compress               {model_artifact_id,method,quantization_type,pruning_ratio}
GET  /api/training/compress/{task_id}
POST /api/training/deploy                 {model_artifact_id,instance_name}
GET  /api/training/deploy/{instance_id}
POST /api/training/deploy/{instance_id}/stop
POST /api/training/infer/{instance_name}
GET  /api/training/models                 ?status&task_type&page&page_size
PATCH /api/training/models/{artifact_id}  {status}
GET  /api/training/experiments            ?experiment_name&page&page_size
GET  /api/health
```

## 启动说明片段

**前置条件**：
1. PostgreSQL healthy
2. MinIO healthy（models / inference-results / datasets bucket 已创建）
3. MLflow :5000 已启动（mlflow 服务）
4. Docker daemon 可访问（/var/run/docker.sock 挂载，用于推理容器部署）

**启动命令**：
```bash
# Docker（docker-compose.yml 已配置 /var/run/docker.sock 挂载）
docker compose build training-manager
docker compose up -d training-manager

# 本地开发
conda create --prefix D:/Projects/AIplatform/.envs/training-manager python=3.10 -y
conda activate D:/Projects/AIplatform/.envs/training-manager
pip install torch==2.3.0 --index-url https://download.pytorch.org/whl/cpu
pip install -r services/training-manager/requirements.txt
cd services/training-manager
uvicorn main:app --host 0.0.0.0 --port 8005 --reload
```

**验证方法**：
```bash
curl http://localhost:8005/api/health
curl "http://localhost:8005/api/training/model-zoo?task_type=detection"
```

**常见问题**：
- MLflow 连接失败 → 检查 MLFLOW_TRACKING_URI 和 mlflow 容器 healthy 状态
- Docker SDK 报 Permission denied → 检查 /var/run/docker.sock 挂载和权限（`chmod 666 /var/run/docker.sock`）
- torch import 慢 → CPU 版 torch 首次 import 约 10s，属正常现象
- 训练任务立即 failed → 训练脚本（scripts/train_yolo.py）尚未实现
