# training-manager 服务模块说明

## 职责
- 模型构建：从内置 model zoo 选骨干，配置超参数
- 训练：subprocess 启动训练脚本，WebSocket 实时推送日志和指标，MLflow 记录
- 测试：ultralytics 评估 + MLflow 记录指标
- 轻量化：ONNX 导出 → FP16/INT8 量化 → L1 剪枝导出 ONNX
- 部署：Docker SDK 动态启动推理容器，路由写 PostgreSQL
- 应用：转发推理请求到推理容器
- 管理：MLflow 实验对比、模型状态管理

## 目录结构

```
training-manager/
├── main.py
├── config.py
├── database.py
├── models.py          # ModelConfig/TrainingJob/ModelArtifact/EvaluationResult/DeploymentInstance/DatasetVersion
├── response.py
├── storage.py
├── model_zoo.py       # 内置模型库定义（4个模型）
├── trainer.py         # subprocess 训练 + WebSocket 广播 + MLflow
├── compressor.py      # ONNX 导出 + FP16/INT8 量化 + L1 剪枝 + benchmark
├── deployer.py        # Docker SDK 启动/停止推理容器 + 端口分配
├── Dockerfile
├── requirements.txt
└── routers/
    ├── configs.py     # GET /api/training/model-zoo; POST /api/training/configs
    ├── jobs.py        # POST/GET /api/training/jobs; POST stop; WS /log
    ├── evaluate.py    # POST/GET /api/training/evaluate
    ├── compress.py    # POST/GET /api/training/compress
    └── deploy.py      # POST/GET/DELETE /api/training/deploy; POST infer; GET models; PATCH models/{id}; GET experiments
```

## 关键约定

- 训练脚本通过 `__METRIC__` 前缀输出 JSON 指标行，trainer.py 解析后广播 WebSocket
- 推理容器镜像名：`ai-platform-infer-server:latest`（需单独构建，见 infer_server/ 目录，演示阶段占位）
- 推理容器端口：宿主机从 18001 起递增；容器内固定 8080
- 部署记录先写 DB（status=starting）再启动容器，gateway 重启时可感知
- 蒸馏接口返回 501，明确标注"开发中"

## 对外接口

```
GET  /api/training/model-zoo              ?task_type
POST /api/training/configs
POST /api/training/jobs
GET  /api/training/jobs/{job_id}
POST /api/training/jobs/{job_id}/stop
WS   /api/training/jobs/{job_id}/log
POST /api/training/evaluate
GET  /api/training/evaluate/{eval_id}
POST /api/training/compress
GET  /api/training/compress/{task_id}
POST /api/training/deploy
GET  /api/training/deploy/{instance_id}
POST /api/training/deploy/{instance_id}/stop
POST /api/training/infer/{instance_name}
GET  /api/training/models                 ?status&task_type&page&page_size
PATCH /api/training/models/{artifact_id}
GET  /api/training/experiments            ?experiment_name&page&page_size
GET  /api/health
```
