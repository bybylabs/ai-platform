# augmentation 服务开发进度

## 一、已完成功能清单

| 文件 | 功能 |
|---|---|
| config.py | pydantic-settings 读取 .env，含 gan_augmentor_url |
| database.py | async SQLAlchemy engine + get_db |
| models.py | Sample/Annotation（只读）、AugmentedSample（写）、DatasetSample（只读）|
| response.py | 统一响应格式 ok() / err() |
| storage.py | MinIO 上传/下载/预签名 URL 封装；split_path/download_from_path 工具函数 |
| operations.py | 增强操作注册表，19 个操作（6 几何 / 5 颜色 / 3 噪声 / 4 模糊 / 1 GAN） |
| transform_utils.py | LS rectanglelabels ↔ Albumentations PASCAL_VOC bbox 互转；build_albumentations_transform；build_replay_compose |
| image_augmentor.py | 顺序执行 pipeline，几何变换时调用 transform_annotation 同步坐标 |
| video_augmentor.py | 逐帧处理 + A.ReplayCompose 保持帧间参数一致；输出 mp4 |
| task_store.py | 内存任务追踪（task_id → BatchTask），重启后丢失 |
| routers/operations.py | GET /api/augmentation/operations，支持按 modality 过滤 |
| routers/preview.py | POST /api/augmentation/preview，预览图存 inference-results/preview/ |
| routers/batch.py | POST /api/augmentation/batch（后台任务）；GET 查询进度 |
| main.py | FastAPI app + CORS |
| Dockerfile | python:3.10-slim + libgl1 |
| requirements.txt | 含 albumentations 1.4.18 + opencv-python-headless |

## 二、关键设计决策

1. **标注坐标变换**：仅支持 rectanglelabels（矩形框）自动变换，polygonlabels 等复杂类型直接保留（实际项目若需要可扩展）。
2. **视频模态禁用几何变换操作**：`horizontal_flip`、`vertical_flip`、`rotate`、`affine`、`perspective`、`random_resized_crop` 的 `modality` 均不含 `"video"`。原因：LS videorectangle 标注是多帧时间序列 bbox，几何变换后标注坐标无法自动同步，强行增强会产生坐标错位的脏数据。`GET /api/augmentation/operations?modality=video` 返回的列表天然不包含这些操作，前端不会展示。
3. **GAN 步骤与规则步骤并存**：同一 pipeline 可以混用规则步骤和 gan_generate；规则步骤先处理图像，GAN 步骤额外调用 gan-augmentor（基于原图，非规则增强后的图）。
4. **AugmentedSample annotation_transform 字段**：几何变换后，transformed_content 写入此字段，便于 dataset-manager 在同步 FiftyOne 时直接读取变换后坐标（省去重新调用 LS API）。
5. **batch 任务 source type=dataset**：直接读 dataset_samples 表（同一 PostgreSQL），与"服务间不直接访问数据库"规范有轻微偏离，原因是 dataset-manager 未开发完成时无法通过 HTTP API 获取样本列表；下一步可改为调用 dataset-manager 的过滤接口。
6. **RandomResizedCrop 参数**：Albumentations v1.4 中 RandomResizedCrop 需要 height/width，`build_albumentations_transform` 接收 img_w/img_h 参数并透传，已正确处理。

## 三、遗留问题

- 批量任务内存存储，重启丢失，生产环境应改为 Redis 或 PostgreSQL（演示原型可接受）。
- GAN 步骤失败时仅打 warning 继续（设计决策：批量任务单条失败不中断全批）。
- 视频增强编码使用 ffmpeg-python 重编码为 H.264，需 Dockerfile 安装 ffmpeg（已配置）。

## 四、对外实际接口

```
GET  /api/augmentation/operations                 ?modality={image|video|radar}
POST /api/augmentation/preview                    {sample_id, pipeline}
POST /api/augmentation/batch                      {source, pipeline, repeat_count, output_tag}
GET  /api/augmentation/batch/{task_id}
GET  /api/health
```

### 操作 name 完整列表

**几何（annotation_handling=transform）**：horizontal_flip, vertical_flip, rotate, affine, perspective, random_resized_crop

**颜色（annotation_handling=copy）**：brightness_contrast, hue_saturation_value, rgb_shift, clahe, random_gamma

**噪声（annotation_handling=copy）**：gaussian_noise, iso_noise, multiplicative_noise

**模糊（annotation_handling=copy）**：gaussian_blur, motion_blur, median_blur, jpeg_compression

**生成（annotation_handling=none）**：gan_generate

## 五、下游模块（dataset-manager）注意事项

- `augmented_samples.annotation_id` 非空 → 该增强样本已继承标注，可直接加入数据集
- `augmented_samples.annotation_transform.transformed_content` → 几何变换后的 LS 格式坐标，同步 FiftyOne 时直接使用，不需要再查 annotations 表
- `augmented_samples.status=uploaded` → GAN 生成样本，必须先完成标注才能加入数据集（与 dataset-manager 的 GAN 样本拒绝逻辑对应）

## 启动说明片段

**前置条件**：
1. PostgreSQL healthy
2. MinIO healthy（augmented-data 和 inference-results bucket 已创建，见 init_buckets.sh）
3. gan-augmentor:9104 已启动（批量 GAN 增强时需要，其他功能无此依赖）

**启动命令**：
```bash
# Docker
docker compose build augmentation
docker compose up -d augmentation

# 本地开发（先创建 conda 环境）
conda create --prefix D:/Projects/AIplatform/.envs/augmentation python=3.10
conda activate D:/Projects/AIplatform/.envs/augmentation
pip install -r services/augmentation/requirements.txt
cd services/augmentation
uvicorn main:app --host 0.0.0.0 --port 8003 --reload
```

**验证方法**：
```bash
# 健康检查
curl http://localhost:8003/api/health

# 获取所有增强操作
curl "http://localhost:8003/api/augmentation/operations?modality=image"

# 通过 gateway 代理（8000 端口）
curl "http://localhost:8000/api/augmentation/operations?modality=image"
```

**常见问题**：
- `ImportError: libGL.so.1` → Dockerfile 已安装 libgl1，本地开发需安装 opencv-python-headless（非 opencv-python）
- `RandomResizedCrop ValueError` → 在 transform_utils.py 的 `random_resized_crop` lambda 中传入具体 height/width
- GAN 增强超时 → gan-augmentor 未启动或权重模式为降级模式，检查 `curl http://localhost:9104/health`
