import { useState } from 'react'
import {
  Row, Col, Card, Button, Input, Form, Select, InputNumber,
  Typography, Tag, Space, Alert, Spin, Statistic,
} from 'antd'
import { ThunderboltOutlined } from '@ant-design/icons'
import PageShell from '@/components/layout/PageShell'
import { trainingApi } from '@/services/training'
import type { CompressionResult } from '@/types'

const { Text } = Typography

const METHOD_OPTS = [
  { value: 'quantization', label: 'ONNX 量化（推荐）' },
  { value: 'pruning', label: '结构化剪枝' },
  { value: 'distillation', label: '知识蒸馏（开发中）' },
]
const QUANT_OPTS = [
  { value: 'fp16', label: 'FP16（精度损失极小）' },
  { value: 'int8', label: 'INT8（压缩率最大）' },
]

// 差值高亮：体积/延迟降低=绿色，增加=红色
function DiffTag({ original, compressed, unit = '', lowerIsBetter = true }: {
  original?: number; compressed?: number; unit?: string; lowerIsBetter?: boolean
}) {
  if (original == null || compressed == null) return null
  const diff = compressed - original
  const pct = ((Math.abs(diff) / original) * 100).toFixed(1)
  const isGood = lowerIsBetter ? diff < 0 : diff > 0
  return (
    <Tag color={isGood ? 'success' : Math.abs(diff / original) > 0.02 ? 'error' : 'warning'}>
      {diff < 0 ? '▼' : '▲'} {pct}%{unit}
    </Tag>
  )
}

