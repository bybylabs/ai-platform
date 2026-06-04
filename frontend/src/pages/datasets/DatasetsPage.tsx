import { useState, useEffect, useCallback, useRef } from 'react'
import {
  Row, Col, Card, Button, Table, Tag, Select, Input,
  Modal, Form, Statistic, Progress, Space, Typography,
  message, Divider, List, Tooltip,
} from 'antd'
import {
  PlusOutlined, ExportOutlined, FilterOutlined, ForkOutlined,
  ReloadOutlined,
} from '@ant-design/icons'
import PageShell from '@/components/layout/PageShell'
import { datasetsApi } from '@/services/datasets'
import type { Dataset, DatasetVersion, Modality, TaskType } from '@/types'

const { Text } = Typography

const MODALITY_OPTS = [
  { value: 'image', label: '图像' }, { value: 'video', label: '视频' }, { value: 'radar', label: '雷达' },
]
const TASK_TYPE_OPTS = [
  { value: 'detection', label: '目标检测' }, { value: 'segmentation', label: '实例分割' }, { value: 'classification', label: '图像分类' },
]
const FORMAT_OPTS = [
  { value: 'yolo', label: 'YOLO 格式' }, { value: 'coco', label: 'COCO 格式' },
]

// 简单色条展示类别分布
function ClassBar({ distribution }: { distribution: Record<string, number> }) {
  const total = Object.values(distribution).reduce((s, n) => s + n, 0)
  if (total === 0) return <Text type="secondary" style={{ fontSize: 12 }}>暂无标注</Text>
  const colors = ['#FF9D00', '#3B82F6', '#10B981', '#8B5CF6', '#EF4444', '#F59E0B']
  return (
    <div>
      <div style={{ display: 'flex', height: 8, borderRadius: 4, overflow: 'hidden', marginBottom: 4 }}>
        {Object.entries(distribution).slice(0, 6).map(([cls, count], i) => (
          <div key={cls} style={{ flex: count, background: colors[i % colors.length] }} />
        ))}
      </div>
      <Space size={8} wrap>
        {Object.entries(distribution).slice(0, 6).map(([cls, count], i) => (
          <Text key={cls} style={{ fontSize: 11, color: '#6B7280' }}>
            <span style={{ color: colors[i % colors.length], marginRight: 2 }}>●</span>
            {cls}: {count}
          </Text>
        ))}
      </Space>
    </div>
  )
}

