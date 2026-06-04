# frontend 开发进度（Session 3）

## 一、已完成功能清单

| 文件 | 功能 |
|---|---|
| package.json | React 18 + Ant Design 5.x + Zustand + Recharts + Axios + React Router v6 依赖 |
| vite.config.ts | Vite 构建配置；`/api` 代理到 gateway:8000；WebSocket 代理 |
| tsconfig.json / tsconfig.node.json | TypeScript 配置，`@/` 路径别名 |
| index.html | Inter 字体引入，根挂载 |
| src/main.tsx | React 应用入口 |
| src/App.tsx | ConfigProvider（橙黄主题 Token，依据 frontend-design.md）+ BrowserRouter + 13 条懒加载路由 |
| src/types/index.ts | 全量 TypeScript 类型定义（Sample / Annotation / RadarTask / Dataset / ModelArtifact / TrainingJob / WsMessage / HealthStatus 等） |
| src/services/http.ts | axios 实例；响应拦截（统一 code≠0 弹 antd message.error）；apiGet/Post/Patch/Delete/Upload；createWebSocket |
| src/services/samples.ts | 样本管理 API（upload/list/get/delete/addTags/removeTags/search） |
| src/services/radar.ts | 雷达预处理 API（preprocess/getTaskStatus/getProcessTypes） |
| src/services/annotation.ts | 标注 API（listProjects/createProject/importSamples/autoAnnotate/getAutoAnnotateStatus/exportAnnotations/getProjectStats） |
| src/services/augmentation.ts | 增强 API（listOperations/preview/startBatch/getBatchStatus） |
| src/services/datasets.ts | 样本集管理 API（create/list/get/getBrowseUrl/addSamples/filterSamples/createSubset/export/getExportStatus） |
| src/services/training.ts | 训练管理全量 API（模型库/配置/训练/评估/压缩/部署/推理/模型列表/实验记录） |
| src/services/system.ts | 系统健康 API（getHealth） |
| src/store/globalStore.ts | Zustand：系统健康状态 + 60s 轮询 |
| src/store/trainingStore.ts | Zustand：WebSocket 连接/断开/消息解析；实时指标 MetricPoint[]；实时日志（最多 500 条） |
| src/components/layout/AppLayout.tsx | 整体布局：固定顶栏 56px + 可折叠侧边栏 220px/64px + 内容区 |
| src/components/layout/TopBar.tsx | 平台 Logo、服务健康小圆点（汇总状态）、通知图标；页面加载时触发健康检查 |
| src/components/layout/SideNav.tsx | 3 分组 13 项菜单；路由路径联动激活高亮 |
| src/components/layout/PageShell.tsx | 统一页面标题区域（title + description + extra slot） |
| src/pages/upload/UploadPage.tsx | 模态选择（图像/视频/雷达）；拖拽上传；样本列表（缩略图/模态标签/状态标签/删除）；preprocessing 状态自动轮询 |
| src/pages/radar/RadarPreprocessPage.tsx | 雷达样本列表；STFT/RD 参数配置（窗口/重叠/色图/bins）；任务提交；任务记录 + 结果图预览；轮询 |
| src/pages/annotation/AnnotationPage.tsx | 标注项目列表（进度条）；新建项目弹窗（模态/任务类型/类别）；导入样本弹窗；自动标注进度轮询；导出到平台；Label Studio iframe 嵌入（工具栏含统计） |
| src/pages/augmentation/AugmentationPage.tsx | 操作库动态加载（按模态过滤）；Pipeline 步骤增删 + 参数动态控件；增强预览对比（原始 vs 增强图）；批量任务提交 + 进度轮询；GAN 样本需重新标注提示 |
| src/pages/datasets/DatasetsPage.tsx | 数据集 CRUD 弹窗；FiftyOne iframe 嵌入（切换数据集自动加载 browse_url）；统计面板（总数/划分/标注率/类别分布色条）；导出弹窗（格式/版本名/轮询）；构建子集弹窗（标签/状态/划分筛选） |
| src/pages/training/BuildPage.tsx | 模型库卡片展示（任务类型筛选）；选中模型自动填充默认超参；完整超参表单（epochs/lr/batch/imgsz/optimizer/warmup/scheduler/早停）；保存配置返回 config_id |
| src/pages/training/JobsPage.tsx | 任务列表；启动训练弹窗（config_id / version_id 输入）；WebSocket 实时连接（useTrainingStore）；Recharts 折线图（自动渲染所有指标键）；等宽暗色日志区（自动滚动到底）；停止任务 |
| src/pages/training/EvaluatePage.tsx | 评估提交（artifact_id + version_id）；轮询结果；mAP50/mAP75/P/R 指标卡；各类别 AP；评估可视化图 |
| src/pages/training/CompressPage.tsx | 量化/剪枝/蒸馏（蒸馏前端拦截 + 提示开发中）；INT8 校准数据集条件显示；轮询结果；原始 vs 压缩对比卡片（大小/延迟差值颜色标注） |
| src/pages/training/DeployPage.tsx | 部署表单（artifact_id + instance_name）；实例列表（状态/端口/端点）；停止确认弹窗；部署成功提示 |
| src/pages/training/InferPage.tsx | 图像上传预览；实例名称输入；推理提交；可视化结果图；检测框列表（置信度颜色分级） |
| src/pages/training/ModelsPage.tsx | Tabs：模型制品列表（状态管理 Select）+ 实验记录对比表格；统计卡片；类型/状态筛选 |
| src/pages/system/StatusPage.tsx | 4 组 15 个服务健康状态（Badge + 颜色文字）；刷新按钮 |

