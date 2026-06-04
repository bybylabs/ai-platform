import { useState, useEffect, useCallback, useRef } from 'react'
import {
  Row, Col, Card, Button, Select, Table, Tag, Slider, Input,
  Image, Progress, Space, Typography, Spin, Alert, Divider,
  message, Tooltip, InputNumber,
} from 'antd'
import {
  PlusOutlined, DeleteOutlined, PlayCircleOutlined, EyeOutlined,
} from '@ant-design/icons'
import PageShell from '@/components/layout/PageShell'
import { augmentationApi } from '@/services/augmentation'
import { samplesApi } from '@/services/samples'
import type { AugmentationOperation, AugmentationPipelineStep, Sample, Modality, BatchAugmentTask } from '@/types'

const { Text } = Typography

const MODALITY_OPTIONS = [
  { value: 'image', label: '图像' },
  { value: 'video', label: '视频' },
  { value: 'radar', label: '雷达' },
]

const CATEGORY_LABELS: Record<string, string> = {
  geometric: '几何变换', color: '颜色增强', noise: '噪声', blur: '模糊', generative: 'GAN 生成',
}
const CATEGORY_COLOR: Record<string, string> = {
  geometric: 'blue', color: 'orange', noise: 'purple', blur: 'cyan', generative: 'magenta',
}
const ANNOTATION_HANDLING_LABELS: Record<string, string> = {
  transform: '坐标同步变换', copy: '直接继承', none: '不继承（需重新标注）',
}

// 渲染单个参数的控件
function ParamControl({
  name, schema, value, onChange,
}: {
  name: string
  schema: Record<string, unknown>
  value: unknown
  onChange: (v: unknown) => void
}) {
  const type = schema.type as string
  if (type === 'select') {
    const opts = (schema.options as string[]).map((o) => ({ value: o, label: o }))
    return <Select size="small" options={opts} value={value} onChange={onChange} style={{ width: 140 }} />
  }
  if (type === 'float' || type === 'int') {
    const range = schema.range as [number, number] | undefined
    if (range) {
      return (
        <Slider
          min={range[0]} max={range[1]}
          step={type === 'int' ? 1 : 0.05}
          value={value as number}
          onChange={onChange}
          style={{ width: 160 }}
        />
      )
    }
    return (
      <InputNumber
        size="small" value={value as number} onChange={onChange}
        min={0} style={{ width: 100 }}
      />
    )
  }
  return <Input size="small" value={String(value)} onChange={(e) => onChange(e.target.value)} style={{ width: 120 }} />
}