export default function CompressPage() {
  const [form] = Form.useForm()
  const [method, setMethod] = useState<string>('quantization')
  const [submitting, setSubmitting] = useState(false)
  const [polling, setPolling] = useState(false)
  const [result, setResult] = useState<CompressionResult | null>(null)

  const handleSubmit = async () => {
    try {
      const values = await form.validateFields()
      if (values.method === 'distillation') {
        // 后端返回 501，这里前端提前拦截
        return
      }
      setSubmitting(true)
      setResult(null)
      const res = await trainingApi.compress({
        model_artifact_id: values.model_artifact_id,
        method: values.method,
        quantization_type: values.method === 'quantization' ? values.quantization_type : undefined,
        pruning_ratio: values.method === 'pruning' ? values.pruning_ratio : undefined,
        calibration_dataset_version_id:
          values.method === 'quantization' && values.quantization_type === 'int8'
            ? values.calibration_dataset_version_id
            : undefined,
      })
      setPolling(true)
      const timer = setInterval(async () => {
        try {
          const r = await trainingApi.getCompression(res.task_id)
          if (r.status !== 'running') {
            clearInterval(timer)
            setPolling(false)
            setResult(r)
          }
        } catch {
          clearInterval(timer)
          setPolling(false)
        }
      }, 2000)
    } catch {
      // 已拦截
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <PageShell
      title="模型轻量化"
      description="对训练完成的模型进行 ONNX 导出、FP16/INT8 量化、结构化剪枝等压缩操作"
    >
      <Row gutter={24}>
        <Col span={9}>
          <Card title={<span style={{ fontWeight: 500 }}>轻量化配置</span>}>
            <Form form={form} layout="vertical" initialValues={{ method: 'quantization', quantization_type: 'fp16', pruning_ratio: 0.3 }}>
              <Form.Item name="model_artifact_id" label="模型制品 ID" rules={[{ required: true }]}>
                <Input placeholder="粘贴 pytorch 类型的 artifact_id" />
              </Form.Item>
              <Form.Item name="method" label="压缩方式" rules={[{ required: true }]}>
                <Select
                  options={METHOD_OPTS}
                  onChange={(v) => setMethod(v)}
                />
              </Form.Item>
              {method === 'quantization' && (
                <Form.Item name="quantization_type" label="量化精度" rules={[{ required: true }]}>
                  <Select options={QUANT_OPTS} />
                </Form.Item>
              )}
              {method === 'quantization' && (
                <Form.Item
                  noStyle
                  shouldUpdate={(prev, curr) => prev.quantization_type !== curr.quantization_type}
                >
                  {({ getFieldValue }) =>
                    getFieldValue('quantization_type') === 'int8' ? (
                      <Form.Item
                        name="calibration_dataset_version_id"
                        label="校准数据集版本 ID"
                        rules={[{ required: true, message: 'INT8 量化需要校准数据集' }]}
                        extra="提供测试集导出的 version_id 用于 INT8 量化校准"
                      >
                        <Input placeholder="粘贴 version_id" />
                      </Form.Item>
                    ) : null
                  }
                </Form.Item>
              )}
              {method === 'pruning' && (
                <Form.Item name="pruning_ratio" label="剪枝比例" rules={[{ required: true }]}>
                  <InputNumber min={0.1} max={0.9} step={0.1} style={{ width: '100%' }} />
                </Form.Item>
              )}
              {method === 'distillation' && (
                <Alert type="warning" message="知识蒸馏功能正在开发中，敬请期待" showIcon style={{ marginBottom: 16 }} />
              )}
              <Button
                type="primary"
                icon={<ThunderboltOutlined />}
                onClick={handleSubmit}
                loading={submitting || polling}
                disabled={method === 'distillation'}
                block
              >
                {polling ? '轻量化中...' : '开始轻量化'}
              </Button>
            </Form>
            {polling && (
              <div style={{ textAlign: 'center', marginTop: 24 }}>
                <Spin tip="模型轻量化处理中，请稍候..." />
              </div>
            )}
          </Card>
        </Col>

        <Col span={15}>
          {result ? (
            result.status === 'failed' ? (
              <Alert type="error" message="轻量化失败，请检查模型格式或重试" showIcon />
            ) : (
              <Card title={<span style={{ fontWeight: 500 }}>轻量化对比结果</span>}>
                <Row gutter={24}>
                  {/* 原始模型 */}
                  <Col span={10}>
                    <Card
                      size="small"
                      style={{ border: '1px solid #E5E7EB', textAlign: 'center' }}
                      title={<Tag>原始模型</Tag>}
                    >
                      <Statistic
                        title="模型大小"
                        value={result.original?.size_mb?.toFixed(1) ?? '-'}
                        suffix="MB"
                        valueStyle={{ fontSize: 28 }}
                      />
                      <Statistic
                        title="CPU 推理延迟"
                        value={result.original?.latency_ms?.toFixed(1) ?? '-'}
                        suffix="ms"
                        valueStyle={{ fontSize: 28 }}
                        style={{ marginTop: 12 }}
                      />
                    </Card>
                  </Col>

                  {/* 差值对比箭头 */}
                  <Col span={4} style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', flexDirection: 'column', gap: 12 }}>
                    <DiffTag original={result.original?.size_mb} compressed={result.compressed?.size_mb} unit=" MB" />
                    <Text style={{ fontSize: 20, color: '#9CA3AF' }}>→</Text>
                    <DiffTag original={result.original?.latency_ms} compressed={result.compressed?.latency_ms} unit=" ms" />
                  </Col>

                  {/* 压缩后模型 */}
                  <Col span={10}>
                    <Card
                      size="small"
                      style={{ border: '2px solid #FF9D00', background: '#FFF7E6', textAlign: 'center' }}
                      title={
                        <Space>
                          <Tag color="orange">{result.compressed?.artifact_type ?? '压缩后'}</Tag>
                        </Space>
                      }
                    >
                      <Statistic
                        title="模型大小"
                        value={result.compressed?.size_mb?.toFixed(1) ?? '-'}
                        suffix="MB"
                        valueStyle={{ fontSize: 28, color: '#059669' }}
                      />
                      <Statistic
                        title="CPU 推理延迟"
                        value={result.compressed?.latency_ms?.toFixed(1) ?? '-'}
                        suffix="ms"
                        valueStyle={{ fontSize: 28, color: '#059669' }}
                        style={{ marginTop: 12 }}
                      />
                    </Card>
                  </Col>
                </Row>
                {result.compressed?.artifact_id && (
                  <Alert
                    type="success"
                    showIcon
                    style={{ marginTop: 16 }}
                    message={
                      <span>
                        轻量化完成，压缩后模型 artifact_id：<Text code>{result.compressed.artifact_id.slice(0, 12)}...</Text>
                        ，可在「模型部署」页部署或「模型测试」页评估精度。
                      </span>
                    }
                  />
                )}
              </Card>
            )
          ) : (
            <Card>
              <div style={{ textAlign: 'center', padding: '60px 0', color: '#9CA3AF' }}>
                <div style={{ fontSize: 48, marginBottom: 12 }}>⚡</div>
                <Text style={{ fontSize: 15, color: '#6B7280' }}>
                  轻量化完成后，此处将展示原始模型与压缩后模型的大小和延迟对比
                </Text>
              </div>
            </Card>
          )}
        </Col>
      </Row>
    </PageShell>
  )
}