## 二、关键设计决策

1. **所有请求经 Vite proxy**：`/api` → `http://localhost:8000`，前端代码中无任何硬编码服务端口，符合"禁止前端直连微服务"约定。WebSocket 同理走 proxy。

2. **训练日志 WebSocket 状态抽离到 Zustand**（`trainingStore`）：避免 JobsPage 卸载后连接断开，且多组件可共享日志数据。

3. **懒加载 + Suspense**：所有 13 个页面用 `React.lazy` 异步加载，初始 bundle 仅含 AppLayout 和路由声明，页面首次打开时再加载对应 chunk。

4. **健康检查 60s 轮询**：在 TopBar 组件 `useEffect` 启动，存入 globalStore，StatusPage 读取同一份状态，避免重复请求。

5. **增强操作参数动态渲染**：`ParamControl` 组件根据 `params_schema.type` 自动渲染 Select / Slider / InputNumber，无需为每个操作硬编码控件。

6. **JobsPage 任务列表**：后端无 `GET /api/training/jobs`（列表）接口，改用 `GET /api/training/experiments` 作为替代，将实验记录映射为 job 格式展示。这是偏离 api-spec.md 的地方，需要后续补充后端接口或调整前端逻辑。

7. **DeployPage 实例列表**：后端同样无 `GET /api/training/deploy`（列表）接口，当前会话内实例通过前端内存维护（`useState`），刷新页面后丢失。演示阶段可接受。

## 三、遗留问题（真实遗留）

| 问题 | 影响 | 建议修复方向 |
|---|---|---|
| 训练任务列表无专用接口 | JobsPage 列表依赖 `/api/training/experiments`，job_id 映射不完整，缺少 started_at/finished_at | 在 training-manager 补充 `GET /api/training/jobs` 列表接口，或前端改为手动记录启动过的 job_id |
| 部署实例列表无专用接口 | DeployPage 刷新后实例消失 | 在 training-manager 补充 `GET /api/training/deploy`（列表）接口 |
| 标注页 iframe 跨域 | Label Studio 默认 `X-Frame-Options: SAMEORIGIN`，不配置环境变量则 iframe 显示失败 | docker-compose 中必须设置 `LABEL_STUDIO_SESSION_COOKIE_SAMESITE=None` 等变量（见 architecture.md 2.4 节） |
| FiftyOne iframe 跨域 | FiftyOne App `:5151` 可能设置 frame-ancestors 限制 | 启动 FiftyOne 时传入 `--config-filepath` 或环境变量允许嵌入 |
| 训练脚本未实现 | JobsPage 启动训练后，backend 会立即失败（training-manager PROGRESS.md 中已记录） | 实现 `scripts/train_yolo.py` 和 `scripts/train_cls.py`，按 `__METRIC__` 协议输出 |

## 四、启动说明片段

**前置条件**：Node.js 18+，已在 `frontend/` 目录执行 `npm install`

**开发启动**：
```bash
cd frontend
npm run dev
# 访问 http://localhost:3000
# 自动代理 /api → gateway:8000
```

**生产构建**：
```bash
npm run build
# 产物在 dist/，部署为 Nginx 静态服务
```

**验证方法**：
1. 打开 `http://localhost:3000` → 自动跳转 `/upload`，侧边栏正常渲染
2. 访问 `/system/status` → 显示 15 个服务健康状态（未启动服务显示「未知」）
3. 网络面板中所有 API 请求应发到 `localhost:3000/api/...`，由 Vite proxy 转发

**常见问题**：
- `白屏 / Cannot find module` → 确认 `npm install` 已执行
- Label Studio iframe 空白 → 检查 docker-compose 中 Label Studio 跨域环境变量
- FiftyOne iframe 显示 `Refused to frame` → 检查 FiftyOne App 的 frame-ancestors 配置
- WebSocket 连接失败 → 确认 gateway 支持 WebSocket 升级（FastAPI + uvicorn 默认支持）
