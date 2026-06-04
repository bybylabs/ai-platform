import { useState } from 'react'
import { Layout } from 'antd'
import { Outlet } from 'react-router-dom'
import TopBar from './TopBar'
import SideNav from './SideNav'

const { Sider, Content } = Layout

export default function AppLayout() {
  const [collapsed, setCollapsed] = useState(false)

  return (
    <Layout style={{ height: '100vh', overflow: 'hidden' }}>
      {/* 顶部栏 */}
      <TopBar collapsed={collapsed} onToggle={() => setCollapsed(!collapsed)} />

      <Layout style={{ marginTop: 56, height: 'calc(100vh - 56px)' }}>
        {/* 侧边导航 */}
        <Sider
          collapsible
          collapsed={collapsed}
          trigger={null}
          width={220}
          collapsedWidth={64}
          style={{
            background: '#FFFFFF',
            borderRight: '1px solid #E5E7EB',
            overflow: 'auto',
            height: '100%',
            position: 'fixed',
            left: 0,
            top: 56,
            bottom: 0,
            zIndex: 100,
          }}
        >
          <SideNav collapsed={collapsed} />
        </Sider>

        {/* 内容区 */}
        <Content
          style={{
            marginLeft: collapsed ? 64 : 220,
            background: '#F9FAFB',
            overflow: 'auto',
            height: '100%',
            transition: 'margin-left 0.2s ease',
          }}
        >
          <div
            style={{
              padding: 24,
              maxWidth: 1440,
              margin: '0 auto',
              minHeight: '100%',
            }}
          >
            <Outlet />
          </div>
        </Content>
      </Layout>
    </Layout>
  )
}
