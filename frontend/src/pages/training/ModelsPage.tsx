import { useState, useEffect, useCallback } from 'react'
import {
  Table, Card, Button, Select, Tag, Space, Typography, message,
  Tabs, Row, Col, Statistic,
} from 'antd'
import { ReloadOutlined } from '@ant-design/icons'
import PageShell from '@/components/layout/PageShell'
import { trainingApi } from '@/services/training'
import type { ModelArtifact, ExperimentRun, ModelStatus, TaskType } from '@/types'

const { Text } = Typography

const STATUS_OPTS: { value: ModelStatus; label: string; color: string }[] = [
  { value: 'developing', label: '开发中', color: 'processing' },
  { value: 'testing',    label: '测试中', color: 'warning' },
  { value: 'production', label: '生产',   color: 'success' },
  { value: 'archived',   label: '归档',   color: 'default' },
]

const ARTIFACT_TYPE_COLOR: Record<string, string> = {
  pytorch:     'blue',
  onnx_fp32:   'cyan',
  onnx_fp16:   'green',
  onnx_int8:   'geekblue',
  pruned_onnx: 'purple',
}

export default function ModelsPage() {
  const [models, setModels] = useState<ModelArtifact[]>([])
  const [experiments, setExperiments] = useState<ExperimentRun[]>([])
  const [loadingModels, setLoadingModels] = useState(false)
  const [loadingExp, setLoadingExp] = useState(false)
  const [filterStatus, setFilterStatus] = useState<ModelStatus | undefined>()
  const [filterTaskType, setFilterTaskType] = useState<TaskType | undefined>()

  const loadModels = useCallback(async () => {
    setLoadingModels(true)
    try {
      const res = await trainingApi.listModels({
        status: filterStatus,
        task_type: filterTaskType,
        page: 1,
        page_size: 50,
      })
      setModels(res.items)
    } catch {
      setModels([])
    } finally {
      setLoadingModels(false)
    }
  }, [filterStatus, filterTaskType])

  const loadExperiments = useCallback(async () => {
    setLoadingExp(true)
    try {
      const res = await trainingApi.listExperiments({ page: 1, page_size: 50 })
      setExperiments(res.items)
    } catch {
      setExperiments([])
    } finally {
      setLoadingExp(false)
    }
  }, [])

  useEffect(() => {
    loadModels()
    loadExperiments()
  }, [loadModels, loadExperiments])

  const handleStatusChange = async (artifactId: string, status: ModelStatus) => {
    try {
      await trainingApi.updateModelStatus(artifactId, status)
      message.success('模型状态已更新')
      setModels((prev) => prev.map((m) => m.id === artifactId ? { ...m, status } : m))
    } catch {
      // 已拦截
    }
  }

  const modelColumns = [
    {
      title: '制品 ID',
      dataIndex: 'id',
      width: 120,
      render: (id: string) => (
        <Text code style={{ fontSize: 12 }} copyable={{ text: id }}>
          {id.slice(0, 8)}...
        </Text>
      ),
    },
    {
      title: '类型',
      dataIndex: 'artifact_type',
      width: 110,
      render: (t: string) => (
        <Tag color={ARTIFACT_TYPE_COLOR[t] ?? 'default'} style={{ fontSize: 11 }}>{t}</Tag>
      ),
    },
    {
      title: '大小',
      dataIndex: 'size_mb',
      width: 80,
      render: (v?: number) => v ? `${v.toFixed(1)} MB` : '-',
    },
    {
      title: '状态',
      dataIndex: 'status',
      width: 120,
      render: (status: ModelStatus, record: ModelArtifact) => (
        <Select
          size="small"
          value={status}
          onChange={(v) => handleStatusChange(record.id, v as ModelStatus)}
          style={{ width: 100 }}
          options={STATUS_OPTS.map(({ value, label, color }) => ({
            value,
            label: <Tag color={color} style={{ fontSize: 11 }}>{label}</Tag>,
          }))}
        />
      ),
    },
  ]

  const experimentColumns = [
    {
      title: '实验/Run ID',
      dataIndex: 'run_id',
      width: 120,
      render: (id: string) => <Text code style={{ fontSize: 12 }}>{id.slice(0, 8)}...</Text>,
    },
    {
      title: '骨干网络',
      width: 100,
      render: (_: unknown, record: ExperimentRun) => (
        <Text style={{ fontSize: 13 }}>{String(record.config?.backbone ?? '-')}</Text>
      ),
    },
    {
      title: '数据集版本',
      dataIndex: 'dataset_version',
      width: 90,
      render: (v?: string) => v ? <Tag style={{ fontSize: 11 }}>{v}</Tag> : '-',
    },
    {
      title: 'mAP50',
      width: 80,
      render: (_: unknown, record: ExperimentRun) => {
        const v = record.metrics?.map50
        return v != null ? (
          <Text style={{ color: '#FF9D00', fontWeight: 600, fontSize: 13 }}>
            {(v * 100).toFixed(1)}%
          </Text>
        ) : '-'
      },
    },
    {
      title: '状态',
      dataIndex: 'status',
      width: 80,
      render: (s: string) => {
        const color = { completed: 'success', running: 'processing', failed: 'error', stopped: 'warning' }[s] ?? 'default'
        const label = { completed: '完成', running: '训练中', failed: '失败', stopped: '已停止' }[s] ?? s
        return <Tag color={color} style={{ fontSize: 11 }}>{label}</Tag>
      },
    },
    {
      title: '时间',
      dataIndex: 'created_at',
      width: 150,
      render: (t: string) => new Date(t).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' }),
    },
  ]

  // 统计
  const stats = {
    total: models.length,
    production: models.filter((m) => m.status === 'production').length,
    onnx: models.filter((m) => m.artifact_type?.startsWith('onnx')).length,
  }

  return (
    <PageShell
      title="模型管理"
      description="查看所有模型版本和实验记录，管理模型状态（开发中/测试/生产/归档）"
      extra={
        <Button icon={<ReloadOutlined />} onClick={() => { loadModels(); loadExperiments() }} loading={loadingModels || loadingExp}>
          刷新
        </Button>
      }
    >
      {/* 统计 */}
      <Row gutter={16} style={{ marginBottom: 24 }}>
        {[
          { label: '制品总数', value: stats.total, color: '#111827' },
          { label: '生产环境', value: stats.production, color: '#059669' },
          { label: 'ONNX 制品', value: stats.onnx, color: '#2563EB' },
          { label: '实验总数', value: experiments.length, color: '#7C3AED' },
        ].map((item) => (
          <Col span={6} key={item.label}>
            <Card size="small">
              <Statistic
                title={<span style={{ fontSize: 12, color: '#6B7280' }}>{item.label}</span>}
                value={item.value}
                valueStyle={{ fontSize: 24, fontWeight: 700, color: item.color }}
              />
            </Card>
          </Col>
        ))}
      </Row>

      <Tabs
        defaultActiveKey="models"
        items={[
          {
            key: 'models',
            label: '模型制品',
            children: (
              <>
                <Space style={{ marginBottom: 16 }}>
                  <Select
                    allowClear
                    placeholder="状态筛选"
                    options={STATUS_OPTS.map(({ value, label }) => ({ value, label }))}
                    onChange={(v) => setFilterStatus(v as ModelStatus)}
                    style={{ width: 120 }}
                  />
                  <Select
                    allowClear
                    placeholder="任务类型"
                    options={[
                      { value: 'detection', label: '目标检测' },
                      { value: 'segmentation', label: '实例分割' },
                      { value: 'classification', label: '图像分类' },
                    ]}
                    onChange={(v) => setFilterTaskType(v as TaskType)}
                    style={{ width: 120 }}
                  />
                </Space>
                <Table
                  rowKey="id"
                  columns={modelColumns}
                  dataSource={models}
                  loading={loadingModels}
                  size="middle"
                  pagination={{ pageSize: 20, showSizeChanger: false }}
                  locale={{ emptyText: '暂无模型制品' }}
                />
              </>
            ),
          },
          {
            key: 'experiments',
            label: '实验记录',
            children: (
              <Table
                rowKey="run_id"
                columns={experimentColumns}
                dataSource={experiments}
                loading={loadingExp}
                size="middle"
                pagination={{ pageSize: 20, showSizeChanger: false }}
                locale={{ emptyText: '暂无实验记录' }}
              />
            ),
          },
        ]}
      />
    </PageShell>
  )
}
