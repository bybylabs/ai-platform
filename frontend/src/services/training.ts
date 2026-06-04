import { apiGet, apiPost, apiPatch, apiUpload } from './http'
import type {
  ModelZooItem,
  ModelConfig,
  TrainingJob,
  EvaluationResult,
  CompressionResult,
  DeploymentInstance,
  InferenceResult,
  ModelArtifact,
  ModelStatus,
  ExperimentRun,
  TaskType,
  PaginatedData,
} from '@/types'

export const trainingApi = {
  // 模型库
  getModelZoo: (taskType?: TaskType) =>
    apiGet<ModelZooItem[]>('/api/training/model-zoo', taskType ? { task_type: taskType } : undefined),

  // 模型配置
  createConfig: (body: ModelConfig) =>
    apiPost<{ config_id: string }>('/api/training/configs', body),

  // 训练任务
  startJob: (body: {
    model_config_id: string
    dataset_version_id: string
    experiment_name?: string
  }) =>
    apiPost<{ job_id: string; mlflow_run_id: string; status: string }>('/api/training/jobs', body),

  getJob: (jobId: string) => apiGet<TrainingJob>(`/api/training/jobs/${jobId}`),

  stopJob: (jobId: string) => apiPost<void>(`/api/training/jobs/${jobId}/stop`),

  // 评估
  evaluate: (body: { model_artifact_id: string; dataset_version_id: string }) =>
    apiPost<{ eval_id: string; status: string }>('/api/training/evaluate', body),

  getEvaluation: (evalId: string) => apiGet<EvaluationResult>(`/api/training/evaluate/${evalId}`),

  // 轻量化
  compress: (body: {
    model_artifact_id: string
    method: 'quantization' | 'pruning' | 'distillation'
    quantization_type?: 'fp16' | 'int8'
    pruning_ratio?: number
    calibration_dataset_version_id?: string
  }) => apiPost<{ task_id: string; status: string }>('/api/training/compress', body),

  getCompression: (taskId: string) => apiGet<CompressionResult>(`/api/training/compress/${taskId}`),

  // 部署
  deploy: (body: { model_artifact_id: string; instance_name: string }) =>
    apiPost<DeploymentInstance>('/api/training/deploy', body),

  getDeployment: (instanceId: string) =>
    apiGet<DeploymentInstance>(`/api/training/deploy/${instanceId}`),

  stopDeployment: (instanceId: string) =>
    apiPost<void>(`/api/training/deploy/${instanceId}/stop`),

  // 推理应用
  infer: (instanceName: string, file: File) => {
    const form = new FormData()
    form.append('file', file)
    return apiUpload<InferenceResult>(`/api/training/infer/${instanceName}`, form)
  },

  // 模型管理
  listModels: (params?: {
    status?: ModelStatus
    task_type?: TaskType
    page?: number
    page_size?: number
  }) => apiGet<PaginatedData<ModelArtifact>>('/api/training/models', params as Record<string, unknown>),

  updateModelStatus: (artifactId: string, status: ModelStatus) =>
    apiPatch<void>(`/api/training/models/${artifactId}`, { status }),

  // 实验记录
  listExperiments: (params?: { experiment_name?: string; page?: number; page_size?: number }) =>
    apiGet<PaginatedData<ExperimentRun>>('/api/training/experiments', params as Record<string, unknown>),
}
