import { useState } from 'react'
import {
  Row, Col, Card, Button, Input, Form, Tag, Space,
  Typography, Statistic, Image, Alert, Spin, Divider,
} from 'antd'
import { PlayCircleOutlined } from '@ant-design/icons'
import PageShell from '@/components/layout/PageShell'
import { trainingApi } from '@/services/training'
import type { EvaluationResult } from '@/types'

const { Text } = Typography

// 指标卡片
function MetricCard({ label, value, color }: { label: string; value?: number; color?: string }) {
  return (
    <Card size="small">
      <Statistic
        title={<span style={{ fontSize: 12, color: '#6B7280' }}>{label}</span>}
        value={value != null ? `${(value * 100).toFixed(1)}%` : '-'}
        valueStyle={{ fontSize: 24, fontWeight: 700, color: color ?? '#111827' }}
      />
    </Card>
  )
}

export default function EvaluatePage() {
  const [form] = Form.useForm()
  const [submitting, setSubmitting] = useState(false)
  const [polling, setPolling] = useState(false)
  const [evalId, setEvalId] = useState<string | null>(null)
  const [result, setResult] = useState<EvaluationResult | null>(null)

  const handleSubmit = async () => {
    try {
      const values = await form.validateFields()
      setSubmitting(true)
      setResult(null)
      const res = await trainingApi.evaluate({
        model_artifact_id: values.model_artifact_id,
        dataset_version_id: values.dataset_version_id,
      })
      setEvalId(res.eval_id)
      // 轮询结果
      setPolling(true)
      const timer = setInterval(async () => {
        try {
          const r = await trainingApi.getEvaluation(res.eval_id)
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
      title="模型测试"
      description="在测试集上评估模型性能，计算 mAP、精度、召回率、F1 等指标"
    >
      <Row gutter={24}>
        <Col span={8}>
          <Card title={<span style={{ fontWeight: 500 }}>评估配置</span>}>
            <Form form={form} layout="vertical">
              <Form.Item
                name="model_artifact_id"
                label="模型制品 ID"
                rules={[{ required: true }]}
                extra="在「训练任务」详情或「模型管理」中获取"
              >
                <Input placeholder="粘贴 artifact_id" />
              </Form.Item>
              <Form.Item
                name="dataset_version_id"
                label="评估数据集版本 ID"
                rules={[{ required: true }]}
                extra="使用「样本集管理」导出时获得的 version_id"
              >
                <Input placeholder="粘贴 version_id" />
              </Form.Item>
              <Button
                type="primary"
                icon={<PlayCircleOutlined />}
                onClick={handleSubmit}
                loading={submitting || polling}
                block
              >
                {polling ? '评估中...' : '开始评估'}
              </Button>
            </Form>

            {(submitting || polling) && (
              <div style={{ textAlign: 'center', marginTop: 24 }}>
                <Spin tip="模型评估进行中，请稍候..." />
              </div>
            )}
          </Card>
        </Col>

        <Col span={16}>
          {result ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              {result.status === 'failed' ? (
                <Alert type="error" message="评估失败，请检查模型和数据集配置" showIcon />
              ) : (
                <>
                  {/* 核心指标 */}
                  <Row gutter={12}>
                    <Col span={8}><MetricCard label="mAP@0.5" value={result.metrics?.map50} color="#FF9D00" /></Col>
                    <Col span={8}><MetricCard label="mAP@0.75" value={result.metrics?.map75} /></Col>
                    <Col span={4}><MetricCard label="精度" value={result.metrics?.precision} color="#059669" /></Col>
                    <Col span={4}><MetricCard label="召回率" value={result.metrics?.recall} color="#2563EB" /></Col>
                  </Row>

                  {/* 各类别指标 */}
                  {result.per_class_metrics && Object.keys(result.per_class_metrics).length > 0 && (
                    <Card title={<span style={{ fontWeight: 500 }}>各类别 AP@0.5</span>} size="small">
                      <Space wrap>
                        {Object.entries(result.per_class_metrics).map(([cls, m]) => (
                          <div key={cls} style={{ textAlign: 'center', minWidth: 80 }}>
                            <Tag>{cls}</Tag>
                            <Text style={{ fontSize: 13, display: 'block', marginTop: 4, color: '#FF9D00', fontWeight: 600 }}>
                              {(m.ap50 * 100).toFixed(1)}%
                            </Text>
                          </div>
                        ))}
                      </Space>
                    </Card>
                  )}

                  {/* 可视化结果 */}
                  {result.visualization_urls && result.visualization_urls.length > 0 && (
                    <Card title={<span style={{ fontWeight: 500 }}>评估可视化</span>} size="small">
                      <Space wrap>
                        {result.visualization_urls.map((url, i) => (
                          <Image key={i} src={url} width={200} style={{ borderRadius: 8 }} />
                        ))}
                      </Space>
                    </Card>
                  )}
                </>
              )}
            </div>
          ) : (
            <Card>
              <div style={{ textAlign: 'center', padding: '60px 0', color: '#9CA3AF' }}>
                <div style={{ fontSize: 48, marginBottom: 12 }}>📊</div>
                <Text style={{ fontSize: 15, color: '#6B7280' }}>
                  填写左侧配置并点击「开始评估」，评估结果将在此处展示
                </Text>
              </div>
            </Card>
          )}
        </Col>
      </Row>
    </PageShell>
  )
}