export default function AugmentationPage() {
  const [modality, setModality] = useState<Modality>('image')
  const [operations, setOperations] = useState<AugmentationOperation[]>([])
  const [loadingOps, setLoadingOps] = useState(false)

  // pipeline 步骤列表（用于配置增强流水线）
  const [pipeline, setPipeline] = useState<AugmentationPipelineStep[]>([])
  const [selectedOp, setSelectedOp] = useState<string>('')

  // 预览
  const [previewSampleId, setPreviewSampleId] = useState<string>('')
  const [previewSamples, setPreviewSamples] = useState<Sample[]>([])
  const [previewing, setPreviewing] = useState(false)
  const [previewResult, setPreviewResult] = useState<{ original_url: string; augmented_url: string } | null>(null)

  // 批量增强
  const [batchTask, setBatchTask] = useState<BatchAugmentTask | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [repeatCount, setRepeatCount] = useState(3)
  const [outputTag, setOutputTag] = useState('aug_v1')
  const pollingRef = useRef<ReturnType<typeof setInterval> | null>(null)

  // 加载增强操作
  const loadOperations = useCallback(async () => {
    setLoadingOps(true)
    try {
      const ops = await augmentationApi.listOperations(modality)
      setOperations(ops)
      setPipeline([])
      setSelectedOp('')
    } catch {
      // 已拦截
    } finally {
      setLoadingOps(false)
    }
  }, [modality])

  useEffect(() => { loadOperations() }, [loadOperations])

  // 加载预览可用的样本
  useEffect(() => {
    samplesApi.list({ modality, status: 'ready', page: 1, page_size: 50 })
      .then((res) => setPreviewSamples(res.items))
      .catch(() => {})
  }, [modality])

  // 轮询批量任务
  useEffect(() => {
    if (!batchTask || batchTask.status !== 'running') return
    pollingRef.current = setInterval(async () => {
      try {
        const updated = await augmentationApi.getBatchStatus(batchTask.task_id)
        setBatchTask(updated)
        if (updated.status !== 'running') {
          clearInterval(pollingRef.current!)
          pollingRef.current = null
          if (updated.status === 'completed') {
            message.success(
              `增强完成！生成 ${updated.generated_count} 个样本` +
              (updated.gan_samples_need_annotation
                ? `，其中 ${updated.gan_samples_need_annotation} 个 GAN 样本需要重新标注`
                : '')
            )
          } else {
            message.error('批量增强任务失败')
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
  }, [batchTask])

  // 添加步骤到 pipeline
  const addStep = () => {
    if (!selectedOp) return
    const op = operations.find((o) => o.name === selectedOp)
    if (!op) return
    // 使用 params_schema 中的 default 值初始化参数
    const defaultParams: Record<string, unknown> = {}
    Object.entries(op.params_schema).forEach(([k, v]) => {
      const schema = v as Record<string, unknown>
      defaultParams[k] = schema.default ?? (schema.type === 'float' ? 0.2 : schema.type === 'int' ? 1 : '')
    })
    setPipeline((prev) => [...prev, { operation: selectedOp, params: defaultParams }])
    setSelectedOp('')
  }

  const removeStep = (idx: number) => {
    setPipeline((prev) => prev.filter((_, i) => i !== idx))
  }

  const updateStepParam = (stepIdx: number, paramName: string, value: unknown) => {
    setPipeline((prev) =>
      prev.map((step, i) =>
        i === stepIdx ? { ...step, params: { ...step.params, [paramName]: value } } : step
      )
    )
  }

  // 预览
  const handlePreview = async () => {
    if (!previewSampleId) { message.warning('请先选择预览样本'); return }
    if (pipeline.length === 0) { message.warning('请先添加增强步骤'); return }
    setPreviewing(true)
    setPreviewResult(null)
    try {
      const res = await augmentationApi.preview({ sample_id: previewSampleId, pipeline })
      setPreviewResult(res)
    } catch {
      // 已拦截
    } finally {
      setPreviewing(false)
    }
  }

  // 批量增强
  const handleBatch = async () => {
    if (pipeline.length === 0) { message.warning('请先添加增强步骤'); return }
    setSubmitting(true)
    try {
      const res = await augmentationApi.startBatch({
        source: { type: 'samples', sample_ids: previewSampleId ? [previewSampleId] : undefined } as never,
        pipeline,
        repeat_count: repeatCount,
        output_tag: outputTag,
      })
      setBatchTask({ task_id: res.task_id, status: 'running', progress: 0, generated_count: 0, failed_count: 0 })
      message.info(`批量增强任务已启动，预计生成 ${res.estimated_count} 个样本`)
    } catch {
      // 已拦截
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <PageShell
      title="数据增强"
      description="配置增强流水线，对已标注样本进行几何变换、颜色增强、噪声、GAN 生成等操作"
    >
      <Row gutter={24}>
        {/* 左侧：操作选择与 pipeline 配置 */}
        <Col span={10}>
          {/* 模态选择 */}
          <Card size="small" style={{ marginBottom: 16 }}>
            <Space>
              <Text strong style={{ color: '#374151' }}>数据模态：</Text>
              <Select
                value={modality}
                onChange={(v) => setModality(v as Modality)}
                options={MODALITY_OPTIONS}
                style={{ width: 120 }}
              />
            </Space>
          </Card>

          {/* 操作库 */}
          <Card
            title={<span style={{ fontWeight: 500 }}>增强操作库</span>}
            style={{ marginBottom: 16 }}
            loading={loadingOps}
          >
            <Space.Compact style={{ width: '100%', marginBottom: 12 }}>
              <Select
                placeholder="选择增强操作"
                value={selectedOp || undefined}
                onChange={setSelectedOp}
                style={{ flex: 1 }}
                options={operations.map((op) => ({
                  value: op.name,
                  label: (
                    <Space>
                      <Tag color={CATEGORY_COLOR[op.category]} style={{ fontSize: 11 }}>
                        {CATEGORY_LABELS[op.category]}
                      </Tag>
                      {op.display_name}
                    </Space>
                  ),
                }))}
                showSearch
                filterOption={(input, option) =>
                  String(option?.value ?? '').toLowerCase().includes(input.toLowerCase())
                }
              />
              <Button icon={<PlusOutlined />} type="primary" onClick={addStep} disabled={!selectedOp}>
                添加
              </Button>
            </Space.Compact>

            {operations.length === 0 && !loadingOps && (
              <Alert type="info" message="加载操作列表失败，请确认增强服务已启动" showIcon />
            )}
          </Card>

          {/* Pipeline 步骤列表 */}
          <Card title={<span style={{ fontWeight: 500 }}>增强流水线（{pipeline.length} 步）</span>}>
            {pipeline.length === 0 ? (
              <div style={{ textAlign: 'center', padding: '24px 0', color: '#9CA3AF' }}>
                从操作库中添加步骤构建流水线
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                {pipeline.map((step, idx) => {
                  const op = operations.find((o) => o.name === step.operation)
                  return (
                    <div
                      key={idx}
                      style={{
                        border: '1px solid #E5E7EB',
                        borderRadius: 8,
                        padding: '10px 12px',
                        background: '#FAFAFA',
                      }}
                    >
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }}>
                        <Space size={6}>
                          <Text style={{ fontSize: 12, color: '#9CA3AF' }}>#{idx + 1}</Text>
                          <Text style={{ fontWeight: 500, fontSize: 13 }}>{op?.display_name ?? step.operation}</Text>
                          {op && (
                            <Tooltip title={`标注处理：${ANNOTATION_HANDLING_LABELS[op.annotation_handling]}`}>
                              <Tag color={op.annotation_handling === 'none' ? 'warning' : 'default'} style={{ fontSize: 11 }}>
                                {op.annotation_handling === 'transform' ? '坐标变换' : op.annotation_handling === 'copy' ? '继承' : '不继承'}
                              </Tag>
                            </Tooltip>
                          )}
                        </Space>
                        <Button
                          type="text" danger size="small" icon={<DeleteOutlined />}
                          onClick={() => removeStep(idx)}
                        />
                      </div>
                      {op && Object.keys(op.params_schema).length > 0 && (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                          {Object.entries(op.params_schema).map(([paramName, schema]) => (
                            <div key={paramName} style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                              <Text style={{ fontSize: 12, color: '#6B7280', width: 100, flexShrink: 0 }}>
                                {paramName}
                              </Text>
                              <ParamControl
                                name={paramName}
                                schema={schema as Record<string, unknown>}
                                value={step.params[paramName]}
                                onChange={(v) => updateStepParam(idx, paramName, v)}
                              />
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
            )}
          </Card>
        </Col>

        {/* 右侧：预览与批量执行 */}
        <Col span={14}>
          {/* 预览区域 */}
          <Card
            title={<span style={{ fontWeight: 500 }}>增强效果预览</span>}
            extra={
              <Button
                icon={<EyeOutlined />}
                onClick={handlePreview}
                loading={previewing}
                disabled={pipeline.length === 0}
              >
                预览
              </Button>
            }
            style={{ marginBottom: 16 }}
          >
            <div style={{ marginBottom: 12 }}>
              <Text style={{ marginRight: 8, fontSize: 13 }}>选择预览样本：</Text>
              <Select
                placeholder="选择样本"
                value={previewSampleId || undefined}
                onChange={setPreviewSampleId}
                style={{ width: 240 }}
                options={previewSamples.map((s) => ({ value: s.id, label: s.name }))}
                showSearch
                filterOption={(input, option) =>
                  String(option?.label ?? '').toLowerCase().includes(input.toLowerCase())
                }
              />
            </div>

            {previewing ? (
              <div style={{ textAlign: 'center', padding: 40 }}>
                <Spin tip="生成增强预览中..." />
              </div>
            ) : previewResult ? (
              <Row gutter={16}>
                <Col span={12}>
                  <Text style={{ fontSize: 12, color: '#6B7280', display: 'block', marginBottom: 6 }}>原始样本</Text>
                  <Image
                    src={previewResult.original_url}
                    style={{ width: '100%', borderRadius: 8, border: '1px solid #E5E7EB' }}
                    alt="原始样本"
                  />
                </Col>
                <Col span={12}>
                  <Text style={{ fontSize: 12, color: '#6B7280', display: 'block', marginBottom: 6 }}>增强结果</Text>
                  <Image
                    src={previewResult.augmented_url}
                    style={{ width: '100%', borderRadius: 8, border: '1px solid #E5E7EB' }}
                    alt="增强结果"
                  />
                </Col>
              </Row>
            ) : (
              <div style={{ textAlign: 'center', padding: '32px 0', color: '#9CA3AF' }}>
                配置流水线后点击「预览」查看增强效果
              </div>
            )}
          </Card>

          {/* 批量增强 */}
          <Card title={<span style={{ fontWeight: 500 }}>批量执行增强</span>}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              <Row gutter={16}>
                <Col span={12}>
                  <Text style={{ fontSize: 13, display: 'block', marginBottom: 6, color: '#374151' }}>
                    每个样本重复次数
                  </Text>
                  <InputNumber
                    min={1} max={20} value={repeatCount}
                    onChange={(v) => setRepeatCount(v ?? 1)}
                    style={{ width: '100%' }}
                  />
                </Col>
                <Col span={12}>
                  <Text style={{ fontSize: 13, display: 'block', marginBottom: 6, color: '#374151' }}>
                    输出标签
                  </Text>
                  <Input
                    value={outputTag}
                    onChange={(e) => setOutputTag(e.target.value)}
                    placeholder="aug_v1"
                  />
                </Col>
              </Row>

              <Alert
                type="info"
                showIcon
                message="批量增强数据源"
                description="当前配置将对「数据上传」中所有已就绪的图像样本执行增强。如需指定数据集，请先在「样本集管理」页创建数据集。"
              />

              <Button
                type="primary"
                icon={<PlayCircleOutlined />}
                onClick={handleBatch}
                loading={submitting}
                disabled={pipeline.length === 0 || (batchTask?.status === 'running')}
                size="large"
                block
              >
                启动批量增强
              </Button>

              {/* 批量任务进度 */}
              {batchTask && (
                <>
                  <Divider style={{ margin: '8px 0' }} />
                  <div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 6 }}>
                      <Text style={{ fontSize: 13 }}>
                        {batchTask.status === 'running' ? '增强进行中...' :
                          batchTask.status === 'completed' ? '增强完成' : '增强失败'}
                      </Text>
                      <Text style={{ fontSize: 13, color: '#6B7280' }}>
                        已生成 {batchTask.generated_count ?? 0} 个
                      </Text>
                    </div>
                    <Progress
                      percent={Math.round((batchTask.progress ?? 0) * 100)}
                      status={batchTask.status === 'failed' ? 'exception' :
                        batchTask.status === 'completed' ? 'success' : 'active'}
                    />
                    {batchTask.gan_samples_need_annotation && batchTask.gan_samples_need_annotation > 0 && (
                      <Alert
                        type="warning"
                        showIcon
                        style={{ marginTop: 8 }}
                        message={`${batchTask.gan_samples_need_annotation} 个 GAN 生成样本需要重新标注后才能加入数据集`}
                      />
                    )}
                  </div>
                </>
              )}
            </div>
          </Card>
        </Col>
      </Row>
    </PageShell>
  )
}
