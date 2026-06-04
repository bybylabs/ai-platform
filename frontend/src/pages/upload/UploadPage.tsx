import { useState, useCallback, useEffect, useRef } from 'react'
import {
  Upload, Radio, Table, Tag, Button, Space, Tooltip, Image,
  Typography, Popconfirm, message, Card, Row, Col, Statistic,
} from 'antd'
import type { UploadProps } from 'antd'
import {
  InboxOutlined, DeleteOutlined, ReloadOutlined, PictureOutlined,
} from '@ant-design/icons'
import PageShell from '@/components/layout/PageShell'
import { samplesApi } from '@/services/samples'
import type { Sample, Modality } from '@/types'

const { Dragger } = Upload
const { Text } = Typography

// 模态配置
const MODALITY_CONFIG: Record<Modality, { label: string; color: string; accept: string }> = {
  image: { label: '图像', color: '#2563EB', accept: '.jpg,.jpeg,.png,.tiff,.tif' },
  video: { label: '视频', color: '#7C3AED', accept: '.mp4,.avi,.mov,.mkv' },
  radar: { label: '雷达回波', color: '#059669', accept: '.npy,.npz,.mat' },
}

// 状态标签
const STATUS_TAG: Record<string, { label: string; color: string }> = {
  uploaded:     { label: '已上传', color: 'warning' },
  preprocessing:{ label: '预处理中', color: 'processing' },
  ready:        { label: '可用', color: 'success' },
  annotated:    { label: '已标注', color: 'success' },
}

