# CLAUDE.md — AI 数据平台项目根指令

> 本文件是 Claude Code 的主要上下文文件，每次启动新会话必须优先读取。
> 修改任何模块之前先确认本文件中的约定，避免破坏跨模块接口。

---

## 项目概述

**项目名称**：AI 数据与训练管理平台（ai-platform）

**项目目标**：面向图像、视频、雷达回波信号三种模态的 AI 开发全流程平台，覆盖样本集构建（标注、增强、管理）和模型训练管理（构建、训练、测试、轻量化、部署、应用、管理）两大阶段，以演示流程跑通为首要目标。

**开发阶段**：演示原型，不考虑用户权限体系、多租户等工程化问题。

**开发语言约定**：
- 代码注释：中文
- 变量/函数/类命名：英文
- 文档：中文
- API 路径：英文小写+下划线

---

## 目录结构

```
{项目根目录}/                          # 可放 D:/ai-platform/ 或 Linux 下任意路径
├── CLAUDE.md                          # 本文件，项目根指令
├── docker-compose.yml                 # 总编排文件
├── docker-compose.gpu.yml             # GPU 扩展配置（AutoDL/Linux 部署时叠加使用）
├── .env                               # 全局环境变量（不提交 git）
├── .env.example                       # 环境变量模板（提交 git）
├── .gitattributes                     # 行尾符统一配置（必须存在）
├── docs/
│   ├── architecture.md                # 系统架构设计
│   ├── api-spec.md                    # API接口规范
│   ├── database-design.md             # 数据库设计
│   ├── data-flow.md                   # 数据流与启动配置（含完整docker-compose）
│   ├── algorithm-models.md            # 算法模型规范文档
│   └── frontend-design.md             # 前端设计规范
├── frontend/
│   ├── CLAUDE.md
│   ├── src/
│   │   ├── pages/
│   │   ├── components/
│   │   ├── services/
│   │   └── store/
│   └── package.json
├── services/
│   ├── gateway/
│   │   └── CLAUDE.md
│   ├── annotation/
│   │   └── CLAUDE.md
│   ├── radar-preprocess/
│   │   └── CLAUDE.md
│   ├── augmentation/
│   │   └── CLAUDE.md
│   ├── dataset-manager/
│   │   └── CLAUDE.md
│   ├── training-manager/
│   │   └── CLAUDE.md
│   └── ml-backends/                   # 自动标注算法模型服务
│       ├── image-annotator/           # 图像自动标注（YOLOv8 + SAHI）
│       ├── video-annotator/           # 视频自动标注（YOLOv8 + ByteTrack）
│       ├── radar-annotator/           # 雷达图像自动标注（YOLOv8）
│       └── gan-augmentor/             # GAN 增强服务（CycleGAN 推理）
└── infra/
    ├── postgres/
    │   └── init.sql
    └── minio/
        └── init_buckets.sh
```

---

## 技术栈总览

| 层次 | 技术选型 | 版本约定 |
|---|---|---|
| 统一前端 | React + TypeScript + Ant Design | React 18, AntD 5.x |
| 状态管理 | Zustand | latest |
| 各服务后端 | FastAPI + Python | Python 3.10, FastAPI 0.110+ |
| ORM | SQLAlchemy 2.0 | async 模式 |
| 数据库 | PostgreSQL | 15 |
| 对象存储 | MinIO | latest |
| 标注工具 | Label Studio | latest，iframe 嵌入 |
| 样本集管理 | FiftyOne | latest（需配套 MongoDB，iframe 直接暴露端口） |
| 实验追踪 | MLflow | 2.x |
| 模型轻量化 | ONNX Runtime + onnxmltools + torch.nn.utils.prune | latest |
| 容器编排 | Docker Compose v2 | — |
| 视频转码 | FFmpeg | 系统级，集成在 gateway 镜像中 |
| 图像自动标注 | YOLOv8n + SAHI | ultralytics + sahi |
| 视频自动标注 | YOLOv8n + ByteTrack | ultralytics + boxmot |
| 雷达自动标注 | YOLOv8n | ultralytics |
| GAN 增强 | CycleGAN（预训练推理） | pytorch |
| 包管理（Python） | conda + pip（本地开发） / Docker（部署） | conda 环境统一建在 `.envs/` 目录下 |

