import { useState, useEffect, useCallback } from 'react'
import {
  Table, Button, Tag, Card, Select, Checkbox, Slider, Space,
  Image, Typography, Spin, Alert, Row, Col, Divider, message,
} from 'antd'
import { PlayCircleOutlined, ReloadOutlined } from '@ant-design/icons'
import PageShell from '@/components/layout/PageShell'
import { radarApi } from '@/services/radar'
import { samplesApi } from '@/services/samples'
import type { Sample, RadarTask, ProcessType } from '@/types'

const { Text, Title } = Typography

// 处理类型默认参数
const DEFAULT_PARAMS = {
  spectrogram: { window_size: 256, overlap: 0.5, colormap: 'viridis' },
  range_doppler: { range_bins: 256, doppler_bins: 128 },
}

// 色图选项
const COLORMAP_OPTIONS = [
  { label: 'Viridis（默认）', value: 'viridis' },
  { label: 'Jet', value: 'jet' },
  { label: '灰度', value: 'gray' },
]

// 任务状态颜色
const TASK_STATUS_TAG: Record<string, { label: string; color: string }> = {
  processing: { label: '处理中', color: 'processing' },
  completed:  { label: '已完成', color: 'success' },
  failed:     { label: '失败', color: 'error' },
}

export default function RadarPreprocessPage() {
  const [radarSamples, setRadarSamples] = useState<Sample[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [loadingSamples, setLoadingSamples] = useState(false)

  // 当前选中的样本和参数配置
  const [selectedSample, setSelectedSample] = useState<Sample | null>(null)
  const [processTypes, setProcessTypes] = useState<ProcessType[]>(['spectrogram'])
  const [spectroParams, setSpectroParams] = useState(DEFAULT_PARAMS.spectrogram)
  const [rdParams, setRdParams] = useState(DEFAULT_PARAMS.range_doppler)

  // 任务列表（当前会话内存）
  const [tasks, setTasks] = useState<Record<string, RadarTask>>({})
  const [submitting, setSubmitting] = useState(false)

  // 加载雷达样本
  const loadSamples = useCallback(async (p = page) => {
    setLoadingSamples(true)
    try {
      const res = await samplesApi.list({ modality: 'radar', page: p, page_size: 20 })
      setRadarSamples(res.items)
      setTotal(res.total)
    } catch {
      // 已拦截
    } finally {
      setLoadingSamples(false)
    }
  }, [page])

  useEffect(() => {
    loadSamples(1)
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  // 轮询处理中的任务
  useEffect(() => {
    const processingTaskIds = Object.entries(tasks)
      .filter(([, t]) => t.status === 'processing')
      .map(([id]) => id)
    if (processingTaskIds.length === 0) return

    const timer = setInterval(async () => {
      for (const taskId of processingTaskIds) {
        try {
          const updated = await radarApi.getTaskStatus(taskId)
          setTasks((prev) => ({ ...prev, [taskId]: updated }))
        } catch {
          // 忽略单条轮询失败
        }
      }
    }, 2000)
    return () => clearInterval(timer)
  }, [tasks])

  // 提交预处理任务
  const handleSubmit = async () => {
    if (!selectedSample) {
      message.warning('请先选择一个雷达样本')
      return
    }
    if (processTypes.length === 0) {
      message.warning('请至少选择一种处理类型')
      return
    }
    setSubmitting(true)
    try {
      const params: Record<string, unknown> = {}
      if (processTypes.includes('spectrogram')) params.spectrogram = spectroParams
      if (processTypes.includes('range_doppler')) params.range_doppler = rdParams

      const res = await radarApi.preprocess({
        sample_id: selectedSample.id,
        process_types: processTypes,
        params,
      })
      message.success('预处理任务已提交')
      setTasks((prev) => ({
        ...prev,
        [res.task_id]: { task_id: res.task_id, status: 'processing' },
      }))
    } catch {
      // 已拦截
    } finally {
      setSubmitting(false)
    }
  }

  const sampleColumns = [
    {
      title: '文件名',
      dataIndex: 'name',
      ellipsis: true,
      render: (name: string, record: Sample) => (
        <Button
          type="link"
          style={{ padding: 0, fontWeight: selectedSample?.id === record.id ? 600 : 400 }}
          onClick={() => setSelectedSample(record)}
        >
          {name}
        </Button>
      ),
    },
    {
      title: '状态',
      dataIndex: 'status',
      width: 90,
      render: (s: string) => {
        if (s === 'uploaded') return <Tag color="warning">待预处理</Tag>
        if (s === 'preprocessing') return <Tag color="processing">预处理中</Tag>
        if (s === 'ready') return <Tag color="success">可用</Tag>
        return <Tag>{s}</Tag>
      },
    },
    {
      title: '上传时间',
      dataIndex: 'created_at',
      width: 140,
      render: (t: string) => new Date(t).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' }),
    },
  ]

  const taskColumns = [
    { title: '任务 ID', dataIndex: 'task_id', ellipsis: true, width: 180,
      render: (id: string) => <Text code style={{ fontSize: 12 }}>{id.slice(0, 8)}...</Text> },
    {
      title: '状态',
      dataIndex: 'status',
      width: 90,
      render: (s: string) => {
        const cfg = TASK_STATUS_TAG[s] ?? { label: s, color: 'default' }
        return <Tag color={cfg.color}>{cfg.label}</Tag>
      },
    },
    {
      title: '结果预览',
      render: (_: unknown, record: RadarTask) =>
        record.status === 'completed' && record.results ? (
          <Space>
            {record.results.map((r) => (
              <Image
                key={r.process_type}
                src={r.preview_url}
                width={80}
                height={60}
                style={{ objectFit: 'cover', borderRadius: 4 }}
                alt={r.process_type}
              />
            ))}
          </Space>
        ) : record.status === 'processing' ? (
          <Spin size="small" />
        ) : record.error ? (
          <Text type="danger" style={{ fontSize: 12 }}>{record.error}</Text>
        ) : null,
    },
  ]

  return (
    <PageShell
      title="雷达预处理"
      description="对雷达回波原始数据（npy/npz/mat）进行 STFT 时频图、距离-多普勒图等信号处理"
    >
      <Row gutter={24}>
        {/* 左侧：样本选择 */}
        <Col span={10}>
          <Card
            title={<span style={{ fontWeight: 500 }}>选择雷达样本</span>}
            extra={
              <Button size="small" icon={<ReloadOutlined />} onClick={() => loadSamples(1)}>
                刷新
              </Button>
            }
          >
            {radarSamples.length === 0 && !loadingSamples ? (
              <Alert
                type="info"
                message="暂无雷达样本"
                description="请先在「数据上传」页上传雷达回波文件（npy/npz/mat）"
                showIcon
              />
            ) : (
              <Table
                rowKey="id"
                columns={sampleColumns}
                dataSource={radarSamples}
                loading={loadingSamples}
                size="small"
                rowSelection={{
                  type: 'radio',
                  selectedRowKeys: selectedSample ? [selectedSample.id] : [],
                  onChange: (_, rows) => setSelectedSample(rows[0] ?? null),
                }}
                pagination={{
                  current: page, pageSize: 20, total,
                  showSizeChanger: false,
                  onChange: (p) => { setPage(p); loadSamples(p) },
                }}
              />
            )}
          </Card>
        </Col>

        {/* 右侧：参数配置 */}
        <Col span={14}>
          <Card title={<span style={{ fontWeight: 500 }}>处理参数配置</span>}>
            {selectedSample ? (
              <Space direction="vertical" style={{ width: '100%' }} size={20}>
                <div>
                  <Text strong style={{ color: '#374151' }}>已选样本：</Text>
                  <Tag color="green" style={{ marginLeft: 8 }}>{selectedSample.name}</Tag>
                </div>

                {/* 处理类型选择 */}
                <div>
                  <Text strong style={{ display: 'block', marginBottom: 8, color: '#374151' }}>
                    处理类型（可多选）
                  </Text>
                  <Checkbox.Group
                    value={processTypes}
                    onChange={(v) => setProcessTypes(v as ProcessType[])}
                    options={[
                      { label: 'STFT 时频图（Spectrogram）', value: 'spectrogram' },
                      { label: '距离-多普勒图（RD Map）', value: 'range_doppler' },
                    ]}
                  />
                </div>

                {/* 时频图参数 */}
                {processTypes.includes('spectrogram') && (
                  <div>
                    <Divider orientation="left" orientationMargin={0}>
                      <Text style={{ fontSize: 13, color: '#6B7280' }}>时频图参数</Text>
                    </Divider>
                    <Space direction="vertical" style={{ width: '100%' }} size={12}>
                      <div>
                        <Text style={{ fontSize: 13 }}>窗口大小：</Text>
                        <Select
                          value={spectroParams.window_size}
                          onChange={(v) => setSpectroParams((p) => ({ ...p, window_size: v }))}
                          options={[128, 256, 512].map((v) => ({ label: v, value: v }))}
                          style={{ width: 120, marginLeft: 8 }}
                          size="small"
                        />
                      </div>
                      <div>
                        <Text style={{ fontSize: 13 }}>重叠比例：{spectroParams.overlap}</Text>
                        <Slider
                          min={0} max={0.9} step={0.1}
                          value={spectroParams.overlap}
                          onChange={(v) => setSpectroParams((p) => ({ ...p, overlap: v }))}
                          style={{ width: 200 }}
                        />
                      </div>
                      <div>
                        <Text style={{ fontSize: 13 }}>色图：</Text>
                        <Select
                          value={spectroParams.colormap}
                          onChange={(v) => setSpectroParams((p) => ({ ...p, colormap: v }))}
                          options={COLORMAP_OPTIONS}
                          style={{ width: 160, marginLeft: 8 }}
                          size="small"
                        />
                      </div>
                    </Space>
                  </div>
                )}

                {/* RD 图参数 */}
                {processTypes.includes('range_doppler') && (
                  <div>
                    <Divider orientation="left" orientationMargin={0}>
                      <Text style={{ fontSize: 13, color: '#6B7280' }}>RD 图参数</Text>
                    </Divider>
                    <Space direction="vertical" style={{ width: '100%' }} size={12}>
                      <div>
                        <Text style={{ fontSize: 13 }}>距离分辨率（bins）：</Text>
                        <Select
                          value={rdParams.range_bins}
                          onChange={(v) => setRdParams((p) => ({ ...p, range_bins: v }))}
                          options={[128, 256, 512].map((v) => ({ label: v, value: v }))}
                          style={{ width: 120, marginLeft: 8 }}
                          size="small"
                        />
                      </div>
                      <div>
                        <Text style={{ fontSize: 13 }}>多普勒分辨率（bins）：</Text>
                        <Select
                          value={rdParams.doppler_bins}
                          onChange={(v) => setRdParams((p) => ({ ...p, doppler_bins: v }))}
                          options={[64, 128, 256].map((v) => ({ label: v, value: v }))}
                          style={{ width: 120, marginLeft: 8 }}
                          size="small"
                        />
                      </div>
                    </Space>
                  </div>
                )}

                <Button
                  type="primary"
                  icon={<PlayCircleOutlined />}
                  onClick={handleSubmit}
                  loading={submitting}
                  size="middle"
                >
                  提交预处理任务
                </Button>
              </Space>
            ) : (
              <div style={{ textAlign: 'center', padding: '40px 0', color: '#9CA3AF' }}>
                <Title level={5} style={{ color: '#9CA3AF', fontWeight: 400 }}>
                  请在左侧选择一个雷达样本
                </Title>
              </div>
            )}
          </Card>

          {/* 任务记录 */}
          {Object.keys(tasks).length > 0 && (
            <Card
              title={<span style={{ fontWeight: 500 }}>预处理任务记录</span>}
              style={{ marginTop: 16 }}
            >
              <Table
                rowKey="task_id"
                columns={taskColumns}
                dataSource={Object.values(tasks).reverse()}
                size="small"
                pagination={false}
              />
            </Card>
          )}
        </Col>
      </Row>
    </PageShell>
  )
}
