# annotation 服务模块说明

## 职责
作为 Label Studio 的适配层，封装 LS API，对外暴露平台统一接口。

- **项目管理**：创建 LS 项目（动态生成 XML label config）、存映射关系到 DB
- **样本导入**：将 MinIO 文件 URL 以 LS Task 格式导入项目，支持图像/视频/雷达（用 processed_path）
- **自动标注**：调用对应 ML Backend /predict，将结果写入 LS 作为 Prediction（预标注）
- **Webhook 接收**：接收 LS 标注完成事件，解析结果写 annotations 表，更新 sample status=annotated
- **导出**：手动同步 LS 中的所有 Annotation 到平台 DB（webhook 的兜底方案）

## 目录结构
```
annotation/
├── main.py
├── config.py
├── database.py
├── models.py               # Sample(读/改)、LabelStudioProject、Annotation(写)
├── label_studio_client.py  # httpx 封装 LS REST API
├── label_configs.py        # 动态生成 XML label config
├── task_store.py           # 内存自动标注任务追踪
├── response.py
├── label_configs/          # XML 模板参考文件
└── routers/
    ├── projects.py
    ├── auto_annotate.py
    ├── export.py
    └── webhook.py
```

## 关键约定
- LS 内部整数 project_id/task_id/annotation_id 不对外暴露，均转换为平台 UUID
- 样本导入 LS 的 URL 格式：`{MINIO_PUBLIC_URL}/{raw_path}` (图像/视频) 或 `{MINIO_PUBLIC_URL}/{processed_path}` (雷达)
  - MinIO raw-data / processed-data bucket 已设置 public-read，不需要鉴权
- Webhook URL（LS 调我们）：`http://annotation:8001/api/annotation/webhook`（容器内可达）
- 标注类型：webhook 收到的全部标记为 manual；auto-annotate 写的是 Prediction，不直接写 Annotation
- labels_summary 从 LS result 中聚合：{"cat": 3, "dog": 1}
