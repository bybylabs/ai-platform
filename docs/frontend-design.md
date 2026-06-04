# 前端设计规范文档

> 本文档定义平台统一的视觉风格、布局规范和组件使用规范。
> Claude Code 在开发所有自研前端页面时必须严格遵守本规范。
> 设计参考：Hugging Face 数据平台风格，白底简洁，现代数据平台感。
> 语言要求：所有界面文字、菜单、按钮、标签、提示信息、错误信息全部使用中文。

---

## 一、整体风格定义

**风格关键词**：白底简洁、轻量卡片、柔和边框、数据平台感

**参考设计**：Hugging Face（配色逻辑、卡片风格、间距节奏）

**主题模式**：仅浅色模式，不需要深色模式切换

**嵌入工具主题配置**：
- Label Studio：`LABEL_STUDIO_DEFAULT_THEME=light`（docker-compose 环境变量）
- FiftyOne：启动时设置 `FIFTYONE_APP_THEME=light`

---

## 二、色彩系统

### 主色调

```
主色（Primary）：    #FF9D00   // HF 标志性橙黄色，用于主要按钮、激活状态、强调
主色悬停：           #E88C00
主色浅背景：         #FFF7E6   // 用于选中状态背景、标签背景
```

### 中性色

```
页面背景：           #F9FAFB   // 极浅灰，非纯白，减少视觉疲劳
卡片/面板背景：      #FFFFFF   // 纯白
边框（默认）：       #E5E7EB   // 浅灰边框
边框（悬停/激活）：  #D1D5DB
文字（主要）：       #111827   // 近黑，标题和主要内容
文字（次要）：       #6B7280   // 中灰，描述、辅助信息
文字（禁用）：       #9CA3AF   // 浅灰
```

### 功能色

```
成功：  #10B981   // 绿色
警告：  #F59E0B   // 琥珀色
错误：  #EF4444   // 红色
信息：  #3B82F6   // 蓝色
```

### Ant Design Theme Token 配置

在 `frontend/src/App.tsx` 的 ConfigProvider 中统一配置：

```typescript
const theme = {
  token: {
    colorPrimary: '#FF9D00',
    colorPrimaryHover: '#E88C00',
    colorBgLayout: '#F9FAFB',
    colorBgContainer: '#FFFFFF',
    colorBorder: '#E5E7EB',
    colorBorderSecondary: '#F3F4F6',
    colorText: '#111827',
    colorTextSecondary: '#6B7280',
    colorTextDisabled: '#9CA3AF',
    colorSuccess: '#10B981',
    colorWarning: '#F59E0B',
    colorError: '#EF4444',
    colorInfo: '#3B82F6',
    borderRadius: 8,
    borderRadiusSM: 6,
    borderRadiusLG: 12,
    fontFamily: "'Inter', 'PingFang SC', 'Microsoft YaHei', sans-serif",
    fontSize: 14,
    fontSizeLG: 16,
    fontSizeHeading1: 28,
    fontSizeHeading2: 22,
    fontSizeHeading3: 18,
    lineHeight: 1.6,
    boxShadow: '0 1px 3px 0 rgba(0,0,0,0.08), 0 1px 2px -1px rgba(0,0,0,0.06)',
    boxShadowSecondary: '0 4px 6px -1px rgba(0,0,0,0.07), 0 2px 4px -2px rgba(0,0,0,0.05)',
  },
  components: {
    Menu: {
      itemBorderRadius: 6,
      itemSelectedBg: '#FFF7E6',
      itemSelectedColor: '#FF9D00',
      itemHoverBg: '#F9FAFB',
    },
    Button: {
      borderRadius: 8,
      controlHeight: 36,
    },
    Card: {
      borderRadius: 12,
      boxShadow: '0 1px 3px 0 rgba(0,0,0,0.08)',
    },
    Table: {
      borderRadius: 12,
      headerBg: '#F9FAFB',
    },
    Tag: {
      borderRadius: 6,
    },
  },
}
```

---

## 三、字体规范

```
字体栈：'Inter', 'PingFang SC', 'Microsoft YaHei', sans-serif

正文：       14px / line-height 1.6 / color #111827
次要文字：   13px / color #6B7280
小标签：     12px / color #6B7280
页面标题：   24px / font-weight 600 / color #111827
卡片标题：   16px / font-weight 600 / color #111827
章节标题：   14px / font-weight 500 / color #374151
```

Inter 字体通过 CDN 引入（`frontend/public/index.html`）：
```html
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
```
若无网络，降级为 PingFang SC / Microsoft YaHei，中文显示不受影响。

---