// 文件大小格式化
function formatSize(bytes?: number) {
  if (!bytes) return '-'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

export default function UploadPage() {
  const [modality, setModality] = useState<Modality>('image')
  const [samples, setSamples] = useState<Sample[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(false)
  const [uploading, setUploading] = useState(false)
  const pollingRef = useRef<ReturnType<typeof setInterval> | null>(null)

  // 加载样本列表
  const loadSamples = useCallback(async (p = page) => {
    setLoading(true)
    try {
      const res = await samplesApi.list({ page: p, page_size: 20 })
      setSamples(res.items)
      setTotal(res.total)
    } catch {
      // 错误已在拦截器处理
    } finally {
      setLoading(false)
    }
  }, [page])

  useEffect(() => {
    loadSamples(1)
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  // 轮询 preprocessing 状态
  useEffect(() => {
    const hasProcessing = samples.some((s) => s.status === 'preprocessing')
    if (hasProcessing && !pollingRef.current) {
      pollingRef.current = setInterval(() => loadSamples(page), 3000)
    } else if (!hasProcessing && pollingRef.current) {
      clearInterval(pollingRef.current)
      pollingRef.current = null
    }
    return () => {
      if (pollingRef.current) clearInterval(pollingRef.current)
    }
  }, [samples, page, loadSamples])

  // 自定义上传逻辑
  const handleUpload: UploadProps['customRequest'] = async (options) => {
    const { file, onSuccess, onError } = options
    setUploading(true)
    try {
      await samplesApi.upload(file as File, modality)
      message.success(`${(file as File).name} 上传成功`)
      onSuccess?.({})
      await loadSamples(1)
      setPage(1)
    } catch (err) {
      onError?.(err as Error)
    } finally {
      setUploading(false)
    }
  }

  // 删除样本
  const handleDelete = async (id: string, name: string) => {
    try {
      await samplesApi.delete(id)
      message.success(`已删除：${name}`)
      await loadSamples(page)
    } catch {
      // 错误已在拦截器处理
    }
  }

  // 统计数据
  const stats = {
    total,
    ready: samples.filter((s) => s.status === 'ready' || s.status === 'annotated').length,
    processing: samples.filter((s) => s.status === 'preprocessing').length,
  }

  const columns = [
    {
      title: '预览',
      width: 64,
      render: (_: unknown, record: Sample) =>
        record.thumbnail_url ? (
          <Image
            src={record.thumbnail_url}
            width={48}
            height={48}
            style={{ objectFit: 'cover', borderRadius: 6 }}
            fallback="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
          />
        ) : (
          <div
            style={{
              width: 48, height: 48, borderRadius: 6,
              background: '#F3F4F6',
              display: 'flex', alignItems: 'center', justifyContent: 'center',
            }}
          >
            <PictureOutlined style={{ color: '#9CA3AF', fontSize: 20 }} />
          </div>
        ),
    },
    {
      title: '文件名',
      dataIndex: 'name',
      ellipsis: true,
      render: (name: string) => (
        <Tooltip title={name}>
          <Text style={{ fontSize: 13 }}>{name}</Text>
        </Tooltip>
      ),
    },
    {
      title: '模态',
      dataIndex: 'modality',
      width: 90,
      render: (m: Modality) => (
        <Tag color={MODALITY_CONFIG[m]?.color ?? 'default'} style={{ fontSize: 12 }}>
          {MODALITY_CONFIG[m]?.label ?? m}
        </Tag>
      ),
    },
    {
      title: '状态',
      dataIndex: 'status',
      width: 100,
      render: (s: string) => {
        const cfg = STATUS_TAG[s] ?? { label: s, color: 'default' }
        return <Tag color={cfg.color}>{cfg.label}</Tag>
      },
    },
    {
      title: '上传时间',
      dataIndex: 'created_at',
      width: 160,
      render: (t: string) => new Date(t).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' }),
    },
    {
      title: '操作',
      width: 80,
      render: (_: unknown, record: Sample) => (
        <Popconfirm
          title="确认删除该样本？"
          description="删除后无法恢复，MinIO 中的文件也将同步删除。"
          okText="删除"
          cancelText="取消"
          okButtonProps={{ danger: true }}
          onConfirm={() => handleDelete(record.id, record.name)}
        >
          <Button type="text" danger icon={<DeleteOutlined />} size="small" />
        </Popconfirm>
      ),
    },
  ]

  return (
    <PageShell
      title="数据上传"
      description="支持图像（jpg/png/tiff）、视频（mp4/avi）、雷达回波（npy/npz/mat）三种模态"
      extra={
        <Button
          icon={<ReloadOutlined />}
          onClick={() => loadSamples(page)}
          loading={loading}
        >
          刷新
        </Button>
      }
    >
      {/* 统计卡片 */}
      <Row gutter={16} style={{ marginBottom: 24 }}>
        {[
          { label: '总样本数', value: total, color: '#111827' },
          { label: '可用样本', value: stats.ready, color: '#059669' },
          { label: '处理中', value: stats.processing, color: '#2563EB' },
        ].map((item) => (
          <Col span={8} key={item.label}>
            <Card size="small">
              <Statistic
                title={<span style={{ fontSize: 13, color: '#6B7280' }}>{item.label}</span>}
                value={item.value}
                valueStyle={{ fontSize: 28, fontWeight: 700, color: item.color }}
              />
            </Card>
          </Col>
        ))}
      </Row>

      {/* 上传区域 */}
      <Card style={{ marginBottom: 24 }}>
        {/* 模态选择 */}
        <div style={{ marginBottom: 16 }}>
          <Text style={{ marginRight: 12, fontWeight: 500, color: '#374151' }}>上传模态：</Text>
          <Radio.Group
            value={modality}
            onChange={(e) => setModality(e.target.value as Modality)}
            optionType="button"
            buttonStyle="solid"
          >
            {Object.entries(MODALITY_CONFIG).map(([key, cfg]) => (
              <Radio.Button key={key} value={key}>
                {cfg.label}
              </Radio.Button>
            ))}
          </Radio.Group>
          <Text type="secondary" style={{ marginLeft: 12, fontSize: 12 }}>
            支持格式：{MODALITY_CONFIG[modality].accept}
          </Text>
        </div>

        {/* 拖拽上传 */}
        <Dragger
          name="file"
          multiple
          accept={MODALITY_CONFIG[modality].accept}
          customRequest={handleUpload}
          showUploadList={false}
          disabled={uploading}
          style={{
            background: '#F9FAFB',
            border: '1.5px dashed #E5E7EB',
            borderRadius: 12,
            padding: '32px 0',
          }}
        >
          <p style={{ fontSize: 40, color: '#9CA3AF', marginBottom: 8 }}>
            <InboxOutlined />
          </p>
          <p style={{ fontSize: 15, fontWeight: 500, color: '#374151', margin: '0 0 4px' }}>
            点击或拖拽文件到此区域上传
          </p>
          <p style={{ fontSize: 13, color: '#9CA3AF', margin: 0 }}>
            {modality === 'video' && '非标准视频格式将由 gateway 自动转码为 H.264 mp4'}
            {modality === 'radar' && '雷达文件上传后需在「雷达预处理」页触发信号处理'}
            {modality === 'image' && '支持批量上传，每次最多 50 个文件'}
          </p>
        </Dragger>
      </Card>

      {/* 样本列表 */}
      <Card title={<span style={{ fontWeight: 500 }}>已上传样本</span>}>
        <Table
          rowKey="id"
          columns={columns}
          dataSource={samples}
          loading={loading}
          size="middle"
          pagination={{
            current: page,
            pageSize: 20,
            total,
            showSizeChanger: false,
            showTotal: (t) => `共 ${t} 条`,
            onChange: (p) => {
              setPage(p)
              loadSamples(p)
            },
          }}
          locale={{ emptyText: '暂无数据，请先上传样本' }}
        />
      </Card>
    </PageShell>
  )
}
