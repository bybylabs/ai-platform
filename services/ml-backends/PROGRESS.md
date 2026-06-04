# ml-backends 服务组开发进度

## 一、已完成功能清单

### image-annotator（:9101）
| 文件 | 功能 |
|---|---|
| predictor.py | SAHI + YOLOv8n，URL 内外转换，asyncio.to_thread，返回 LS rectanglelabels |
| main.py | GET /health + POST /predict，lifespan 加载模型 |
| download_weights.sh | 下载 YOLOv8n COCO 预训练权重 |
| tests/test_predict.py | 接口格式验证（8个测试用例），百分比坐标范围校验 |

### video-annotator（:9102）
| 文件 | 功能 |
|---|---|
| predictor.py | YOLOv8n + ByteTrack，下载视频→逐帧跟踪→关键帧（每5帧），返回 LS videorectangle sequence |
| main.py | GET /health + POST /predict |
| download_weights.sh | 下载 YOLOv8n COCO 预训练权重 |
| tests/test_predict.py | 接口格式验证（8个测试用例），sequence 字段校验 |

### radar-annotator（:9103）
| 文件 | 功能 |
|---|---|
| predictor.py | YOLOv8n（无 SAHI），MinIO 下载图像，强制转 RGB，返回 LS rectanglelabels |
| main.py | GET /health + POST /predict（默认置信度 0.3） |
| download_weights.sh | 下载 YOLOv8n COCO 预训练权重 |
| tests/test_predict.py | 接口格式验证（7个测试用例） |

### gan-augmentor（:9104）
| 文件 | 功能 |
|---|---|
| generator.py | ResNet 生成器架构（与 junyanz 官方权重兼容），CycleGAN 推理 |
| inferencer.py | 权重存在→CycleGAN 推理；不存在→PIL 色彩变换降级（演示流程保持完整） |
| storage.py | MinIO 下载/上传（augmented-data bucket） |
| main.py | GET /health（含权重模式状态）+ POST /generate |
| download_weights.sh | 下载 junyanz 预训练权重（horse2zebra 等作演示替代） |
| tests/test_predict.py | 接口格式验证（8个测试用例） |

## 二、关键设计决策

1. **URL 内外转换统一方案**：task 中的 `MINIO_PUBLIC_URL`（localhost:9000）→ `minio_endpoint`（minio:9000），raw-data/processed-data 设为 public-read
2. **权重缺失降级**：YOLOv8n 不存在时 ultralytics 自动下载；CycleGAN 不存在时 PIL 降级（服务不崩溃）
3. **测试全部 mock**：不依赖真实模型和 MinIO，用 `sys.modules` 注入 mock 模块验证接口格式
4. **关键帧策略（video-annotator）**：每 5 帧一个关键帧，LS 自动插值，与 LS 的"补帧"功能对接
5. **gan-augmentor 与 augmentation 服务解耦**：augmentor 只负责推理+上传，不写 DB；augmentation 服务负责写 DB 记录

## 三、遗留问题

- YOLOv8n COCO 预训练权重在雷达图像上精度极低，生产必须微调
- CycleGAN junyanz 权重与 day2night/clear2rain/clear2fog 语义不匹配（仅演示流程）
- video-annotator 视频下载到内存再写临时文件，大视频需流式处理
- ByteTrack 跟踪器在每次 predict 调用时重新初始化，跨任务没有跟踪状态持久化

## 四、对外实际接口

**image/video/radar-annotator（LS ML Backend 协议）**：
```
GET  /health    → {"status":"UP","model_loaded":bool}
POST /predict   → {"tasks":[...]} → {"results":[...]}
```

**gan-augmentor（自定义协议）**：
```
GET  /health    → {"status":"UP","available_styles":[...],"weights_mode":{...}}
POST /generate  → {"image_paths":[...],"style":"...","generate_count":1}
             → {"code":0,"data":{"generated_paths":[...],"count":int,"style":"..."}}
```

## 五、下游模块注意事项

- **augmentation 服务**调用 gan-augmentor 时，image_paths 格式为 `bucket/year/month/file.jpg`（与 DB raw_path 字段格式相同），gan-augmentor 内部转换为 MinIO bucket/object_name
- **annotation 服务**调用 ML Backend 时的 task data 字段：image-annotator/radar-annotator 用 `image`，video-annotator 用 `video`
- 替换模型后必须运行 `pytest tests/` 验证接口格式兼容性

## 启动说明片段

**前置条件**：MinIO healthy（raw-data/processed-data public-read）；**必须先运行 download_weights.sh**

**启动命令**：
```bash
# 先下载权重（每个服务各一次）
bash services/ml-backends/image-annotator/download_weights.sh
bash services/ml-backends/video-annotator/download_weights.sh
bash services/ml-backends/radar-annotator/download_weights.sh
bash services/ml-backends/gan-augmentor/download_weights.sh  # 可选

# Docker 构建和启动
docker compose build image-annotator video-annotator radar-annotator gan-augmentor
docker compose up -d image-annotator video-annotator radar-annotator gan-augmentor
```

**验证方法**：
```bash
curl http://localhost:9101/health   # image-annotator
curl http://localhost:9102/health   # video-annotator
curl http://localhost:9103/health   # radar-annotator
curl http://localhost:9104/health   # gan-augmentor
```

**运行测试**：
```bash
pip install pytest pytest-asyncio httpx
pytest services/ml-backends/image-annotator/tests/ -v
pytest services/ml-backends/video-annotator/tests/ -v
pytest services/ml-backends/radar-annotator/tests/ -v
pytest services/ml-backends/gan-augmentor/tests/ -v
```

**常见问题**：
- `ModuleNotFoundError` → 确保在对应服务目录下运行，或将服务根目录加入 PYTHONPATH
- CycleGAN 权重加载失败 → 检查 state_dict 格式是否与 generator.py 的 ResnetGenerator 兼容（ngf=64, n_blocks=9, InstanceNorm2d）
- video-annotator 处理慢 → 视频下载到临时文件需时间，大视频（>100MB）可能超时