---

## 服务端口分配

| 服务 | 容器内端口 | 宿主机映射端口 |
|---|---|---|
| 前端 React 开发服务器 | 3000 | 3000 |
| 主网关（gateway） | 8000 | 8000 |
| 标注服务适配层 | 8001 | 8001 |
| Label Studio 本体 | 8080 | 8080 |
| 雷达预处理服务 | 8002 | 8002 |
| 数据增强服务 | 8003 | 8003 |
| 样本集管理服务 | 8004 | 8004 |
| FiftyOne App | 5151 | 5151 |
| 训练管理服务 | 8005 | 8005 |
| MLflow UI | 5000 | 5000 |
| PostgreSQL | 5432 | 5432 |
| MongoDB（FiftyOne 依赖） | 27017 | 27017 |
| MinIO API | 9000 | 9000 |
| MinIO 控制台 | 9001 | 9001 |
| ML Backend 图像自动标注 | 9101 | 9101 |
| ML Backend 视频自动标注 | 9102 | 9102 |
| ML Backend 雷达自动标注 | 9103 | 9103 |
| GAN 增强服务 | 9104 | 9104 |
| 推理服务容器（动态分配） | 8080 | 18001 起递增 |

---

## 全局 API 约定

所有后端服务遵循统一响应格式：

```json
{ "code": 0, "message": "success", "data": {} }
```

错误时：

```json
{ "code": 4001, "message": "错误描述", "data": null }
```

- 所有时间字段使用 ISO 8601 格式，UTC 时间
- 分页参数统一用 `page`（从 1 开始）和 `page_size`（默认 20）
- 文件上传统一走 MinIO，接口只传 MinIO 对象路径，不直传文件二进制
- 标注项目 ID：对外统一用平台 UUID，Label Studio 内部整数 ID 不对外暴露

---

## 数据模态约定

| 模态 | 原始格式 | 进入标注流程的格式 | 说明 |
|---|---|---|---|
| 图像 | jpg/png/tiff | 原格式直接使用 | — |
| 视频 | mp4/avi/非标多通道 | 标准 mp4（H.264） | 非标格式在上传时由 gateway 调用 FFmpeg 转码，转码结果存 MinIO，标注直接用视频文件 |
| 雷达回波 | .npy/.npz/.mat/自定义（接口预留） | 经预处理服务转为时频图/RD图（png） | 原始数据与生成图像均存储 |

**视频标注说明**：Label Studio 原生支持视频帧级标注，用户在播放器上直接打框，支持关键帧插值补帧、多帧操作、自动标注结果展示供调整。无需预先拆帧，标注以视频文件为单位导入 Label Studio。

---

## 增强样本标注继承规则

| 增强类型 | 标注处理 |
|---|---|
| 几何变换（翻转/旋转/裁剪等） | 自动同步变换标注坐标，增强样本继承变换后的标注（annotation_id 非空） |
| 颜色/噪声/模糊等非几何增强 | 直接继承原始标注，坐标不变（annotation_id 非空） |
| GAN 生成增强 | 不继承标注，生成样本 status=uploaded，需重新标注后才能加入训练数据集 |

---

## 模块间数据衔接规范

**标注 → 样本集管理**：
1. Label Studio 标注完成后，通过 Webhook 通知 annotation 适配层
2. 适配层将标注结果转换为平台统一格式，写入 PostgreSQL annotations 表
3. dataset-manager 从 PostgreSQL 读取标注，同步到 FiftyOne Dataset

**样本集 → 训练管理**：
1. dataset-manager 导出数据集包（COCO/YOLO），写入 MinIO datasets bucket
2. training-manager 从 MinIO 下载数据集包，解压到容器内临时目录
3. subprocess 启动训练脚本，传入解压路径
4. 训练完成，模型文件写回 MinIO models bucket，MLflow 注册版本

