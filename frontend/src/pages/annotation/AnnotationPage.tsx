import { useState, useEffect, useCallback, useRef } from 'react'
import {
  Row, Col, Card, Button, Table, Tag, Select, Input, Space,
  Modal, Form, Divider, Progress, message, Typography, Tooltip, Badge,
} from 'antd'
import {
  PlusOutlined, ImportOutlined, RobotOutlined, ExportOutlined,
  LinkOutlined,
} from '@ant-design/icons'
import PageShell from '@/components/layout/PageShell'
import { annotationApi } from '@/services/annotation'
import { samplesApi } from '@/services/samples'
import type { AnnotationProject, Sample, Modality, TaskType } from '@/types'

const { Text } = Typography

const MODALITY_LABELS: Record<Modality, string> = {
  image: '图像', video: '视频', radar: '雷达',
}
const TASK_TYPE_LABELS: Record<TaskType, string> = {
  detection: '目标检测', segmentation: '实例分割', classification: '图像分类',
}

// Label Studio 嵌入工具栏高度
const LS_TOOLBAR_HEIGHT = 48

export default function AnnotationPage() {
  const [projects, setProjects] = useState<AnnotationProject[]>([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [loadingProjects, setLoadingProjects] = useState(false)

  // 当前打开的项目（嵌入 LS iframe）
  const [activeProject, setActiveProject] = useState<AnnotationProject | null>(null)

  // 创建项目弹窗
  const [createModal, setCreateModal] = useState(false)
  const [createForm] = Form.useForm()
  const [creating, setCreating] = useState(false)

  // 导入样本弹窗
  const [importModal, setImportModal] = useState(false)
  const [importProject, setImportProject] = useState<AnnotationProject | null>(null)
  const [availableSamples, setAvailableSamples] = useState<Sample[]>([])
  const [selectedSampleIds, setSelectedSampleIds] = useState<string[]>([])
  const [importing, setImporting] = useState(false)

  // 自动标注状态
  const [autoAnnotateTaskId, setAutoAnnotateTaskId] = useState<string | null>(null)
  const [autoAnnotateProgress, setAutoAnnotateProgress] = useState(0)
  const pollingRef = useRef<ReturnType<typeof setInterval> | null>(null)

  // 统计数据（当前激活项目，使用 getProjectStats 返回的完整结构）
  const [stats, setStats] = useState<{
    total_tasks: number; annotated: number; unannotated: number;
    auto_annotated: number; auto_reviewed: number; manually_annotated: number;
    class_distribution: Record<string, number>;
  } | null>(null)

  const loadProjects = useCallback(async (p = page) => {
    setLoadingProjects(true)
    try {
      const res = await annotationApi.listProjects({ page: p, page_size: 10 })
      setProjects(res.items)
      setTotal(res.total)
    } catch {
      // 已拦截
    } finally {
      setLoadingProjects(false)
    }
  }, [page])

  useEffect(() => { loadProjects(1) }, []) // eslint-disable-line react-hooks/exhaustive-deps

  // 切换激活项目时刷新统计
  useEffect(() => {
    if (!activeProject) return
    annotationApi.getProjectStats(activeProject.project_id)
      .then(setStats)
      .catch(() => {})
  }, [activeProject])

  // 轮询自动标注进度
  useEffect(() => {
    if (!autoAnnotateTaskId) return
    pollingRef.current = setInterval(async () => {
      try {
        const status = await annotationApi.getAutoAnnotateStatus(autoAnnotateTaskId)
        setAutoAnnotateProgress(Math.round((status.progress ?? 0) * 100))
        if (status.status !== 'running') {
          clearInterval(pollingRef.current!)
          pollingRef.current = null
          setAutoAnnotateTaskId(null)
          if (status.status === 'completed') {
            message.success('自动标注完成')
          } else {
            message.error(`自动标注失败：${status.error ?? '未知错误'}`)
          }
          // 刷新统计
          if (activeProject) {
            annotationApi.getProjectStats(activeProject.project_id).then(setStats).catch(() => {})
          }
        }
      } catch {
        clearInterval(pollingRef.current!)
        pollingRef.current = null
        setAutoAnnotateTaskId(null)
      }
    }, 2000)
    return () => {
      if (pollingRef.current) clearInterval(pollingRef.current)
    }
  }, [autoAnnotateTaskId, activeProject])

  // 创建项目
  const handleCreate = async () => {
    try {
      const values = await createForm.validateFields()
      setCreating(true)
      const classes = (values.classes as string)
        .split(/[,，\n]/)
        .map((s: string) => s.trim())
        .filter(Boolean)
      await annotationApi.createProject({
        name: values.name,
        modality: values.modality,
        task_type: values.task_type,
        classes,
      })
      message.success('标注项目创建成功')
      setCreateModal(false)
      createForm.resetFields()
      await loadProjects(1)
    } catch {
      // 表单验证失败或 API 错误，均已处理
    } finally {
      setCreating(false)
    }
  }

  // 打开导入弹窗：加载该模态下的 ready/annotated 样本
  const openImportModal = async (project: AnnotationProject) => {
    setImportProject(project)
    setSelectedSampleIds([])
    setImportModal(true)
    try {
      const res = await samplesApi.list({ modality: project.modality, page: 1, page_size: 100 })
      setAvailableSamples(res.items.filter((s) => s.status === 'ready' || s.status === 'annotated'))
    } catch {
      // 已拦截
    }
  }

  // 执行导入
  const handleImport = async () => {
    if (!importProject || selectedSampleIds.length === 0) {
      message.warning('请选择至少一个样本')
      return
    }
    setImporting(true)
    try {
      const res = await annotationApi.importSamples(importProject.project_id, selectedSampleIds)
      message.success(`成功导入 ${res.imported_count} 个样本，跳过 ${res.skipped_count} 个`)
      setImportModal(false)
      await loadProjects(page)
    } catch {
      // 已拦截
    } finally {
      setImporting(false)
    }
  }

  // 触发自动标注
  const handleAutoAnnotate = async (project: AnnotationProject) => {
    const modelMap: Record<Modality, string> = {
      image: 'image-annotator',
      video: 'video-annotator',
      radar: 'radar-annotator',
    }
    try {
      const res = await annotationApi.autoAnnotate(project.project_id, {
        model_name: modelMap[project.modality],
        confidence_threshold: 0.5,
        sample_ids: [],
      })
      setAutoAnnotateTaskId(res.task_id)
      setAutoAnnotateProgress(0)
      message.info('自动标注任务已启动，正在处理中...')
    } catch {
      // 已拦截
    }
  }

  // 导出标注结果
  const handleExport = async (project: AnnotationProject) => {
    try {
      const res = await annotationApi.exportAnnotations(project.project_id)
      message.success(`成功导出 ${res.exported_count} 条标注到平台数据库`)
    } catch {
      // 已拦截
    }
  }

  const projectColumns = [
    {
      title: '项目名称',
      dataIndex: 'name',
      render: (name: string, record: AnnotationProject) => (
        <Button
          type="link"
          style={{ padding: 0, fontWeight: activeProject?.project_id === record.project_id ? 600 : 400 }}
          onClick={() => setActiveProject(record)}
        >
          {name}
        </Button>
      ),
    },
    {
      title: '模态',
      dataIndex: 'modality',
      width: 72,
      render: (m: Modality) => <Tag>{MODALITY_LABELS[m]}</Tag>,
    },
    {
      title: '任务类型',
      dataIndex: 'task_type',
      width: 90,
      render: (t: TaskType) => <span style={{ fontSize: 12, color: '#6B7280' }}>{TASK_TYPE_LABELS[t]}</span>,
    },
    {
      title: '进度',
      width: 120,
      render: (_: unknown, record: AnnotationProject) => {
        const pct = record.stats.total > 0
          ? Math.round((record.stats.annotated / record.stats.total) * 100)
          : 0
        return (
          <Tooltip title={`${record.stats.annotated} / ${record.stats.total}`}>
            <Progress percent={pct} size="small" style={{ margin: 0, width: 100 }} />
          </Tooltip>
        )
      },
    },
    {
      title: '操作',
      width: 180,
      render: (_: unknown, record: AnnotationProject) => (
        <Space size={4}>
          <Tooltip title="导入样本">
            <Button type="text" size="small" icon={<ImportOutlined />}
              onClick={() => openImportModal(record)} />
          </Tooltip>
          <Tooltip title="自动标注">
            <Button type="text" size="small" icon={<RobotOutlined />}
              onClick={() => handleAutoAnnotate(record)}
              loading={!!autoAnnotateTaskId} />
          </Tooltip>
          <Tooltip title="导出到平台">
            <Button type="text" size="small" icon={<ExportOutlined />}
              onClick={() => handleExport(record)} />
          </Tooltip>
          <Tooltip title="在 Label Studio 中打开">
            <Button type="text" size="small" icon={<LinkOutlined />}
              href={record.ls_url} target="_blank" />
          </Tooltip>
        </Space>
      ),
    },
  ]

  return (
    <PageShell
      title="数据标注"
      description="通过 Label Studio 对图像、视频、雷达图像进行标注，支持手动标注和自动标注"
      extra={
        <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateModal(true)}>
          新建标注项目
        </Button>
      }
    >
      <Row gutter={24} style={{ height: 'calc(100vh - 180px)' }}>
        {/* 左侧：项目列表 */}
        <Col span={8} style={{ height: '100%' }}>
          <Card
            title={<span style={{ fontWeight: 500 }}>标注项目</span>}
            style={{ height: '100%', display: 'flex', flexDirection: 'column' }}
            bodyStyle={{ flex: 1, overflow: 'auto', padding: '0' }}
          >
            {/* 自动标注进度条 */}
            {autoAnnotateTaskId && (
              <div style={{ padding: '12px 16px', borderBottom: '1px solid #F3F4F6' }}>
                <Text style={{ fontSize: 12, color: '#6B7280', display: 'block', marginBottom: 4 }}>
                  自动标注进行中...
                </Text>
                <Progress percent={autoAnnotateProgress} size="small" status="active" />
              </div>
            )}
            <Table
              rowKey="project_id"
              columns={projectColumns}
              dataSource={projects}
              loading={loadingProjects}
              size="small"
              rowClassName={(record) =>
                record.project_id === activeProject?.project_id ? 'ant-table-row-selected' : ''
              }
              pagination={{
                current: page, pageSize: 10, total,
                showSizeChanger: false,
                onChange: (p) => { setPage(p); loadProjects(p) },
              }}
              locale={{ emptyText: '暂无标注项目，请点击「新建标注项目」' }}
            />
          </Card>
        </Col>

        {/* 右侧：Label Studio iframe */}
        <Col span={16} style={{ height: '100%' }}>
          <Card
            bodyStyle={{ padding: 0, height: '100%', display: 'flex', flexDirection: 'column' }}
            style={{ height: '100%' }}
          >
            {/* 工具栏 */}
            <div
              style={{
                height: LS_TOOLBAR_HEIGHT,
                padding: '0 16px',
                borderBottom: '1px solid #E5E7EB',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                flexShrink: 0,
                background: '#FFFFFF',
              }}
            >
              <Space>
                {activeProject ? (
                  <>
                    <Badge status="processing" />
                    <Text style={{ fontWeight: 500 }}>{activeProject.name}</Text>
                    <Tag>{MODALITY_LABELS[activeProject.modality]}</Tag>
                    <Tag>{TASK_TYPE_LABELS[activeProject.task_type]}</Tag>
                  </>
                ) : (
                  <Text type="secondary">请在左侧选择一个标注项目</Text>
                )}
              </Space>
              {stats && activeProject && (
                <Space size={16}>
                  <Text style={{ fontSize: 12, color: '#6B7280' }}>
                    已标注 <Text strong>{stats.annotated}</Text> / {stats.total_tasks}
                  </Text>
                  <Text style={{ fontSize: 12, color: '#6B7280' }}>
                    自动标注 <Text strong>{stats.auto_annotated}</Text>
                  </Text>
                </Space>
              )}
            </div>

            {/* Label Studio iframe */}
            {activeProject ? (
              <iframe
                key={activeProject.project_id}
                src={activeProject.ls_url}
                style={{
                  flex: 1,
                  width: '100%',
                  border: 'none',
                  display: 'block',
                }}
                title="Label Studio"
                allow="fullscreen"
              />
            ) : (
              <div
                style={{
                  flex: 1,
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  color: '#9CA3AF',
                  flexDirection: 'column',
                  gap: 8,
                }}
              >
                <div style={{ fontSize: 48 }}>🏷️</div>
                <Text style={{ fontSize: 15, color: '#6B7280' }}>
                  在左侧选择一个标注项目，Label Studio 将在此区域加载
                </Text>
                <Text style={{ fontSize: 13, color: '#9CA3AF' }}>
                  确保 Label Studio 服务已启动（localhost:8080）
                </Text>
              </div>
            )}
          </Card>
        </Col>
      </Row>

      {/* 创建项目弹窗 */}
      <Modal
        title="新建标注项目"
        open={createModal}
        onOk={handleCreate}
        onCancel={() => { setCreateModal(false); createForm.resetFields() }}
        confirmLoading={creating}
        okText="创建"
        cancelText="取消"
        width={480}
      >
        <Form form={createForm} layout="vertical" style={{ marginTop: 16 }}>
          <Form.Item name="name" label="项目名称" rules={[{ required: true, message: '请输入项目名称' }]}>
            <Input placeholder="如：目标检测标注项目-001" />
          </Form.Item>
          <Row gutter={16}>
            <Col span={12}>
              <Form.Item name="modality" label="数据模态" rules={[{ required: true, message: '请选择模态' }]}>
                <Select placeholder="选择模态"
                  options={Object.entries(MODALITY_LABELS).map(([v, l]) => ({ value: v, label: l }))} />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="task_type" label="任务类型" rules={[{ required: true, message: '请选择任务类型' }]}>
                <Select placeholder="选择任务类型"
                  options={Object.entries(TASK_TYPE_LABELS).map(([v, l]) => ({ value: v, label: l }))} />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item
            name="classes"
            label="标注类别"
            rules={[{ required: true, message: '请输入至少一个类别' }]}
            extra="多个类别用逗号或换行分隔，如：cat, dog, bird"
          >
            <Input.TextArea
              rows={3}
              placeholder="cat, dog, bird"
            />
          </Form.Item>
        </Form>
      </Modal>

      {/* 导入样本弹窗 */}
      <Modal
        title={`导入样本到：${importProject?.name ?? ''}`}
        open={importModal}
        onOk={handleImport}
        onCancel={() => setImportModal(false)}
        confirmLoading={importing}
        okText="导入"
        cancelText="取消"
        width={600}
      >
        <Divider style={{ margin: '12px 0' }} />
        <Text type="secondary" style={{ fontSize: 12, display: 'block', marginBottom: 12 }}>
          仅显示模态匹配（{importProject ? MODALITY_LABELS[importProject.modality] : ''}）且状态为「可用」的样本
        </Text>
        <Table
          rowKey="id"
          size="small"
          dataSource={availableSamples}
          columns={[
            { title: '文件名', dataIndex: 'name', ellipsis: true },
            {
              title: '状态', dataIndex: 'status', width: 80,
              render: (s: string) => <Tag color={s === 'annotated' ? 'success' : 'processing'}>{s === 'annotated' ? '已标注' : '可用'}</Tag>,
            },
          ]}
          rowSelection={{
            selectedRowKeys: selectedSampleIds,
            onChange: (keys) => setSelectedSampleIds(keys as string[]),
          }}
          pagination={{ pageSize: 10, showSizeChanger: false }}
          locale={{ emptyText: '暂无可导入样本' }}
        />
        <Text style={{ fontSize: 12, color: '#6B7280', marginTop: 8, display: 'block' }}>
          已选 {selectedSampleIds.length} 个样本
        </Text>
      </Modal>
    </PageShell>
  )
}
