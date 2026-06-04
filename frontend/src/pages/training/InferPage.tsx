import { useState } from 'react'
import {
  Row, Col, Card, Button, Input, Select, Upload, Image,
  Typography, Tag, Space, Spin, Alert, Divider,
} from 'antd'
import type { UploadProps } from 'antd'
import { InboxOutlined, SendOutlined } from '@ant-design/icons'
import PageShell from '@/components/layout/PageShell'
import { trainingApi } from '@/services/training'
import type { InferenceResult } from '@/types'

const { Text } = Typography
const { Dragger } = Upload

export default function InferPage() {
  const [instanceName, setInstanceName] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [inferring, setInferring] = useState(false)
  const [result, setResult] = useState<InferenceResult | null>(null)
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)

  const handleUploadChange: UploadProps['onChange'] = (info) => {
    const f = info.fileList[info.fileList.length - 1]?.originFileObj ?? null
    setFile(f)
    if (f) {
      setPreviewUrl(URL.createObjectURL(f))
      setResult(null)
    }
  }

  const handleInfer = async () => {
    if (!instanceName.trim()) { return }
    if (!file) { return }
    setInferring(true)
    setResult(null)
    try {
      const res = await trainingApi.infer(instanceName.trim(), file)
      setResult(res)
    } catch {
      // 已拦截
    } finally {
      setInferring(false)
    }
  }

  return (
    <PageShell
      title="推理应用"
      description="上传图像，调用已部署的推理服务，查看检测结果和可视化标注"
    >
      <Row gutter={24}>
        <Col span={9}>
          <Card title={<span style={{ fontWeight: 500 }}>推理配置</span>}>
            <div style={{ marginBottom: 16 }}>
              <Text style={{ fontSize: 13, display: 'block', marginBottom: 6, color: '#374151' }}>
                推理实例名称
              </Text>
              <Input
                value={instanceName}
                onChange={(e) => setInstanceName(e.target.value)}
                placeholder="在「模型部署」页查看实例名称"
              />
            </div>

            <Dragger
              name="file"
              accept=".jpg,.jpeg,.png,.tiff,.tif"
              maxCount={1}
              onChange={handleUploadChange}
              beforeUpload={() => false}
              showUploadList={false}
              style={{ background: '#F9FAFB', border: '1.5px dashed #E5E7EB', borderRadius: 12, padding: '20px 0' }}
            >
              <p style={{ fontSize: 32, color: '#9CA3AF', marginBottom: 6 }}>
                <InboxOutlined />
              </p>
              <p style={{ fontSize: 14, color: '#374151', margin: 0 }}>点击或拖拽图像到此区域</p>
              <p style={{ fontSize: 12, color: '#9CA3AF', margin: '4px 0 0' }}>支持 jpg/png/tiff</p>
            </Dragger>

            {previewUrl && (
              <div style={{ marginTop: 12 }}>
                <Image
                  src={previewUrl}
                  style={{ width: '100%', maxHeight: 200, objectFit: 'contain', borderRadius: 8, border: '1px solid #E5E7EB' }}
                  alt="待推理图像"
                />
              </div>
            )}

            <Button
              type="primary"
              icon={<SendOutlined />}
              onClick={handleInfer}
              loading={inferring}
              disabled={!file || !instanceName.trim()}
              block
              style={{ marginTop: 16 }}
            >
              {inferring ? '推理中...' : '开始推理'}
            </Button>
          </Card>
        </Col>

        <Col span={15}>
          {inferring ? (
            <Card>
              <div style={{ textAlign: 'center', padding: '60px 0' }}>
                <Spin size="large" tip="推理中，请稍候..." />
              </div>
            </Card>
          ) : result ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              {/* 可视化结果图 */}
              {result.visualization_url && (
                <Card title={<span style={{ fontWeight: 500 }}>检测结果可视化</span>}>
                  <Image
                    src={result.visualization_url}
                    style={{ width: '100%', borderRadius: 8, border: '1px solid #E5E7EB' }}
                    alt="推理可视化"
                  />
                </Card>
              )}

              {/* 检测列表 */}
              <Card
                title={
                  <Space>
                    <span style={{ fontWeight: 500 }}>检测结果</span>
                    <Tag>{result.predictions.length} 个目标</Tag>
                    <Text style={{ fontSize: 12, color: '#6B7280' }}>
                      推理耗时：{result.inference_time_ms} ms
                    </Text>
                  </Space>
                }
              >
                {result.predictions.length === 0 ? (
                  <Text type="secondary">未检测到目标</Text>
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                    {result.predictions.map((pred, i) => (
                      <div
                        key={i}
                        style={{
                          display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                          padding: '8px 12px', background: '#F9FAFB', borderRadius: 8,
                        }}
                      >
                        <Space>
                          <Text style={{ fontWeight: 500 }}>{pred.class}</Text>
                          {pred.bbox && (
                            <Text style={{ fontSize: 12, color: '#9CA3AF' }}>
                              [{pred.bbox.map((v) => Math.round(v)).join(', ')}]
                            </Text>
                          )}
                        </Space>
                        <Tag color={pred.confidence > 0.8 ? 'success' : pred.confidence > 0.5 ? 'warning' : 'default'}>
                          {(pred.confidence * 100).toFixed(1)}%
                        </Tag>
                      </div>
                    ))}
                  </div>
                )}
              </Card>
            </div>
          ) : (
            <Card>
              <div style={{ textAlign: 'center', padding: '60px 0', color: '#9CA3AF' }}>
                <div style={{ fontSize: 48, marginBottom: 12 }}>🎯</div>
                <Text style={{ fontSize: 15, color: '#6B7280' }}>
                  上传图像后点击「开始推理」，检测结果将在此处展示
                </Text>
                <div style={{ marginTop: 8 }}>
                  <Text style={{ fontSize: 13, color: '#9CA3AF' }}>
                    确保已在「模型部署」页部署推理服务
                  </Text>
                </div>
              </div>
            </Card>
          )}
        </Col>
      </Row>
    </PageShell>
  )
}