## 四、布局规范

### 整体布局结构

```
┌─────────────────────────────────────────────────┐
│  顶部栏（TopBar）  高度 56px  背景 #FFFFFF        │
│  border-bottom: 1px solid #E5E7EB               │
├──────────┬──────────────────────────────────────┤
│          │                                       │
│  侧边栏  │         内容区                         │
│ 220px    │   padding: 24px                       │
│          │   background: #F9FAFB                 │
│  收起时  │                                       │
│  64px    │                                       │
│          │                                       │
└──────────┴──────────────────────────────────────┘
```

### 顶部栏（TopBar）

- 高度：56px
- 背景：#FFFFFF，底部 1px #E5E7EB 分割线
- 左侧：平台 Logo + 名称（字号 16px，font-weight 600）
- 右侧：健康状态指示器（小圆点）、系统通知图标
- 不做用户头像/登录（演示阶段无用户体系）

### 侧边导航（SideNav）

- 宽度：220px（展开）/ 64px（收起）
- 背景：#FFFFFF，右侧 1px #E5E7EB 分割线
- 导航项高度：40px，左右 padding 12px
- 激活状态：背景 #FFF7E6，文字/图标 #FF9D00，左侧 3px 橙色竖条
- 悬停状态：背景 #F9FAFB
- 图标：Ant Design Icons，尺寸 16px
- 分组标题：12px / #9CA3AF / font-weight 500 / 全大写（中文不大写）

**导航结构**：
```
── 数据管理
   ├── 数据上传
   ├── 雷达预处理
   ├── 数据标注
   ├── 数据增强
   └── 样本集管理
── 模型训练
   ├── 模型构建
   ├── 训练任务
   ├── 模型测试
   ├── 模型轻量化
   ├── 模型部署
   ├── 推理应用
   └── 模型管理
── 系统
   └── 服务状态
```

### 内容区

- 背景：#F9FAFB
- 内边距：24px
- 页面最大宽度：1440px，居中
- 页面顶部：页面标题（24px/600）+ 描述文字（14px/#6B7280），margin-bottom 24px

---

## 五、卡片与面板规范

### 标准卡片

```css
background: #FFFFFF;
border: 1px solid #E5E7EB;
border-radius: 12px;
padding: 20px 24px;
box-shadow: 0 1px 3px 0 rgba(0,0,0,0.08);
```

### 悬停卡片（可点击的卡片）

```css
/* 悬停时 */
border-color: #D1D5DB;
box-shadow: 0 4px 6px -1px rgba(0,0,0,0.07);
transform: translateY(-1px);
transition: all 0.15s ease;
```

### 统计数据卡片（用于样本数量、模型指标等）

```
┌─────────────────────────┐
│  图标（24px，主色）       │
│  数值（28px/700/#111827）│
│  标签（13px/#6B7280）    │
└─────────────────────────┘
```

### 空状态

```
居中显示图标（64px，#D1D5DB）
标题（16px/500/#374151）："暂无数据"
描述（14px/#9CA3AF）：操作引导说明
操作按钮（主色）
```

---

## 六、通用组件规范

### 按钮

- **主要按钮**：背景 #FF9D00，白色文字，hover 加深，圆角 8px，高度 36px
- **次要按钮**：白色背景，#E5E7EB 边框，#374151 文字，hover 背景 #F9FAFB
- **危险按钮**：#EF4444 背景，白色文字（用于删除操作）
- **文字按钮**：无边框无背景，#6B7280 文字，hover #111827
- 按钮内图标与文字间距 6px
- 禁止使用超过 3 种按钮类型在同一区域内

### 表单

- 标签：14px / #374151 / font-weight 500，在输入框上方 6px
- 输入框：高度 36px，圆角 8px，边框 #E5E7EB，focus 边框 #FF9D00
- 必填标记：`*` 用 #EF4444 色
- 错误提示：红色文字 #EF4444，显示在输入框下方

### 表格

- 表头：背景 #F9FAFB，文字 #6B7280，12px，font-weight 500
- 行高：52px（标准）/ 40px（紧凑）
- 斑马纹：奇数行 #FFFFFF，偶数行 #FAFAFA（可选，默认不开启）
- 悬停行：背景 #F9FAFB
- 操作列按钮：文字按钮形式，蓝色用于查看，橙色用于编辑，红色用于删除

### 标签（Tag）

- 默认：#F3F4F6 背景，#374151 文字，圆角 6px
- 状态标签（status）：
  - 成功/完成：#ECFDF5 背景，#059669 文字
  - 处理中：#EFF6FF 背景，#2563EB 文字
  - 等待：#FFFBEB 背景，#D97706 文字
  - 失败/错误：#FEF2F2 背景，#DC2626 文字
  - 已归档：#F3F4F6 背景，#6B7280 文字

