# frontend 模块说明

## 职责

统一前端门户，React 18 + TypeScript + Ant Design 5.x，覆盖平台全部功能页面。

## 目录结构

```
frontend/
├── index.html
├── package.json
├── tsconfig.json
├── tsconfig.node.json
├── vite.config.ts          # Vite 配置（/api 代理到 gateway:8000，WebSocket 代理）
├── public/
│   └── favicon.svg
└── src/
    ├── main.tsx            # 应用入口
    ├── App.tsx             # 主题（ConfigProvider）+ 路由（BrowserRouter/Routes）
    ├── types/
    │   └── index.ts        # 全局 TypeScript 类型定义
    ├── services/           # API 请求层（统一经过 gateway:8000）
    │   ├── http.ts         # axios 实例 + 响应拦截 + 工具函数
    │   ├── samples.ts      # 样本管理 API
    │   ├── radar.ts        # 雷达预处理 API
    │   ├── annotation.ts   # 数据标注 API
    │   ├── augmentation.ts # 数据增强 API
    │   ├── datasets.ts     # 样本集管理 API
    │   ├── training.ts     # 训练管理 API
    │   └── system.ts       # 系统健康 API
    ├── store/              # Zustand 全局状态
    │   ├── globalStore.ts  # 系统健康状态 + 轮询
    │   └── trainingStore.ts# 训练日志 WebSocket + 指标 + 实时状态
    ├── components/
    │   └── layout/
    │       ├── AppLayout.tsx  # 整体布局（Sider + Content）
    │       ├── TopBar.tsx     # 顶部栏（Logo + 健康状态指示 + 通知图标）
    │       ├── SideNav.tsx    # 侧边导航（折叠 220px/64px）
    │       └── PageShell.tsx  # 页面标题区域复用组件
    └── pages/
        ├── upload/UploadPage.tsx
        ├── radar/RadarPreprocessPage.tsx
        ├── annotation/AnnotationPage.tsx
        ├── augmentation/AugmentationPage.tsx
        ├── datasets/DatasetsPage.tsx
        ├── training/
        │   ├── BuildPage.tsx
        │   ├── JobsPage.tsx
        │   ├── EvaluatePage.tsx
        │   ├── CompressPage.tsx
        │   ├── DeployPage.tsx
        │   ├── InferPage.tsx
        │   └── ModelsPage.tsx
        └── system/StatusPage.tsx
```

## 路由表

| 路径 | 页面组件 | 说明 |
|---|---|---|
| `/upload` | UploadPage | 数据上传 |
| `/radar` | RadarPreprocessPage | 雷达预处理 |
| `/annotation` | AnnotationPage | 数据标注（含 Label Studio iframe） |
| `/augmentation` | AugmentationPage | 数据增强 |
| `/datasets` | DatasetsPage | 样本集管理（含 FiftyOne iframe） |
| `/training/build` | BuildPage | 模型构建 |
| `/training/jobs` | JobsPage | 训练任务（含 WebSocket 实时日志） |
| `/training/evaluate` | EvaluatePage | 模型测试 |
| `/training/compress` | CompressPage | 模型轻量化 |
| `/training/deploy` | DeployPage | 模型部署 |
| `/training/infer` | InferPage | 推理应用 |
| `/training/models` | ModelsPage | 模型管理 |
| `/system/status` | StatusPage | 服务状态（已实现） |

## 开发规范

- 所有 API 请求通过 `services/*.ts` 中的函数，禁止在组件内直接调用 axios
- 禁止在组件内硬编码服务端口，统一通过 `/api/...` 路径（Vite proxy 代理到 gateway）
- 所有界面文字使用中文
- 主色 `#FF9D00`，样式遵循 `docs/frontend-design.md`
- 各页面开发前必读 `docs/frontend-design.md` 对应页面规范
- 状态管理：轻量状态用 `useState`，跨组件共享用 Zustand store
- 页面骨架用 `<PageShell title="..." description="...">` 包裹
- 训练实时日志使用 `useTrainingStore` 中的 `connectToJob`/`disconnectFromJob`

## Ant Design 主题关键值

| Token | 值 |
|---|---|
| colorPrimary | #FF9D00 |
| colorBgLayout | #F9FAFB |
| colorBgContainer | #FFFFFF |
| colorBorder | #E5E7EB |
| borderRadius | 8 |

## 启动说明

**前置条件**：Node.js 18+，依赖已安装（`npm install`）

**开发启动**：
```bash
cd frontend
npm run dev
# 访问 http://localhost:3000
```

**生产构建**：
```bash
npm run build
# 产物在 dist/ 目录，部署为 Nginx 静态服务
```

**验证方法**：
1. 打开 http://localhost:3000，应跳转到 /upload 页面
2. 侧边栏 13 个导航项均可点击跳转
3. http://localhost:3000/system/status 可实时查看各服务健康状态

**常见问题**：
- `Cannot find module '@/...'` → 确认 tsconfig.json 中 baseUrl 和 paths 配置正确
- API 请求 CORS 报错 → 确认 vite.config.ts proxy 配置正确，或 gateway 已启动
- antd 样式未应用 → 确认 App.tsx 中 ConfigProvider 包裹了整个应用
