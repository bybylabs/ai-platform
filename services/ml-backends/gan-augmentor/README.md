# gan-augmentor — GAN 增强服务

使用 **CycleGAN** 做图像风格迁移（场景增强），支持：
- `day2night`：白天 → 夜晚
- `clear2rain`：晴天 → 雨天
- `clear2fog`：晴天 → 雾天

**注意**：此服务使用自定义 HTTP 协议，不是 Label Studio ML Backend 协议。

## 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | /health | 健康检查，含权重模式（cyclegan/pil_fallback） |
| POST | /generate | 批量生成增强图像，写入 MinIO augmented-data |

## 降级模式

**无需权重即可启动**（PIL 色彩变换降级模式）：
- 服务正常启动，接口正常响应
- 生成结果为 PIL 色彩变换效果（而非真实 GAN 生成），仅用于演示流程

## 权重准备（可选，获得真实 GAN 效果）

### 方式一：下载 junyanz 官方预训练权重（演示用替代，语义近似）

```bash
bash download_weights.sh
```

下载内容（作为演示替代，非精确对应）：
- day2night ← horse2zebra
- clear2rain ← apple2orange
- clear2fog ← summer2winter_yosemite

### 方式二：使用自训练权重（生产推荐）

在业务数据集上训练 CycleGAN，将生成器权重放置：
```
weights/
├── day2night/G_AB.pth
├── clear2rain/G_AB.pth
└── clear2fog/G_AB.pth
```

权重格式需与 `generator.py` 中的 `ResnetGenerator`（ngf=64, n_blocks=9）兼容。

## 构建 Docker 镜像

```bash
# 权重可选，无权重时自动降级
docker compose build gan-augmentor
```

## 本地开发运行

```bash
conda create --prefix d:/Projects/AIplatform/.envs/gan-augmentor python=3.10
conda activate d:/Projects/AIplatform/.envs/gan-augmentor
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 9104
```

## 运行测试

```bash
pip install pytest pytest-asyncio httpx
pytest tests/ -v
```

## GAN 生成样本的标注要求

GAN 生成的样本不继承原始标注（因域变换导致标注坐标失效），
`augmentation` 服务写入 DB 时 `annotation_id=null`，需重新标注后才能加入训练集。
