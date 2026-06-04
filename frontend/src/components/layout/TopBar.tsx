import { useEffect } from 'react'
import { Layout, Space, Tooltip, Badge } from 'antd'
import {
  MenuFoldOutlined,
  MenuUnfoldOutlined,
  BellOutlined,
} from '@ant-design/icons'
import { useGlobalStore } from '@/store/globalStore'

const { Header } = Layout

interface TopBarProps {
  collapsed: boolean
  onToggle: () => void
}

// 将所有服务状态汇总成一个指示点颜色
function useOverallHealth() {
  const { healthStatus } = useGlobalStore()
  if (!healthStatus) return 'default'
  const allOk = Object.values(healthStatus).every((s) => s === 'ok')
  const anyError = Object.values(healthStatus).some((s) => s === 'error')
  if (allOk) return 'success'
  if (anyError) return 'error'
  return 'warning'
}

export default function TopBar({ collapsed, onToggle }: TopBarProps) {
  const { checkHealth, healthLoading } = useGlobalStore()
  const overallStatus = useOverallHealth()

  // 页面加载时检查服务健康状态
  useEffect(() => {
    checkHealth()
    // 每 60 秒轮询一次
    const timer = setInterval(checkHealth, 60_000)
    return () => clearInterval(timer)
  }, [checkHealth])

  const statusLabel = {
    success: '所有服务正常',
    error: '部分服务异常',
    warning: '服务状态未知',
    default: '正在检查...',
  }[overallStatus]

  return (
    <Header
      style={{
        position: 'fixed',
        top: 0,
        left: 0,
        right: 0,
        zIndex: 200,
        height: 56,
        lineHeight: '56px',
        padding: '0 20px',
        background: '#FFFFFF',
        borderBottom: '1px solid #E5E7EB',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
      }}
    >
      {/* 左侧：收起按钮 + Logo */}
      <Space size={16} align="center">
        <span
          onClick={onToggle}
          style={{
            cursor: 'pointer',
            fontSize: 18,
            color: '#6B7280',
            display: 'flex',
            alignItems: 'center',
          }}
        >
          {collapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />}
        </span>
        <Space size={8} align="center">
          <span
            style={{
              display: 'inline-block',
              width: 28,
              height: 28,
              borderRadius: 6,
              background: '#FF9D00',
              color: '#fff',
              fontWeight: 700,
              fontSize: 13,
              textAlign: 'center',
              lineHeight: '28px',
            }}
          >
            AI
          </span>
          <span
            style={{
              fontSize: 16,
              fontWeight: 600,
              color: '#111827',
              letterSpacing: '-0.01em',
            }}
          >
            AI 数据与训练管理平台
          </span>
        </Space>
      </Space>

      {/* 右侧：健康状态指示 + 通知图标 */}
      <Space size={20} align="center">
        <Tooltip
          title={healthLoading ? '检查中...' : statusLabel}
          placement="bottomRight"
        >
          <Space size={6} align="center" style={{ cursor: 'default' }}>
            <Badge status={overallStatus as 'success' | 'error' | 'warning' | 'default'} />
            <span style={{ fontSize: 13, color: '#6B7280' }}>
              {healthLoading ? '检查中...' : statusLabel}
            </span>
          </Space>
        </Tooltip>
        <Tooltip title="系统通知（演示版暂无消息）" placement="bottomRight">
          <BellOutlined style={{ fontSize: 18, color: '#6B7280', cursor: 'pointer' }} />
        </Tooltip>
      </Space>
    </Header>
  )
}
