import { useState, useEffect } from 'react'
import {
  Row, Col, Card, Button, Select, Form, Input, InputNumber,
  Tag, Space, Typography, Divider, message, Tooltip,
} from 'antd'
import { SaveOutlined, InfoCircleOutlined } from '@ant-design/icons'
import PageShell from '@/components/layout/PageShell'
import { trainingApi } from '@/services/training'
import type { ModelZooItem, TaskType } from '@/types'

const { Text, Paragraph } = Typography

const TASK_TYPE_OPTS = [
  { value: 'detection', label: '目标检测' },
  { value: 'segmentation', label: '实例分割' },
  { value: 'classification', label: '图像分类' },
]
const OPTIMIZER_OPTS = ['SGD', 'Adam', 'AdamW'].map((v) => ({ value: v, label: v }))
const LR_SCHEDULER_OPTS = [
  { value: 'cosine', label: 'Cosine Annealing' },
  { value: 'step', label: 'StepLR' },
  { value: 'none', label: '无（固定学习率）' },
]

// 模型卡片
function ModelCard({
  model,
  selected,
  disabled,
  onSelect,
}: {
  model: ModelZooItem
  selected: boolean
  disabled: boolean
  onSelect: () => void
}) {
  return (
    <Card
      hoverable={!disabled}
      onClick={disabled ? undefined : onSelect}
      style={{
        border: selected ? '2px solid #FF9D00' : '1px solid #E5E7EB',
        borderRadius: 12,
        background: selected ? '#FFF7E6' : '#FFFFFF',
        cursor: disabled ? 'not-allowed' : 'pointer',
        opacity: disabled ? 0.45 : 1,
        transition: 'all 0.15s',
      }}
      bodyStyle={{ padding: '14px 16px' }}
    >
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
        <Text style={{ fontWeight: 600, fontSize: 14, color: selected ? '#FF9D00' : '#111827' }}>
          {model.display_name}
        </Text>
        <Tag style={{ fontSize: 11 }}>{model.params_count}</Tag>
      </div>
      <Text style={{ fontSize: 12, color: '#6B7280', display: 'block', margin: '4px 0 8px' }}>
        {model.description}
      </Text>
      <Space size={4} wrap>
        {model.supported_compression.map((c) => (
          <Tag key={c} color="blue" style={{ fontSize: 11 }}>{c}</Tag>
        ))}
      </Space>
    </Card>
  )
}

