import { useState, useEffect, useCallback } from 'react'
import {
  Table, Card, Button, Input, Form, Tag, Space, Typography,
  message, Popconfirm, Alert, Modal, Statistic, Row, Col,
} from 'antd'
import { DeploymentUnitOutlined, StopOutlined, PlusOutlined, ReloadOutlined } from '@ant-design/icons'
import PageShell from '@/components/layout/PageShell'
import { trainingApi } from '@/services/training'
import type { DeploymentInstance } from '@/types'

const { Text } = Typography

const STATUS_TAG: Record<string, { label: string; color: string }> = {
  starting: { label: '启动中', color: 'processing' },
  running:  { label: '运行中', color: 'success' },
  stopped:  { label: '已停止', color: 'default' },
  failed:   { label: '失败', color: 'error' },
}

export default function DeployPage() {
  const [instances, setInstances] = useState<DeploymentInstance[]>([])
  const [loading, setLoading] = useState(false)
  const [deployModal, setDeployModal] = useState(false)
  const [form] = Form.useForm()
  const [deploying, setDeploying] = useState(false)
  const [newInstance, setNewInstance] = useState<DeploymentInstance | null>(null)

  // 加载实例列表（通过 models 接口侧面查询，无专用列表接口时用占位）
  const loadInstances = useCallback(async () => {
    setLoading(true)
    // 后端无 GET /api/training/deploy（列表），演示阶段从内存维护
    setLoading(false)
  }, [])

  useEffect(() => { loadInstances() }, [loadInstances])

  const handleDeploy = async () => {
    try {
      const values = await form.validateFields()
      setDeploying(true)
      const res = await trainingApi.deploy({
        model_artifact_id: values.model_artifact_id,
        instance_name: values.instance_name,
      })
      setNewInstance(res)
      setInstances((prev) => [res, ...prev])
      message.success(`推理服务启动中，监听端口：${res.host_port}`)
      setDeployModal(false)
      form.resetFields()
    } catch {
      // 已拦截
    } finally {
      setDeploying(false)
    }
  }

  const handleStop = async (instanceId: string) => {
    try {
      await trainingApi.stopDeployment(instanceId)
      message.success('停止指令已发送')
      setInstances((prev) =>
        prev.map((ins) => ins.instance_id === instanceId ? { ...ins, status: 'stopped' } : ins)
      )
    } catch {
      // 已拦截
    }
  }

  const columns = [
    {
      title: '实例名称',
      dataIndex: 'instance_name',
      render: (name: string, record: DeploymentInstance) => (
        <Space>
          <Text style={{ fontWeight: 500 }}>{name ?? record.instance_id.slice(0, 8)}</Text>
        </Space>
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
      title: '访问端口',
      dataIndex: 'host_port',
      width: 100,
      render: (port: number) => port ? <Text code>{port}</Text> : '-',
    },
    {
      title: '推理端点',
      dataIndex: 'endpoint_path',
      render: (path: string) => path ? <Text code style={{ fontSize: 12 }}>{path}</Text> : '-',
    },
    {
      title: '操作',
      width: 100,
      render: (_: unknown, record: DeploymentInstance) => (
        <Space>
          <Popconfirm
            title="确认停止该推理服务？"
            okText="停止"
            cancelText="取消"
            okButtonProps={{ danger: true }}
            onConfirm={() => handleStop(record.instance_id)}
          >
            <Button
              type="text" danger size="small" icon={<StopOutlined />}
              disabled={record.status === 'stopped' || record.status === 'failed'}
            >
              停止
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ]

  return (
    <PageShell
      title="模型部署"
      description="将模型部署为在线推理服务，动态启动推理容器并注册路由到 gateway"
      extra={
        <Space>
          <Button icon={<ReloadOutlined />} onClick={loadInstances} loading={loading} />
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setDeployModal(true)}>
            部署新模型
          </Button>
        </Space>
      }
    >
      {newInstance && newInstance.status === 'starting' && (
        <Alert
          type="info"
          showIcon
          closable
          style={{ marginBottom: 16 }}
          message={
            <span>
              推理服务启动中…推理端点：
              <Text code>{newInstance.endpoint_path}</Text>，
              宿主机端口：<Text code>{newInstance.host_port}</Text>。
              启动后可在「推理应用」页调用。
            </span>
          }
          onClose={() => setNewInstance(null)}
        />
      )}

      {instances.length > 0 ? (
        <>
          <Row gutter={16} style={{ marginBottom: 16 }}>
            <Col span={6}>
              <Card size="small">
                <Statistic
                  title={<span style={{ fontSize: 12, color: '#6B7280' }}>部署实例总数</span>}
                  value={instances.length}
                  valueStyle={{ fontSize: 24 }}
                />
              </Card>
            </Col>
            <Col span={6}>
              <Card size="small">
                <Statistic
                  title={<span style={{ fontSize: 12, color: '#6B7280' }}>运行中</span>}
                  value={instances.filter((i) => i.status === 'running').length}
                  valueStyle={{ fontSize: 24, color: '#059669' }}
                />
              </Card>
            </Col>
          </Row>
          <Card>
            <Table
              rowKey="instance_id"
              columns={columns}
              dataSource={instances}
              loading={loading}
              size="middle"
              pagination={false}
            />
          </Card>
        </>
      ) : (
        <Card>
          <div style={{ textAlign: 'center', padding: '60px 0' }}>
            <DeploymentUnitOutlined style={{ fontSize: 64, color: '#D1D5DB' }} />
            <div style={{ marginTop: 16 }}>
              <Text style={{ fontSize: 15, color: '#6B7280' }}>暂无部署实例</Text>
            </div>
            <div style={{ marginTop: 8 }}>
              <Text style={{ fontSize: 13, color: '#9CA3AF' }}>
                点击「部署新模型」选择已训练的模型制品启动推理容器
              </Text>
            </div>
            <Button
              type="primary" style={{ marginTop: 16 }}
              icon={<PlusOutlined />}
              onClick={() => setDeployModal(true)}
            >
              部署新模型
            </Button>
          </div>
        </Card>
      )}

      <Modal
        title="部署推理服务"
        open={deployModal}
        onOk={handleDeploy}
        onCancel={() => { setDeployModal(false); form.resetFields() }}
        confirmLoading={deploying}
        okText="开始部署"
        cancelText="取消"
        width={440}
      >
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 16, marginTop: 12 }}
          message="部署会在后台启动 Docker 推理容器，端口从 18001 起递增分配，gateway 将自动注册路由。"
        />
        <Form form={form} layout="vertical">
          <Form.Item
            name="model_artifact_id"
            label="模型制品 ID"
            rules={[{ required: true }]}
            extra="支持 pytorch / onnx_fp32 / onnx_fp16 / onnx_int8 类型"
          >
            <Input placeholder="粘贴 artifact_id" />
          </Form.Item>
          <Form.Item
            name="instance_name"
            label="实例名称"
            rules={[{ required: true }, { pattern: /^[a-z0-9-]+$/, message: '只能使用小写字母、数字和连字符' }]}
            extra="将作为推理端点路径的一部分，如 /api/training/infer/{instance_name}"
          >
            <Input placeholder="my-model-v1" />
          </Form.Item>
        </Form>
      </Modal>
    </PageShell>
  )
}