**gateway 路由表持久化**：
- 推理服务部署时，路由信息写入 PostgreSQL deployment_instances 表
- gateway 启动时从 deployment_instances 表读取 status=running 的实例，恢复内存路由表
- 避免 gateway 重启后已部署的推理服务失效

---

## 开发顺序约定

1. **infra**（PostgreSQL + MinIO + MongoDB）+ docker-compose 骨架
2. **gateway**（含 samples CRUD、文件上传、FFmpeg 视频转码）
3. **radar-preprocess**
4. **annotation**（适配层 + Label Studio 集成）
5. **ml-backends**（image-annotator → video-annotator → radar-annotator → gan-augmentor）
6. **augmentation**
7. **dataset-manager**（FiftyOne 集成）
8. **training-manager**（训练 → 测试 → 轻量化 → 部署 → 推理）
9. **frontend** 骨架（导航 + 路由）
10. **frontend** 各页面逐模块接入— 每个页面开发前参考 docs/frontend-design.md 中对应页面规范

---

## 跨平台开发规范（Windows → Linux 迁移）

**路径处理禁止硬编码，必须用 pathlib：**
```python
# 禁止
path = base_dir + "/" + filename
path = base_dir + "\\" + filename

# 必须
from pathlib import Path
path = Path(base_dir) / filename
```

**docker-compose 中所有挂载路径使用相对路径：**
```yaml
# 禁止
volumes:
  - D:/ai-platform/infra/postgres:/docker-entrypoint-initdb.d

# 必须
volumes:
  - ./infra/postgres:/docker-entrypoint-initdb.d
```

**项目根目录必须有 `.gitattributes` 文件：**
```
* text=auto eol=lf
*.bat text eol=crlf
```

**GPU 配置分离**：基础 docker-compose.yml 不包含 GPU 配置，GPU 配置写在 `docker-compose.gpu.yml`，Linux/AutoDL 部署时用 `docker-compose -f docker-compose.yml -f docker-compose.gpu.yml up -d` 叠加启动。

---

## 重要约定与禁忌

- **禁止**在 base conda 环境中安装业务依赖
- **conda 环境路径约定**：所有本地开发用的 conda 环境必须建在项目目录下 `D:/Projects/AIplatform/.envs/{env-name}`，使用 `--prefix` 参数，例如：`conda create --prefix D:/Projects/AIplatform/.envs/gateway python=3.10`
- **禁止**在代码、注释、变量名、日志中出现具体业务领域词汇（如"无人机"、"UAV"等），平台定位为通用平台
- **禁止**服务间直接访问对方的数据库表，必须通过 HTTP API
- **禁止**将敏感配置硬编码，统一用 `.env`
- **禁止**前端直接调用微服务端口，所有请求经过 gateway
- **禁止**docker-compose 中使用绝对路径挂载
- **禁止**Python 代码中手动拼接路径字符串，统一用 `pathlib.Path`
- 每次修改数据库 Schema 必须同步更新 `docs/database-design.md`
- 每次新增或修改 API 接口必须同步更新 `docs/api-spec.md`
- Label Studio iframe 嵌入需配置跨域环境变量（见 data-flow.md）

---

## 当前开发阶段任务

- [ ] .gitattributes 初始化
- [ ] infra 基础设施（PostgreSQL + MinIO + MongoDB）
- [ ] docker-compose.yml 骨架 + docker-compose.gpu.yml
- [ ] gateway 服务（samples CRUD + 文件上传 + FFmpeg 转码）
- [ ] radar-preprocess 服务
- [ ] annotation 服务
- [ ] ml-backends（image / video / radar / gan）
- [ ] augmentation 服务
- [ ] dataset-manager 服务
- [ ] training-manager 服务
- [ ] frontend 骨架
- [ ] frontend 各页面接入

---

## Session 交接规范

每当满足以下任一条件时，必须主动提示用户"建议开启新 Session"：
- 对话消息超过 40 条（无论是否完成模块）
- 发现自己开始遗忘之前的约定或重复犯同类错误
- 达到以下预定义的 Session 断点之一（见下表）