export default function BuildPage() {
  const [taskType, setTaskType] = useState<TaskType>('detection')
  const [zoo, setZoo] = useState<ModelZooItem[]>([])
  const [loadingZoo, setLoadingZoo] = useState(false)
  const [selectedModel, setSelectedModel] = useState<ModelZooItem | null>(null)
  const [form] = Form.useForm()
  const [saving, setSaving] = useState(false)
  const [savedConfigId, setSavedConfigId] = useState<string | null>(null)

  // 加载模型库
  const loadZoo = async (t: TaskType) => {
    setLoadingZoo(true)
    setSelectedModel(null)
    try {
      const items = await trainingApi.getModelZoo(t)
      setZoo(items)
    } catch {
      // 已拦截
    } finally {
      setLoadingZoo(false)
    }
  }

  useEffect(() => { loadZoo('detection') }, [])

  // 选择模型时，填充默认超参数
  const handleSelectModel = (model: ModelZooItem) => {
    setSelectedModel(model)
    const hp = model.default_hyperparams as Record<string, unknown>
    form.setFieldsValue({
      backbone: model.name,
      epochs: hp.epochs ?? 100,
      lr: hp.lr ?? 0.01,
      batch_size: hp.batch_size ?? 16,
      imgsz: hp.imgsz ?? 640,
      optimizer: hp.optimizer ?? 'SGD',
    })
  }

  // 保存模型配置
  const handleSave = async () => {
    try {
      const values = await form.validateFields()
      setSaving(true)
      const res = await trainingApi.createConfig({
        name: values.name,
        backbone: values.backbone,
        task_type: taskType,
        num_classes: values.num_classes,
        input_size: `${values.imgsz}x${values.imgsz}`,
        hyperparams: {
          epochs: values.epochs,
          lr: values.lr,
          batch_size: values.batch_size,
          optimizer: values.optimizer,
        },
        training_strategy: {
          warmup_epochs: values.warmup_epochs ?? 3,
          lr_scheduler: values.lr_scheduler ?? 'cosine',
          early_stopping_patience: values.early_stopping_patience ?? 10,
        },
      })
      setSavedConfigId(res.config_id)
      message.success('模型配置已保存，可在「训练任务」页启动训练')
    } catch {
      // 已拦截
    } finally {
      setSaving(false)
    }
  }

  return (
    <PageShell
      title="模型构建"
      description="从内置模型库中选择骨干网络，配置超参数和训练策略，保存配置后在「训练任务」页启动训练"
    >
      <Row gutter={24}>
        {/* 左侧：模型库 */}
        <Col span={10}>
          <Card
            title={<span style={{ fontWeight: 500 }}>选择基础模型</span>}
            extra={
              <Select
                value={taskType}
                onChange={(v) => { setTaskType(v as TaskType); loadZoo(v as TaskType) }}
                options={TASK_TYPE_OPTS}
                style={{ width: 120 }}
                size="small"
              />
            }
            loading={loadingZoo}
          >
            <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              {zoo.map((model) => {
                const compatible = model.task_types.includes(taskType)
                return (
                  <ModelCard
                    key={model.name}
                    model={model}
                    selected={selectedModel?.name === model.name}
                    disabled={!compatible}
                    onSelect={() => handleSelectModel(model)}
                  />
                )
              })}
              {zoo.length === 0 && !loadingZoo && (
                <Text type="secondary" style={{ textAlign: 'center', display: 'block', padding: '20px 0' }}>
                  暂无可用模型，请确认训练管理服务已启动
                </Text>
              )}
            </div>
          </Card>
        </Col>

        {/* 右侧：超参配置 */}
        <Col span={14}>
          <Card
            title={
              <Space>
                <span style={{ fontWeight: 500 }}>超参数配置</span>
                {selectedModel && (
                  <Tag color="orange">{selectedModel.display_name}</Tag>
                )}
              </Space>
            }
            extra={
              <Button
                type="primary"
                icon={<SaveOutlined />}
                onClick={handleSave}
                loading={saving}
                disabled={!selectedModel}
              >
                保存配置
              </Button>
            }
          >
            {savedConfigId && (
              <div
                style={{
                  background: '#ECFDF5', border: '1px solid #10B981',
                  borderRadius: 8, padding: '10px 14px', marginBottom: 16,
                  fontSize: 13, color: '#059669',
                }}
              >
                ✅ 配置已保存（ID: <code>{savedConfigId.slice(0, 8)}...</code>），前往「训练任务」页启动训练
              </div>
            )}

            {!selectedModel ? (
              <div style={{ textAlign: 'center', padding: '40px 0', color: '#9CA3AF' }}>
                请先在左侧选择一个基础模型
              </div>
            ) : (
              <Form form={form} layout="vertical">
                <Form.Item name="name" label="配置名称" rules={[{ required: true, message: '请输入配置名称' }]}>
                  <Input placeholder={`${selectedModel.display_name}-${taskType}-配置-001`} />
                </Form.Item>

                <Row gutter={16}>
                  <Col span={12}>
                    <Form.Item name="backbone" label="骨干网络">
                      <Input disabled />
                    </Form.Item>
                  </Col>
                  <Col span={12}>
                    <Form.Item
                      name="num_classes"
                      label="类别数量"
                      rules={[{ required: true, message: '请输入类别数' }]}
                    >
                      <InputNumber min={1} style={{ width: '100%' }} placeholder="3" />
                    </Form.Item>
                  </Col>
                </Row>

                <Divider orientation="left" orientationMargin={0}>
                  <Text style={{ fontSize: 13, color: '#6B7280' }}>训练超参数</Text>
                </Divider>

                <Row gutter={16}>
                  <Col span={8}>
                    <Form.Item name="epochs" label="训练轮数">
                      <InputNumber min={1} max={1000} style={{ width: '100%' }} />
                    </Form.Item>
                  </Col>
                  <Col span={8}>
                    <Form.Item name="batch_size" label="Batch 大小">
                      <InputNumber min={1} max={256} style={{ width: '100%' }} />
                    </Form.Item>
                  </Col>
                  <Col span={8}>
                    <Form.Item
                      name="imgsz"
                      label={
                        <Space size={4}>
                          输入尺寸
                          <Tooltip title="图像将被缩放到 imgsz × imgsz"><InfoCircleOutlined style={{ color: '#9CA3AF' }} /></Tooltip>
                        </Space>
                      }
                    >
                      <Select options={[224, 320, 416, 512, 640].map((v) => ({ value: v, label: `${v}×${v}` }))} />
                    </Form.Item>
                  </Col>
                </Row>

                <Row gutter={16}>
                  <Col span={8}>
                    <Form.Item name="lr" label="学习率">
                      <InputNumber min={0.00001} max={1} step={0.001} style={{ width: '100%' }} />
                    </Form.Item>
                  </Col>
                  <Col span={8}>
                    <Form.Item name="optimizer" label="优化器">
                      <Select options={OPTIMIZER_OPTS} />
                    </Form.Item>
                  </Col>
                </Row>

                <Divider orientation="left" orientationMargin={0}>
                  <Text style={{ fontSize: 13, color: '#6B7280' }}>训练策略</Text>
                </Divider>

                <Row gutter={16}>
                  <Col span={8}>
                    <Form.Item name="warmup_epochs" label="Warmup 轮数">
                      <InputNumber min={0} max={20} style={{ width: '100%' }} />
                    </Form.Item>
                  </Col>
                  <Col span={8}>
                    <Form.Item name="lr_scheduler" label="学习率调度">
                      <Select options={LR_SCHEDULER_OPTS} />
                    </Form.Item>
                  </Col>
                  <Col span={8}>
                    <Form.Item name="early_stopping_patience" label="早停耐心值">
                      <InputNumber min={0} max={50} style={{ width: '100%' }} />
                    </Form.Item>
                  </Col>
                </Row>

                <Paragraph style={{ fontSize: 12, color: '#9CA3AF', margin: 0 }}>
                  支持的轻量化方式：{selectedModel.supported_compression.join(' / ')}
                </Paragraph>
              </Form>
            )}
          </Card>
        </Col>
      </Row>
    </PageShell>
  )
}