export default function DatasetsPage() {
  const [datasets, setDatasets] = useState<Dataset[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(false)

  // 当前选中数据集
  const [activeDataset, setActiveDataset] = useState<Dataset | null>(null)
  const [browseUrl, setBrowseUrl] = useState<string | null>(null)

  // 创建数据集弹窗
  const [createModal, setCreateModal] = useState(false)
  const [createForm] = Form.useForm()
  const [creating, setCreating] = useState(false)

  // 导出弹窗
  const [exportModal, setExportModal] = useState(false)
  const [exportFormat, setExportFormat] = useState<'yolo' | 'coco'>('yolo')
  const [exportVersionName, setExportVersionName] = useState('v1.0')
  const [exporting, setExporting] = useState(false)
  const [exportTask, setExportTask] = useState<DatasetVersion | null>(null)
  const pollingRef = useRef<ReturnType<typeof setInterval> | null>(null)

  // 构建子集弹窗
  const [subsetModal, setSubsetModal] = useState(false)
  const [subsetForm] = Form.useForm()
  const [creatingSubset, setCreatingSubset] = useState(false)

  const loadDatasets = useCallback(async (p = page) => {
    setLoading(true)
    try {
      const res = await datasetsApi.list({ page: p, page_size: 10 })
      setDatasets(res.items)
      setTotal(res.total)
    } catch {
      // 已拦截
    } finally {
      setLoading(false)
    }
  }, [page])

  useEffect(() => { loadDatasets(1) }, []) // eslint-disable-line react-hooks/exhaustive-deps

  // 切换激活数据集时，获取 FiftyOne browse URL 和详情
  const selectDataset = async (ds: Dataset) => {
    setActiveDataset(ds)
    setBrowseUrl(null)
    try {
      // 加载详情（含 stats）
      const detail = await datasetsApi.get(ds.id)
      setActiveDataset(detail)
      // 获取 FiftyOne 浏览地址
      const { browse_url } = await datasetsApi.getBrowseUrl(ds.id)
      setBrowseUrl(browse_url)
    } catch {
      // 已拦截
    }
  }

  // 轮询导出任务
  useEffect(() => {
    if (!exportTask || exportTask.status !== 'exporting') return
    pollingRef.current = setInterval(async () => {
      try {
        const updated = await datasetsApi.getExportStatus(exportTask.version_id)
        setExportTask(updated)
        if (updated.status !== 'exporting') {
          clearInterval(pollingRef.current!)
          pollingRef.current = null
          if (updated.status === 'completed') {
            message.success(
              <span>
                导出完成！{' '}
                <a href={updated.download_url} target="_blank" rel="noreferrer">
                  点击下载
                </a>
              </span>
            )
          } else {
            message.error('导出失败')
          }
        }
      } catch {
        clearInterval(pollingRef.current!)
        pollingRef.current = null
      }
    }, 2000)
    return () => {
      if (pollingRef.current) clearInterval(pollingRef.current)
    }
  }, [exportTask])

  // 创建数据集
  const handleCreate = async () => {
    try {
      const values = await createForm.validateFields()
      setCreating(true)
      await datasetsApi.create(values)
      message.success('数据集创建成功')
      setCreateModal(false)
      createForm.resetFields()
      await loadDatasets(1)
    } catch {
      // 已拦截
    } finally {
      setCreating(false)
    }
  }

  // 触发导出
  const handleExport = async () => {
    if (!activeDataset) return
    setExporting(true)
    try {
      const res = await datasetsApi.export(activeDataset.id, {
        format: exportFormat,
        split_include: ['train', 'val', 'test'],
        version_name: exportVersionName,
      })
      setExportTask({ version_id: res.version_id, status: 'exporting' })
      setExportModal(false)
      message.info('导出任务已启动，完成后自动通知')
    } catch {
      // 已拦截
    } finally {
      setExporting(false)
    }
  }

  // 构建子集
  const handleCreateSubset = async () => {
    if (!activeDataset) return
    try {
      const values = await subsetForm.validateFields()
      setCreatingSubset(true)
      const tags = values.tags ? (values.tags as string).split(',').map((t: string) => t.trim()).filter(Boolean) : []
      const res = await datasetsApi.createSubset(activeDataset.id, {
        name: values.name,
        filter: { tags, annotation_status: values.annotation_status, split: values.split },
        target_split: values.target_split,
      })
      message.success(`子数据集创建成功，包含 ${res.sample_count} 个样本`)
      setSubsetModal(false)
      subsetForm.resetFields()
      await loadDatasets(page)
    } catch {
      // 已拦截
    } finally {
      setCreatingSubset(false)
    }
  }

  const datasetColumns = [
    {
      title: '数据集名称',
      dataIndex: 'name',
      render: (name: string, record: Dataset) => (
        <Button
          type="link"
          style={{ padding: 0, fontWeight: activeDataset?.id === record.id ? 600 : 400 }}
          onClick={() => selectDataset(record)}
        >
          {name}
        </Button>
      ),
    },
    {
      title: '模态',
      dataIndex: 'modality',
      width: 64,
      render: (m: Modality) => (
        <Tag style={{ fontSize: 11 }}>
          {{ image: '图像', video: '视频', radar: '雷达' }[m]}
        </Tag>
      ),
    },
    {
      title: '样本数',
      width: 72,
      render: (_: unknown, record: Dataset) => record.stats?.total_samples ?? '-',
    },
    {
      title: '操作',
      width: 100,
      render: (_: unknown, record: Dataset) => (
        <Space size={4}>
          <Tooltip title="导出数据集">
            <Button size="small" type="text" icon={<ExportOutlined />}
              onClick={() => { setActiveDataset(record); setExportModal(true) }} />
          </Tooltip>
          <Tooltip title="构建子集">
            <Button size="small" type="text" icon={<ForkOutlined />}
              onClick={() => { setActiveDataset(record); setSubsetModal(true) }} />
          </Tooltip>
        </Space>
      ),
    },
  ]

  return (
    <PageShell
      title="样本集管理"
      description="管理训练数据集，通过 FiftyOne 可视化浏览，支持筛选、子集构建、COCO/YOLO 导出"
      extra={
        <Space>
          {exportTask?.status === 'exporting' && (
            <Text style={{ fontSize: 13, color: '#2563EB' }}>导出进行中...</Text>
          )}
          <Button icon={<PlusOutlined />} type="primary" onClick={() => setCreateModal(true)}>
            新建数据集
          </Button>
        </Space>
      }
    >
      <Row gutter={24} style={{ height: 'calc(100vh - 180px)' }}>
        {/* 左侧：数据集列表 + 详情 */}
        <Col span={7} style={{ height: '100%', display: 'flex', flexDirection: 'column', gap: 16 }}>
          <Card
            title={<span style={{ fontWeight: 500 }}>数据集列表</span>}
            extra={<Button size="small" icon={<ReloadOutlined />} onClick={() => loadDatasets(1)} />}
            style={{ flexShrink: 0 }}
          >
            <Table
              rowKey="id"
              columns={datasetColumns}
              dataSource={datasets}
              loading={loading}
              size="small"
              rowClassName={(r) => r.id === activeDataset?.id ? 'ant-table-row-selected' : ''}
              pagination={{
                current: page, pageSize: 10, total,
                showSizeChanger: false,
                onChange: (p) => { setPage(p); loadDatasets(p) },
              }}
              locale={{ emptyText: '暂无数据集' }}
            />
          </Card>

          {/* 数据集统计详情 */}
          {activeDataset?.stats && (
            <Card title={<span style={{ fontWeight: 500 }}>{activeDataset.name}</span>} size="small">
              <Row gutter={8} style={{ marginBottom: 12 }}>
                <Col span={8}>
                  <Statistic
                    title={<span style={{ fontSize: 11, color: '#6B7280' }}>总样本</span>}
                    value={activeDataset.stats.total_samples}
                    valueStyle={{ fontSize: 20 }}
                  />
                </Col>
                <Col span={8}>
                  <Statistic
                    title={<span style={{ fontSize: 11, color: '#6B7280' }}>原始</span>}
                    value={activeDataset.stats.original_count}
                    valueStyle={{ fontSize: 20 }}
                  />
                </Col>
                <Col span={8}>
                  <Statistic
                    title={<span style={{ fontSize: 11, color: '#6B7280' }}>增强</span>}
                    value={activeDataset.stats.augmented_count}
                    valueStyle={{ fontSize: 20 }}
                  />
                </Col>
              </Row>
              <div style={{ marginBottom: 10 }}>
                <Text style={{ fontSize: 12, color: '#6B7280', display: 'block', marginBottom: 4 }}>
                  标注完成率
                </Text>
                <Progress
                  percent={Math.round((activeDataset.stats.annotated_ratio ?? 0) * 100)}
                  size="small"
                />
              </div>
              <div style={{ marginBottom: 10 }}>
                <Text style={{ fontSize: 12, color: '#6B7280', display: 'block', marginBottom: 6 }}>
                  数据划分
                </Text>
                <List
                  size="small"
                  dataSource={Object.entries(activeDataset.stats.split ?? {})}
                  renderItem={([split, count]) => (
                    <List.Item style={{ padding: '3px 0', border: 'none' }}>
                      <Text style={{ fontSize: 12 }}>{split}</Text>
                      <Tag style={{ fontSize: 11 }}>{count}</Tag>
                    </List.Item>
                  )}
                />
              </div>
              <div>
                <Text style={{ fontSize: 12, color: '#6B7280', display: 'block', marginBottom: 6 }}>
                  类别分布
                </Text>
                <ClassBar distribution={activeDataset.stats.class_distribution ?? {}} />
              </div>
            </Card>
          )}
        </Col>

        {/* 右侧：FiftyOne iframe */}
        <Col span={17} style={{ height: '100%' }}>
          <Card
            bodyStyle={{ padding: 0, height: '100%', display: 'flex', flexDirection: 'column' }}
            style={{ height: '100%' }}
          >
            <div
              style={{
                height: 48, padding: '0 16px', borderBottom: '1px solid #E5E7EB',
                display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                flexShrink: 0, background: '#FFFFFF',
              }}
            >
              <Space>
                {activeDataset ? (
                  <>
                    <FilterOutlined style={{ color: '#6B7280' }} />
                    <Text style={{ fontWeight: 500 }}>{activeDataset.name}</Text>
                    <Text type="secondary" style={{ fontSize: 12 }}>
                      在 FiftyOne 中浏览和筛选样本
                    </Text>
                  </>
                ) : (
                  <Text type="secondary">在左侧选择一个数据集，FiftyOne 将在此区域加载</Text>
                )}
              </Space>
              {activeDataset && (
                <Space>
                  <Button size="small" icon={<ExportOutlined />} onClick={() => setExportModal(true)}>
                    导出
                  </Button>
                  <Button size="small" icon={<ForkOutlined />} onClick={() => setSubsetModal(true)}>
                    构建子集
                  </Button>
                </Space>
              )}
            </div>

            {activeDataset && browseUrl ? (
              <iframe
                key={activeDataset.id}
                src={browseUrl}
                style={{ flex: 1, width: '100%', border: 'none', display: 'block' }}
                title="FiftyOne Dataset Browser"
              />
            ) : (
              <div
                style={{
                  flex: 1, display: 'flex', flexDirection: 'column',
                  alignItems: 'center', justifyContent: 'center', gap: 8,
                }}
              >
                <div style={{ fontSize: 48 }}>🗃️</div>
                <Text style={{ fontSize: 15, color: '#6B7280' }}>
                  {activeDataset ? '正在加载 FiftyOne...' : '选择数据集后，FiftyOne 可视化界面将在此处显示'}
                </Text>
                <Text style={{ fontSize: 13, color: '#9CA3AF' }}>
                  确保 FiftyOne App 服务已启动（localhost:5151）
                </Text>
              </div>
            )}
          </Card>
        </Col>
      </Row>

      {/* 创建数据集弹窗 */}
      <Modal
        title="新建数据集"
        open={createModal}
        onOk={handleCreate}
        onCancel={() => { setCreateModal(false); createForm.resetFields() }}
        confirmLoading={creating}
        okText="创建"
        cancelText="取消"
        width={440}
      >
        <Form form={createForm} layout="vertical" style={{ marginTop: 16 }}>
          <Form.Item name="name" label="数据集名称" rules={[{ required: true }]}>
            <Input placeholder="目标检测数据集 v1" />
          </Form.Item>
          <Form.Item name="description" label="描述">
            <Input.TextArea rows={2} placeholder="（可选）数据集说明" />
          </Form.Item>
          <Row gutter={16}>
            <Col span={12}>
              <Form.Item name="modality" label="数据模态" rules={[{ required: true }]}>
                <Select options={MODALITY_OPTS} />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="task_type" label="任务类型" rules={[{ required: true }]}>
                <Select options={TASK_TYPE_OPTS} />
              </Form.Item>
            </Col>
          </Row>
        </Form>
      </Modal>

      {/* 导出弹窗 */}
      <Modal
        title={`导出数据集：${activeDataset?.name ?? ''}`}
        open={exportModal}
        onOk={handleExport}
        onCancel={() => setExportModal(false)}
        confirmLoading={exporting}
        okText="开始导出"
        cancelText="取消"
        width={400}
      >
        <div style={{ marginTop: 16, display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div>
            <Text style={{ display: 'block', marginBottom: 6, fontSize: 13, color: '#374151' }}>导出格式</Text>
            <Select value={exportFormat} onChange={(v) => setExportFormat(v)} options={FORMAT_OPTS} style={{ width: '100%' }} />
          </div>
          <div>
            <Text style={{ display: 'block', marginBottom: 6, fontSize: 13, color: '#374151' }}>版本名称</Text>
            <Input value={exportVersionName} onChange={(e) => setExportVersionName(e.target.value)} placeholder="v1.0" />
          </div>
        </div>
      </Modal>

      {/* 构建子集弹窗 */}
      <Modal
        title={`构建子数据集（来源：${activeDataset?.name ?? ''}）`}
        open={subsetModal}
        onOk={handleCreateSubset}
        onCancel={() => { setSubsetModal(false); subsetForm.resetFields() }}
        confirmLoading={creatingSubset}
        okText="创建子集"
        cancelText="取消"
        width={480}
      >
        <Form form={subsetForm} layout="vertical" style={{ marginTop: 16 }}>
          <Form.Item name="name" label="子集名称" rules={[{ required: true }]}>
            <Input placeholder="雨天-海面背景子集" />
          </Form.Item>
          <Divider orientation="left" orientationMargin={0}>
            <Text style={{ fontSize: 12, color: '#6B7280' }}>筛选条件</Text>
          </Divider>
          <Row gutter={12}>
            <Col span={12}>
              <Form.Item name="annotation_status" label="标注状态">
                <Select allowClear placeholder="全部" options={[
                  { value: 'annotated', label: '已标注' },
                  { value: 'unannotated', label: '未标注' },
                ]} />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="split" label="数据划分">
                <Select allowClear placeholder="全部" options={[
                  { value: 'train', label: 'train' },
                  { value: 'val', label: 'val' },
                  { value: 'test', label: 'test' },
                ]} />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item name="tags" label="标签筛选" extra="多个标签用逗号分隔">
            <Input placeholder="rain, sea_background" />
          </Form.Item>
          <Form.Item name="target_split" label="目标划分" rules={[{ required: true }]}>
            <Select options={[
              { value: 'train', label: 'train' },
              { value: 'val', label: 'val' },
              { value: 'test', label: 'test' },
            ]} />
          </Form.Item>
        </Form>
      </Modal>
    </PageShell>
  )
}