### 进度条与加载

- 进度条颜色：#FF9D00
- 加载 Spin：颜色 #FF9D00
- 骨架屏（Skeleton）：用于列表和卡片加载，颜色 #F3F4F6

### 图表（训练指标曲线等）

- 使用 Recharts 库
- 折线颜色：训练集 #FF9D00，验证集 #3B82F6，测试集 #10B981
- 背景：#FFFFFF，网格线 #F3F4F6
- 坐标轴文字：12px / #9CA3AF

---

## 七、特殊页面规范

### 数据上传页

- 上传区域（Dragger）：虚线边框 #E5E7EB，背景 #F9FAFB，hover 边框 #FF9D00 背景 #FFF7E6
- 已上传文件列表：卡片形式，含文件名、大小、模态标签、状态标签

### 标注页（含 Label Studio iframe）

- iframe 容器：占满内容区剩余高度，无额外 padding
- iframe 上方保留一个工具栏（高度 48px，背景 #FFFFFF，边框 #E5E7EB）：
  含项目选择下拉、导入按钮、自动标注按钮、导出按钮、统计数据（已标注/总数）
- iframe 与工具栏之间无缝连接，视觉上是一个整体

### 样本集管理页（含 FiftyOne iframe）

- 页面分为左右两栏：
  - 左栏（320px）：数据集列表、筛选条件、统计信息
  - 右栏（剩余宽度）：FiftyOne App iframe
- FiftyOne iframe 高度撑满内容区

### 训练任务页（实时日志）

- 页面分为上下两部分：
  - 上部：训练配置摘要卡片 + 指标曲线图（Recharts）
  - 下部：日志输出区（等宽字体 `'JetBrains Mono', 'Consolas', monospace`，背景 #111827，文字 #E5E7EB，高度 300px，overflow-y scroll）
- 日志区文字颜色区分：info #E5E7EB，warning #F59E0B，error #EF4444

### 模型轻量化页

- 对比展示区：左右并排两个卡片，分别展示原始模型和压缩后模型的指标
- 差值用颜色标注：体积/延迟降低用绿色，精度下降用橙色（小幅）或红色（大幅，>2%）

---

## 八、响应式规范

演示阶段以 1920×1080 和 1440×900 为主要目标分辨率，不需要移动端适配。

最小支持宽度：1280px（低于此宽度不保证布局正确，演示环境不会出现）

---

## 九、动效规范

- 所有过渡动画时长：150ms（快速反馈）或 200ms（页面切换）
- 缓动函数：`ease` 或 `ease-out`
- 禁止使用复杂动画（旋转、弹跳等），保持专业感
- 加载状态：Spin 组件或骨架屏，不用自定义 loading 动画

---

## 十、文案规范

- 所有界面文字使用中文
- 按钮文案：动词开头，简洁（"上传"、"导入"、"开始训练"、"导出数据集"）
- 标题：名词短语（"数据上传"、"训练任务列表"、"模型轻量化对比"）
- 空状态文案：说明当前状态 + 引导操作（"暂无数据集，点击「新建数据集」开始"）
- 错误提示：说明原因 + 建议操作（"上传失败，文件格式不支持，请上传 jpg/png/mp4/npy 格式文件"）
- 成功提示：简短确认（"上传成功"、"训练任务已启动"）
- 禁止出现英文报错直接展示给用户（后端错误需在前端转换为中文描述）
- 禁止出现具体业务领域词汇（如目标检测场景特有的业务术语），保持通用平台表述

---

## 十一、Label Studio 风格适配

Label Studio 设置为浅色模式后，通过在 iframe 父容器注入以下 CSS 进行微调，使其与平台主色调一致：

```css
/* 注入到 LS iframe 的 contentDocument（onLoad 后执行） */
:root {
  --primary-color: #FF9D00 !important;
  --primary-color-hover: #E88C00 !important;
}
/* 隐藏 LS 顶部导航栏（平台自己的工具栏替代） */
.ls-topbar { display: none !important; }
.app-header { display: none !important; }
```

---

## 十二、FiftyOne 风格适配

FiftyOne 启动时设置浅色主题：

```python
# services/dataset-manager 中 FiftyOne App 启动配置
import fiftyone as fo
fo.app_config.theme = "light"
fo.launch_app(port=5151, remote=True)
```

FiftyOne 浅色模式下背景为白色，与平台整体风格一致，无需额外 CSS 注入。
