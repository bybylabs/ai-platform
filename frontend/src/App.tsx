import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { ConfigProvider, App as AntApp } from 'antd'
import zhCN from 'antd/locale/zh_CN'
import AppLayout from '@/components/layout/AppLayout'

// 页面组件（懒加载）
import { lazy, Suspense } from 'react'
import { Spin } from 'antd'

const UploadPage = lazy(() => import('@/pages/upload/UploadPage'))
const RadarPreprocessPage = lazy(() => import('@/pages/radar/RadarPreprocessPage'))
const AnnotationPage = lazy(() => import('@/pages/annotation/AnnotationPage'))
const AugmentationPage = lazy(() => import('@/pages/augmentation/AugmentationPage'))
const DatasetsPage = lazy(() => import('@/pages/datasets/DatasetsPage'))
const BuildPage = lazy(() => import('@/pages/training/BuildPage'))
const JobsPage = lazy(() => import('@/pages/training/JobsPage'))
const EvaluatePage = lazy(() => import('@/pages/training/EvaluatePage'))
const CompressPage = lazy(() => import('@/pages/training/CompressPage'))
const DeployPage = lazy(() => import('@/pages/training/DeployPage'))
const InferPage = lazy(() => import('@/pages/training/InferPage'))
const ModelsPage = lazy(() => import('@/pages/training/ModelsPage'))
const StatusPage = lazy(() => import('@/pages/system/StatusPage'))

// Ant Design Theme Token（依据 frontend-design.md 配色规范）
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

// 页面懒加载占位
const PageSuspense = ({ children }: { children: React.ReactNode }) => (
  <Suspense
    fallback={
      <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '60vh' }}>
        <Spin size="large" />
      </div>
    }
  >
    {children}
  </Suspense>
)

export default function App() {
  return (
    <ConfigProvider theme={theme} locale={zhCN}>
      <AntApp>
        <BrowserRouter>
          <Routes>
            <Route path="/" element={<AppLayout />}>
              {/* 默认跳转到数据上传 */}
              <Route index element={<Navigate to="/upload" replace />} />

              {/* 数据管理 */}
              <Route path="upload" element={<PageSuspense><UploadPage /></PageSuspense>} />
              <Route path="radar" element={<PageSuspense><RadarPreprocessPage /></PageSuspense>} />
              <Route path="annotation" element={<PageSuspense><AnnotationPage /></PageSuspense>} />
              <Route path="augmentation" element={<PageSuspense><AugmentationPage /></PageSuspense>} />
              <Route path="datasets" element={<PageSuspense><DatasetsPage /></PageSuspense>} />

              {/* 模型训练 */}
              <Route path="training">
                <Route index element={<Navigate to="/training/build" replace />} />
                <Route path="build" element={<PageSuspense><BuildPage /></PageSuspense>} />
                <Route path="jobs" element={<PageSuspense><JobsPage /></PageSuspense>} />
                <Route path="evaluate" element={<PageSuspense><EvaluatePage /></PageSuspense>} />
                <Route path="compress" element={<PageSuspense><CompressPage /></PageSuspense>} />
                <Route path="deploy" element={<PageSuspense><DeployPage /></PageSuspense>} />
                <Route path="infer" element={<PageSuspense><InferPage /></PageSuspense>} />
                <Route path="models" element={<PageSuspense><ModelsPage /></PageSuspense>} />
              </Route>

              {/* 系统 */}
              <Route path="system">
                <Route index element={<Navigate to="/system/status" replace />} />
                <Route path="status" element={<PageSuspense><StatusPage /></PageSuspense>} />
              </Route>
            </Route>
          </Routes>
        </BrowserRouter>
      </AntApp>
    </ConfigProvider>
  )
}