## Session 断点表

| Session | 包含内容 | 完成后触发交接 |
|---|---|---|
| Session 1 | infra + docker-compose骨架 + gateway + radar-preprocess + annotation + ml-backends（四个） | ✅ |
| Session 2 | augmentation + dataset-manager + training-manager（全部） | ✅ |
| Session 3 | frontend骨架 + 所有页面接入 | ✅（触发启动手册指令） |

以下情况不触发交接，应继续推进：
- 同一 Session 内的服务之间
- 消息未超过 40 条且未出现遗忘约定的情况下，即使完成了某个服务也继续推进

- 若 Session 2 中 augmentation + dataset-manager 完成后消息数已超过 30 条，
  则在此处触发交接，training-manager 单独作为 Session 3，
  frontend 顺延为 Session 4

提示用户后，在用户确认同意的前提下，按顺序执行以下动作：

**第一步：更新 api-spec.md**
检查本次开发中所有实际实现的接口，与 docs/api-spec.md 对比，
将不一致的地方同步更新到 api-spec.md，并说明改动原因。

**第二步：生成 PROGRESS.md**

生成之前，必须先执行遗留问题核查：
1. 列出本 Session 开发过程中遇到的所有问题
2. 逐一确认每个问题的当前状态：
   - 已修复（在哪个文件的哪一行修复的）
   - 主动决策不修（原因是什么，影响范围是什么）
   - 真实遗留（尚未解决，下个 Session 需要处理）
3. 只有"真实遗留"才写入 PROGRESS.md 的遗留问题章节
4. "已修复"写入已完成功能清单
5. "主动决策不修"写入设计决策章节，说明原因和影响
禁止将已修复的问题和真实遗留混在一起描述。

核查完成后在当前模块目录下生成 PROGRESS.md，内容包括：
1. 已完成功能清单（逐文件说明）
2. 关键设计决策和原因（尤其是偏离文档设计的地方）
3. 遗留问题（仅真实遗留）
4. 当前模块对外的实际接口清单（以实现为准）
5. 下个模块开发时需要特别注意的前置信息

生成 PROGRESS.md 时，必须包含"启动说明片段"一节，
记录本服务的启动前置条件、启动命令和验证方法。

**第三步：生成下一个 Session 的启动指令**
直接输出一段可以复制粘贴的指令，格式如下：

---
请先依次读取以下文件：
- CLAUDE.md
- docs/architecture.md
- docs/api-spec.md
- docs/database-design.md
- docs/algorithm-models.md（如涉及算法模块）
- services/{上一个模块}/PROGRESS.md
- services/{下一个模块}/CLAUDE.md

读取完成后，开始开发 {下一个模块} 服务。
当前开发阶段：{在 CLAUDE.md 开发顺序中的位置}。
第一个任务是：{具体任务描述}。
---

**特殊规则：当前模块为开发顺序中最后一项（frontend 各页面接入）时**，
在完成第一步、第二步、第三步之后，额外执行第四步：

**第四步：生成启动手册启动指令**
直接输出以下可复制粘贴的指令，提示用户开启新 Session 生成启动手册：

---
请依次读取以下文件：
- CLAUDE.md
- services/gateway/PROGRESS.md
- services/radar-preprocess/PROGRESS.md
- services/annotation/PROGRESS.md
- services/ml-backends/image-annotator/PROGRESS.md
- services/ml-backends/video-annotator/PROGRESS.md
- services/ml-backends/radar-annotator/PROGRESS.md
- services/ml-backends/gan-augmentor/PROGRESS.md
- services/augmentation/PROGRESS.md
- services/dataset-manager/PROGRESS.md
- services/training-manager/PROGRESS.md
- frontend/PROGRESS.md

读取完成后，汇总生成 docs/startup-guide.md，内容包括：
环境准备、首次启动步骤、各服务验证方法、常见问题处理。
---

---

## 启动说明片段

本服务启动前置条件：xxx
本服务启动命令：xxx
本服务验证方法：xxx（怎么确认它跑起来了）
常见问题：xxx