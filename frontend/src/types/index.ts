// ========================
// 通用响应格式
// ========================

export interface ApiResponse<T = unknown> {
  code: number
  message: string
  data: T
}

export interface PaginatedData<T> {
  total: number
  page: number
  page_size: number
  items: T[]
}

// ========================
// 样本管理
// ========================

export type Modality = 'image' | 'video' | 'radar'
export type SampleStatus = 'uploaded' | 'preprocessing' | 'ready' | 'annotated'

export interface Sample {
  id: string
  name: string
  modality: Modality
  status: SampleStatus
  thumbnail_url: string | null
  created_at: string
  raw_path?: string
  processed_path?: string
  width?: number
  height?: number
  duration_ms?: number | null
  radar_meta?: Record<string, unknown>
  tags?: string[]
  annotations?: Annotation[]
}

export interface Annotation {
  id: string
  annotation_type: 'manual' | 'auto'
  content?: unknown
}

export interface UploadResult {
  sample_id: string
  raw_path: string
  status: SampleStatus
}

// ========================
// 雷达预处理
// ========================

export type ProcessType = 'spectrogram' | 'range_doppler'

export interface RadarProcessParams {
  spectrogram?: {
    window_size?: number
    overlap?: number
    colormap?: string
  }
  range_doppler?: {
    range_bins?: number
    doppler_bins?: number
  }
}

export interface RadarTask {
  task_id: string
  status: 'processing' | 'completed' | 'failed'
  results?: {
    process_type: ProcessType
    output_path: string
    preview_url: string
  }[]
  error?: string | null
}

export interface ProcessTypeInfo {
  type: ProcessType
  name: string
  params_schema: Record<string, unknown>
}

// ========================
// 数据标注
// ========================

export type TaskType = 'detection' | 'segmentation' | 'classification'

export interface AnnotationProject {
  project_id: string
  name: string
  modality: Modality
  task_type: TaskType
  ls_url: string
  stats: {
    total: number
    annotated: number
    auto_annotated: number
  }
  created_at: string
}

export interface AnnotationProjectDetail extends AnnotationProject {
  label_config: string
}

export interface AutoAnnotateTask {
  task_id: string
  status: 'running' | 'completed' | 'failed'
  progress?: number
  annotated_count?: number
  total_count?: number
  error?: string | null
}

// ========================
// 数据增强
// ========================

export type AugmentationCategory = 'geometric' | 'color' | 'noise' | 'blur' | 'generative'
export type AnnotationHandling = 'transform' | 'copy' | 'none'

export interface AugmentationOperation {
  name: string
  display_name: string
  modality: Modality[]
  category: AugmentationCategory
  annotation_handling: AnnotationHandling
  params_schema: Record<string, unknown>
}

export interface AugmentationPipelineStep {
  operation: string
  params: Record<string, unknown>
}

export interface AugmentationPreviewResult {
  original_url: string
  augmented_url: string
  applied_operations: string[]
}

export interface BatchAugmentSource {
  type: 'dataset' | 'samples'
  dataset_id?: string
  sample_ids?: string[]
}

export interface BatchAugmentTask {
  task_id: string
  status: 'running' | 'completed' | 'failed'
  progress?: number
  generated_count?: number
  failed_count?: number
  gan_samples_need_annotation?: number
}

// ========================
// 样本集管理
// ========================

export type DatasetSplit = 'train' | 'val' | 'test'

export interface Dataset {
  id: string
  name: string
  description?: string
  modality: Modality
  task_type: TaskType
  stats?: DatasetStats
  created_at?: string
}

export interface DatasetStats {
  total_samples: number
  split: Record<DatasetSplit, number>
  annotated_ratio: number
  class_distribution: Record<string, number>
  augmented_count: number
  original_count: number
  tag_distribution: Record<string, number>
}

export interface DatasetVersion {
  version_id: string
  status: 'exporting' | 'completed' | 'failed'
  download_url?: string
  sample_count?: number
}

// ========================
// 训练管理
// ========================

export interface ModelZooItem {
  name: string
  display_name: string
  task_types: TaskType[]
  params_count: string
  description: string
  default_hyperparams: Record<string, unknown>
  supported_compression: string[]
}

export interface ModelConfig {
  config_id?: string
  name: string
  backbone: string
  task_type: TaskType
  num_classes: number
  input_size: string
  hyperparams: Record<string, unknown>
  training_strategy?: Record<string, unknown>
}

export type JobStatus = 'pending' | 'running' | 'completed' | 'failed' | 'stopped'

export interface TrainingJob {
  id: string
  status: JobStatus
  model_config?: ModelConfig
  dataset_version?: {
    version: string
    sample_count: number
  }
  mlflow_run_id?: string
  best_metric?: Record<string, number>
  started_at?: string
  finished_at?: string
  artifacts?: ModelArtifact[]
}

export type ArtifactType = 'pytorch' | 'onnx_fp32' | 'onnx_fp16' | 'onnx_int8' | 'pruned_onnx'
export type ModelStatus = 'developing' | 'testing' | 'production' | 'archived'

export interface ModelArtifact {
  id: string
  artifact_type: ArtifactType
  model_path?: string
  size_mb?: number
  status?: ModelStatus
}

export interface EvaluationResult {
  status: 'running' | 'completed' | 'failed'
  metrics?: {
    map50?: number
    map75?: number
    precision?: number
    recall?: number
    f1?: number
  }
  confusion_matrix?: number[][]
  per_class_metrics?: Record<string, { ap50: number }>
  visualization_urls?: string[]
}

export interface CompressionResult {
  status: 'running' | 'completed' | 'failed'
  original?: {
    size_mb: number
    latency_ms: number
  }
  compressed?: {
    artifact_id: string
    artifact_type: ArtifactType
    size_mb: number
    latency_ms: number
  }
}

export interface DeploymentInstance {
  instance_id: string
  instance_name?: string
  endpoint_path?: string
  host_port?: number
  status: 'starting' | 'running' | 'stopped' | 'failed'
}

export interface InferenceResult {
  predictions: {
    class: string
    confidence: number
    bbox?: number[]
  }[]
  visualization_url?: string
  inference_time_ms: number
}

export interface ExperimentRun {
  run_id: string
  job_id: string
  config: Record<string, unknown>
  metrics: Record<string, number>
  dataset_version?: string
  status: JobStatus
  created_at: string
}

// ========================
// WebSocket 消息
// ========================

export type WsMessageType = 'metric' | 'log' | 'status'

export interface WsMetricMessage {
  type: 'metric'
  epoch: number
  total_epochs: number
  metrics: Record<string, number>
  timestamp: string
}

export interface WsLogMessage {
  type: 'log'
  level: 'info' | 'warning' | 'error'
  message: string
  timestamp: string
}

export interface WsStatusMessage {
  type: 'status'
  status: JobStatus
  best_metric?: Record<string, number>
  timestamp: string
}

export type WsMessage = WsMetricMessage | WsLogMessage | WsStatusMessage

// ========================
// 系统健康状态
// ========================

export type ServiceHealth = 'ok' | 'error' | 'unknown'

export interface HealthStatus {
  gateway: ServiceHealth
  annotation: ServiceHealth
  radar_preprocess: ServiceHealth
  augmentation: ServiceHealth
  dataset_manager: ServiceHealth
  training_manager: ServiceHealth
  label_studio: ServiceHealth
  image_annotator: ServiceHealth
  video_annotator: ServiceHealth
  radar_annotator: ServiceHealth
  gan_augmentor: ServiceHealth
  postgres: ServiceHealth
  mongodb: ServiceHealth
  minio: ServiceHealth
  mlflow: ServiceHealth
}
