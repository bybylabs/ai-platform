import { Card, Badge, Spin, Button, Row, Col, Typography } from 'antd'
import { ReloadOutlined } from '@ant-design/icons'
import PageShell from '@/components/layout/PageShell'
import { useGlobalStore } from '@/store/globalStore'
import type { ServiceHealth } from '@/types'

const { Text } = Typography

// 服务显示名称映射
const SERVICE_LABELS: Record<string, string> = {
  gateway: '主网关 (Gateway)',
  annotation: '标注适配层',
  radar_preprocess: '雷达预处理服务',
  augmentation: '数据增强服务',
  dataset_manager: '样本集管理服务',
  training_manager: '训练管理服务',
  label_studio: 'Label Studio',
  image_annotator: '图像自动标注 (ML Backend)',
  video_annotator: '视频自动标注 (ML Backend)',
  radar_annotator: '雷达自动标注 (ML Backend)',
  gan_augmentor: 'GAN 增强服务',
  postgres: 'PostgreSQL 数据库',
  mongodb: 'MongoDB (FiftyOne)',
  minio: 'MinIO 对象存储',
  mlflow: 'MLflow 实验追踪',
}

// 服务分组
const SERVICE_GROUPS = [
  {
    title: '核心服务',
    keys: ['gateway', 'postgres', 'minio', 'mongodb'],
  },
  {
    title: '业务微服务',
    keys: ['annotation', 'radar_preprocess', 'augmentation', 'dataset_manager', 'training_manager'],
  },
  {
    title: '第三方工具',
    keys: ['label_studio', 'mlflow'],
  },
  {
    title: 'ML Backend',
    keys: ['image_annotator', 'video_annotator', 'radar_annotator', 'gan_augmentor'],
  },
]

function StatusBadge({ status }: { status: ServiceHealth }) {
  const map: Record<ServiceHealth, { status: 'success' | 'error' | 'default'; label: string }> = {
    ok: { status: 'success', label: '正常' },
    error: { status: 'error', label: '异常' },
    unknown: { status: 'default', label: '未知' },
  }
  const { status: badgeStatus, label } = map[status] ?? { status: 'default', label: '未知' }
  return (
    <span>
      <Badge status={badgeStatus} />
      <Text style={{ fontSize: 13, color: badgeStatus === 'error' ? '#DC2626' : badgeStatus === 'success' ? '#059669' : '#6B7280' }}>
        {label}
      </Text>
    </span>
  )
}

export default function StatusPage() {
  const { healthStatus, healthLoading, checkHealth } = useGlobalStore()

  return (
    <PageShell
      title="服务状态"
      description="实时查看所有服务的健康状态"
      extra={
        <Button
          icon={<ReloadOutlined />}
          loading={healthLoading}
          onClick={checkHealth}
        >
          刷新
        </Button>
      }
    >
      {healthLoading && !healthStatus ? (
        <div style={{ display: 'flex', justifyContent: 'center', padding: 60 }}>
          <Spin size="large" tip="正在检查服务状态..." />
        </div>
      ) : (
        <Row gutter={[16, 16]}>
          {SERVICE_GROUPS.map((group) => (
            <Col xs={24} lg={12} key={group.title}>
              <Card
                title={<span style={{ fontSize: 14, fontWeight: 500, color: '#374151' }}>{group.title}</span>}
                size="small"
              >
                <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                  {group.keys.map((key) => {
                    const status = (healthStatus as Record<string, ServiceHealth> | null)?.[key] ?? 'unknown'
                    return (
                      <div
                        key={key}
                        style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          alignItems: 'center',
                          padding: '8px 0',
                          borderBottom: '1px solid #F3F4F6',
                        }}
                      >
                        <Text style={{ fontSize: 14, color: '#374151' }}>
                          {SERVICE_LABELS[key] ?? key}
                        </Text>
                        <StatusBadge status={status} />
                      </div>
                    )
                  })}
                </div>
              </Card>
            </Col>
          ))}
        </Row>
      )}
    </PageShell>
  )
}
