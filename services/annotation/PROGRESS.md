# annotation 服务开发进度

## 一、已完成功能清单

| 文件 | 功能 |
|---|---|
| main.py | FastAPI app，lifespan 初始化 LS client |
| config.py | LS URL/Token / minio_public_url / annotation_internal_url / ML Backend URLs |
| database.py | async SQLAlchemy |
| models.py | LabelStudioProject / Annotation（写）/ Sample（读+改 status） |
| label_studio_client.py | httpx 封装 LS API：create_project / import_tasks / create_prediction / setup_webhook / get_annotations_for_project |
| label_configs.py | 动态 XML 生成（4 种模式）+ labels_summary 聚合 |
| task_store.py | 内存自动标注任务追踪 |
| routers/projects.py | GET/POST 项目列表 / POST import / GET stats |
| routers/auto_annotate.py | POST 触发（后台）/ GET 状态；按 URL 过滤任务；调 ML Backend /predict；写 LS Prediction |
| routers/webhook.py | POST /api/annotation/webhook（LS 回调）；后台写 annotations 表；反查样本用 URL 匹配 |
| routers/export.py | POST 全量同步 LS→DB（upsert by ls_annotation_id） |
| label_configs/*.xml | 5 种 XML 模板参考文件 |

## 二、关键设计决策

1. **Webhook URL 用内网地址** `http://annotation:8001/api/annotation/webhook`，LS 容器与 annotation 容器同网络可达
2. **MinIO 任务 URL 用 MINIO_PUBLIC_URL**（浏览器侧地址），raw-data / processed-data 设为 public-read
3. **样本反查用 URL 匹配**：webhook 到来时解析 task.data.image URL 的 MinIO 路径，查 samples 表的 raw_path 或 processed_path
4. **auto-annotate 只写 Prediction**（不写 Annotation），保持 Annotation 由人工在 LS 中确认提交
5. **export 端点** 作为 webhook 的兜底方案，按 `label_studio_annotation_id` upsert

## 三、遗留问题

- `GET /api/annotation/projects` 中为每个项目调一次 LS API 获取统计数，项目多时性能差
- auto-annotate 一次性将所有任务发给 ML Backend，任务很多时可能超时
- Annotation webhook 的签名验证（LS 支持 HMAC 签名）未实现
- LABEL_STUDIO_API_TOKEN 在首次启动后需手动填入 .env，服务初始化有依赖

## 四、对外实际接口

```
GET  /api/annotation/projects                     ?dataset_id&page&page_size
POST /api/annotation/projects                     {dataset_id,name,modality,task_type,classes}
POST /api/annotation/projects/{id}/import         {sample_ids}
GET  /api/annotation/projects/{id}/stats
POST /api/annotation/projects/{id}/auto-annotate  {model_name,confidence_threshold,sample_ids}
GET  /api/annotation/auto-annotate/{task_id}
POST /api/annotation/projects/{id}/export         {include_unreviewed_auto}
POST /api/annotation/webhook                      [由 LS 调用，不经前端]
GET  /api/health
```

## 五、下游模块注意事项

- ML Backend 接收的 task URL 是 `http://localhost:9000/...`（MINIO_PUBLIC_URL），需在 ML Backend 内部转换为 `http://minio:9000/...`
- 所有 ML Backend 必须实现 `POST /predict` 接受 `{tasks, model_version, params}` 并返回 `{results: [...]}`
- augmentation 服务创建增强样本写入 augmented_samples 表时，GAN 样本 annotation_id=null，status=uploaded，**不应**被 annotation 服务直接导入

## 启动说明片段

**前置条件**：
1. PostgreSQL healthy
2. MinIO healthy（raw-data / processed-data 已设 public-read，见 init_buckets.sh）
3. Label Studio 已启动并完成初始化
4. `.env` 中 `LABEL_STUDIO_API_TOKEN` 已填写真实 Token

**启动命令**：
```bash
docker compose up -d annotation
# 或本地：
conda activate D:/Projects/AIplatform/.envs/annotation
cd services/annotation
uvicorn main:app --host 0.0.0.0 --port 8001
```

**验证方法**：
```bash
curl http://localhost:8001/api/health
curl http://localhost:8001/api/annotation/projects   # 需 LS Token 有效
```

**常见问题**：
- `401 Unauthorized` → LABEL_STUDIO_API_TOKEN 未配置或已过期
- Webhook 未触发 → 检查 LS 中项目的 webhook 配置是否指向 `http://annotation:8001/api/annotation/webhook`
