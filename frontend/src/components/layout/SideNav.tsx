import { useMemo } from 'react'
import { Menu } from 'antd'
import { useNavigate, useLocation } from 'react-router-dom'
import type { MenuProps } from 'antd'
import {
  UploadOutlined,
  RadarChartOutlined,
  TagsOutlined,
  ExperimentOutlined,
  DatabaseOutlined,
  BuildOutlined,
  PlayCircleOutlined,
  CheckSquareOutlined,
  CompressOutlined,
  DeploymentUnitOutlined,
  RocketOutlined,
  AppstoreOutlined,
  DashboardOutlined,
} from '@ant-design/icons'

type MenuItem = Required<MenuProps>['items'][number]

// 导航菜单结构
const menuItems: MenuItem[] = [
  {
    type: 'group',
    label: '数据管理',
    children: [
      {
        key: '/upload',
        icon: <UploadOutlined />,
        label: '数据上传',
      },
      {
        key: '/radar',
        icon: <RadarChartOutlined />,
        label: '雷达预处理',
      },
      {
        key: '/annotation',
        icon: <TagsOutlined />,
        label: '数据标注',
      },
      {
        key: '/augmentation',
        icon: <ExperimentOutlined />,
        label: '数据增强',
      },
      {
        key: '/datasets',
        icon: <DatabaseOutlined />,
        label: '样本集管理',
      },
    ],
  },
  {
    type: 'group',
    label: '模型训练',
    children: [
      {
        key: '/training/build',
        icon: <BuildOutlined />,
        label: '模型构建',
      },
      {
        key: '/training/jobs',
        icon: <PlayCircleOutlined />,
        label: '训练任务',
      },
      {
        key: '/training/evaluate',
        icon: <CheckSquareOutlined />,
        label: '模型测试',
      },
      {
        key: '/training/compress',
        icon: <CompressOutlined />,
        label: '模型轻量化',
      },
      {
        key: '/training/deploy',
        icon: <DeploymentUnitOutlined />,
        label: '模型部署',
      },
      {
        key: '/training/infer',
        icon: <RocketOutlined />,
        label: '推理应用',
      },
      {
        key: '/training/models',
        icon: <AppstoreOutlined />,
        label: '模型管理',
      },
    ],
  },
  {
    type: 'group',
    label: '系统',
    children: [
      {
        key: '/system/status',
        icon: <DashboardOutlined />,
        label: '服务状态',
      },
    ],
  },
]

interface SideNavProps {
  collapsed: boolean
}

export default function SideNav({ collapsed }: SideNavProps) {
  const navigate = useNavigate()
  const location = useLocation()

  // 当前激活的菜单项 key（精确匹配当前路径）
  const selectedKeys = useMemo(() => {
    const path = location.pathname
    // 匹配 /training/* 前缀
    if (path.startsWith('/training/')) return [path]
    if (path.startsWith('/system/')) return [path]
    return [path]
  }, [location.pathname])

  const handleMenuClick: MenuProps['onClick'] = ({ key }) => {
    navigate(key)
  }

  return (
    <div style={{ paddingTop: 8 }}>
      <Menu
        mode="inline"
        selectedKeys={selectedKeys}
        items={menuItems}
        inlineCollapsed={collapsed}
        onClick={handleMenuClick}
        style={{
          border: 'none',
          background: 'transparent',
        }}
      />
    </div>
  )
}
