import { useState, useEffect, useCallback, useRef } from 'react'
import {
  Row, Col, Card, Button, Select, Table, Tag, Space, Typography,
  Modal, Form, Input, message, Spin, Alert,
} from 'antd'
import {
  PlayCircleOutlined, StopOutlined, PlusOutlined, ReloadOutlined,
} from '@ant-design/icons'
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip as RechartsTooltip, Legend, ResponsiveContainer,
} from 'recharts'
import PageShell from '@/components/layout/PageShell'
import { trainingApi } from '@/services/training'
import { datasetsApi } from '@/services/datasets'
import { useTrainingStore } from '@/store/trainingStore'
import type { TrainingJob, JobStatus, Dataset, DatasetVersion } from '@/types'

const { Text } = Typography

const STATUS_TAG: Record<JobStatus, { label: string; color: string }> = {
  pending:   { label: '等待中', color: 'default' },
  running:   { label: '训练中', color: 'processing' },
  completed: { label: '已完成', color: 'success' },
  failed:    { label: '失败', color: 'error' },
  stopped:   { label: '已停止', color: 'warning' },
}

export default function JobsPage() {
  const [jobs, setJobs] = useState<TrainingJob[]>([])
  const [loading, setLoading] = useState(false)
  const [activeJob, setActiveJob] = useState<TrainingJob | null>(null)

  // 启动训练弹窗
  const [startModal, setStartModal] = useState(false)
  const [form] = Form.useForm()
  const [starting, setStarting] = useState(false)

  // 数据集版本选择
  const [datasets, setDatasets] = useState<Dataset[]>([])
  const [datasetVersions, setDatasetVersions] = useState<DatasetVersion[]>([])

  // WebSocket 状态（from trainingStore）
  const { metrics, logs, wsConnected, connectToJob, disconnectFromJob, jobStatus } = useTrainingStore()
  const logsEndRef = useRef<HTMLDivElement>(null)

  const loadJobs = useCallback(async () => {
    setLoading(true)
    try {
      // 通过 GET /api/training/experiments 获取任务列表（作为实验记录展示）
      // 注：目前后端没有 GET /api/training/jobs（列表接口），用 experiments 替代
      const res = await trainingApi.listExperiments({ page: 1, page_size: 20 })
      // 将实验记录转换为 job 格式展示
      const jobList: TrainingJob[] = res.items.map((exp) => ({
        id: exp.job_id,
        status: exp.status,
        best_metric: exp.metrics,
        started_at: exp.created_at,
        model_config: {
          name: String(exp.config?.backbone ?? ''),
          backbone: String(exp.config?.backbone ?? ''),
          task_type: 'detection',
          num_classes: 0,
          input_size: '640x640',
          hyperparams: exp.config ?? {},
        },
      }))
      setJobs(jobList)
    } catch {
      setJobs([])
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadJobs()
    // 加载数据集列表（用于启动训练弹窗）
    datasetsApi.list({ page: 1, page_size: 100 })
      .then((res) => setDatasets(res.items))
      .catch(() => {})
    return () => disconnectFromJob()
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  // 日志区域自动滚动到底部
  useEffect(() => {
    logsEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [logs])

  // 切换激活任务时连接 WebSocket
  const handleSelectJob = (job: TrainingJob) => {
    if (activeJob?.id === job.id) return
    setActiveJob(job)
    if (job.status === 'running') {
      connectToJob(job.id)
    } else {
      disconnectFromJob()
    }
  }

  // 数据集选择后获取导出版本
  const handleDatasetChange = async (datasetId: string) => {
    form.setFieldValue('dataset_version_id', undefined)
    setDatasetVersions([])
    if (!datasetId) return
    try {
      // 尝试获取该数据集最近一次导出
      // 实际应有专门接口，此处用 export 状态查询暂代
      setDatasetVersions([]) // 演示：版本由用户手动输入
    } catch {
      // 已拦截
    }
  }

  // 启动训练
  const handleStart = async () => {
    try {
      const values = await form.validateFields()
      setStarting(true)
      const res = await trainingApi.startJob({
        model_config_id: values.model_config_id,
        dataset_version_id: values.dataset_version_id,
        experiment_name: values.experiment_name,
      })
      message.success(`训练任务已启动（Job ID: ${res.job_id.slice(0, 8)}...）`)
      setStartModal(false)
      form.resetFields()
      await loadJobs()
      // 自动选中并监听新任务
      const newJob: TrainingJob = { id: res.job_id, status: 'running' }
      setActiveJob(newJob)
      connectToJob(res.job_id)
    } catch {
      // 已拦截
    } finally {
      setStarting(false)
    }
  }

  // 停止训练
  const handleStop = async (jobId: string) => {
    try {
      await trainingApi.stopJob(jobId)
      message.success('停止指令已发送')
      await loadJobs()
    } catch {
      // 已拦截
    }
  }

  const jobColumns = [
    {
      title: 'Job ID',
      dataIndex: 'id',
      width: 100,
      render: (id: string, record: TrainingJob) => (
        <Button
          type="link"
          style={{ padding: 0, fontWeight: activeJob?.id === id ? 600 : 400, fontSize: 12 }}
          onClick={() => handleSelectJob(record)}
        >
          {id.slice(0, 8)}...
        </Button>
      ),
    },
    {
      title: '骨干网络',
      width: 100,
      render: (_: unknown, record: TrainingJob) => (
        <Text style={{ fontSize: 12 }}>{record.model_config?.backbone ?? '-'}</Text>
      ),
    },
    {
      title: '状态',
      dataIndex: 'status',
      width: 90,
      render: (s: JobStatus) => {
        const cfg = STATUS_TAG[s] ?? { label: s, color: 'default' }
        return <Tag color={cfg.color} style={{ fontSize: 11 }}>{cfg.label}</Tag>
      },
    },
    {
      title: '最佳指标',
      width: 90,
      render: (_: unknown, record: TrainingJob) => {
        const map50 = record.best_metric?.map50 ?? record.best_metric?.['map50']
        return map50 != null ? (
          <Text style={{ fontSize: 12, color: '#059669' }}>mAP50: {(map50 * 100).toFixed(1)}%</Text>
        ) : '-'
      },
    },
    {
      title: '操作',
      width: 60,
      render: (_: unknown, record: TrainingJob) =>
        record.status === 'running' ? (
          <Button
            type="text" danger size="small" icon={<StopOutlined />}
            onClick={() => handleStop(record.id)}
          />
        ) : null,
    },
  ]

  const logColorMap: Record<string, string> = {
    info: '#E5E7EB', warning: '#F59E0B', error: '#EF4444',
  }

  return (
    <PageShell
      title="训练任务"
      description="启动和监控模型训练任务，实时查看训练日志和指标曲线"
      extra={
        <Space>
          <Button icon={<ReloadOutlined />} onClick={loadJobs} loading={loading} />
          <Button type="primary" icon={<PlayCircleOutlined />} onClick={() => setStartModal(true)}>
            启动训练
          </Button>
        </Space>
      }
    >
      <Row gutter={24} style={{ height: 'calc(100vh - 180px)' }}>
        {/* 左侧：任务列表 */}
        <Col span={7} style={{ height: '100%' }}>
          <Card
            title={<span style={{ fontWeight: 500 }}>训练任务列表</span>}
            style={{ height: '100%' }}
            bodyStyle={{ padding: '0', overflow: 'auto' }}
          >
            <Table
              rowKey="id"
              columns={jobColumns}
              dataSource={jobs}
              loading={loading}
              size="small"
              rowClassName={(r) => r.id === activeJob?.id ? 'ant-table-row-selected' : ''}
              pagination={false}
              locale={{ emptyText: '暂无训练任务' }}
            />
          </Card>
        </Col>

        {/* 右侧：实时监控 */}
        <Col span={17} style={{ height: '100%', display: 'flex', flexDirection: 'column', gap: 16 }}>
          {/* 指标曲线 */}
          <Card
            title={
              <Space>
                <span style={{ fontWeight: 500 }}>训练指标曲线</span>
                {activeJob?.status === 'running' && wsConnected && (
                  <Tag color="processing" style={{ fontSize: 11 }}>实时</Tag>
                )}
              </Space>
            }
            style={{ flex: '0 0 280px' }}
          >
            {metrics.length > 0 ? (
              <ResponsiveContainer width="100%" height={200}>
                <LineChart data={metrics} margin={{ top: 4, right: 16, bottom: 4, left: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#F3F4F6" />
                  <XAxis dataKey="epoch" tick={{ fontSize: 12, fill: '#9CA3AF' }} />
                  <YAxis tick={{ fontSize: 12, fill: '#9CA3AF' }} domain={[0, 1]} />
                  <RechartsTooltip
                    contentStyle={{ fontSize: 12, borderRadius: 8, border: '1px solid #E5E7EB' }}
                  />
                  <Legend wrapperStyle={{ fontSize: 12 }} />
                  {/* 自动渲染指标（train_loss, val_map50 等） */}
                  {metrics.length > 0 &&
                    Object.keys(metrics[0])
                      .filter((k) => k !== 'epoch')
                      .map((key, i) => (
                        <Line
                          key={key}
                          type="monotone"
                          dataKey={key}
                          name={key}
                          stroke={['#FF9D00', '#3B82F6', '#10B981', '#8B5CF6'][i % 4]}
                          dot={false}
                          strokeWidth={2}
                        />
                      ))}
                </LineChart>
              </ResponsiveContainer>
            ) : (
              <div style={{ height: 200, display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#9CA3AF' }}>
                {activeJob?.status === 'running'
                  ? <Spin tip="等待训练数据..." />
                  : '选择训练中的任务查看实时指标曲线'}
              </div>
            )}
          </Card>

          {/* 训练日志 */}
          <Card
            title={<span style={{ fontWeight: 500 }}>训练日志</span>}
            style={{ flex: 1, display: 'flex', flexDirection: 'column' }}
            bodyStyle={{ padding: 0, flex: 1, overflow: 'hidden' }}
          >
            <div
              style={{
                height: '100%',
                background: '#111827',
                borderRadius: '0 0 12px 12px',
                padding: '12px 16px',
                overflow: 'auto',
                fontFamily: "'JetBrains Mono', 'Consolas', monospace",
                fontSize: 12,
                lineHeight: 1.6,
              }}
            >
              {activeJob ? (
                logs.length > 0 ? (
                  <>
                    {logs.map((log, i) => (
                      <div key={i} style={{ color: logColorMap[log.level] ?? '#E5E7EB' }}>
                        <span style={{ color: '#6B7280', marginRight: 8 }}>
                          {new Date(log.timestamp).toLocaleTimeString('zh-CN')}
                        </span>
                        {log.message}
                      </div>
                    ))}
                    <div ref={logsEndRef} />
                  </>
                ) : (
                  <div style={{ color: '#6B7280', textAlign: 'center', paddingTop: 40 }}>
                    {activeJob.status === 'running' ? '等待日志输出...' : '该任务暂无日志'}
                  </div>
                )
              ) : (
                <div style={{ color: '#6B7280', textAlign: 'center', paddingTop: 40 }}>
                  选择左侧运行中的任务以查看实时日志
                </div>
              )}
            </div>
          </Card>
        </Col>
      </Row>

      {/* 启动训练弹窗 */}
      <Modal
        title="启动训练任务"
        open={startModal}
        onOk={handleStart}
        onCancel={() => { setStartModal(false); form.resetFields() }}
        confirmLoading={starting}
        okText="启动训练"
        cancelText="取消"
        width={480}
      >
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 16, marginTop: 12 }}
          message="请先在「模型构建」页保存模型配置，在「样本集管理」页完成数据集导出，然后填入对应 ID 启动训练。"
        />
        <Form form={form} layout="vertical">
          <Form.Item
            name="model_config_id"
            label="模型配置 ID"
            rules={[{ required: true, message: '请输入模型配置 ID' }]}
            extra="在「模型构建」页保存配置后获得"
          >
            <Input placeholder="粘贴保存配置时获取的 config_id" />
          </Form.Item>
          <Form.Item
            name="dataset_version_id"
            label={
              <Space>
                数据集版本 ID
                <Select
                  size="small"
                  placeholder="选择数据集"
                  style={{ width: 160 }}
                  options={datasets.map((d) => ({ value: d.id, label: d.name }))}
                  onChange={handleDatasetChange}
                  allowClear
                />
              </Space>
            }
            rules={[{ required: true, message: '请输入数据集版本 ID' }]}
            extra="在「样本集管理」页导出数据集后获得的 version_id"
          >
            <Input placeholder="粘贴导出时获取的 version_id" />
          </Form.Item>
          <Form.Item name="experiment_name" label="实验名称">
            <Input placeholder="detection-exp-001（可选）" />
          </Form.Item>
        </Form>
      </Modal>
    </PageShell>
  )
}
