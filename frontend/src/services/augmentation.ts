import { apiGet, apiPost } from './http'
import type {
  AugmentationOperation,
  AugmentationPipelineStep,
  AugmentationPreviewResult,
  BatchAugmentSource,
  BatchAugmentTask,
  Modality,
} from '@/types'

export const augmentationApi = {
  listOperations: (modality?: Modality) =>
    apiGet<AugmentationOperation[]>('/api/augmentation/operations', modality ? { modality } : undefined),

  preview: (body: { sample_id: string; pipeline: AugmentationPipelineStep[] }) =>
    apiPost<AugmentationPreviewResult>('/api/augmentation/preview', body),

  startBatch: (body: {
    source: BatchAugmentSource
    pipeline: AugmentationPipelineStep[]
    repeat_count?: number
    output_tag?: string
  }) => apiPost<{ task_id: string; status: string; estimated_count: number }>('/api/augmentation/batch', body),

  getBatchStatus: (taskId: string) => apiGet<BatchAugmentTask>(`/api/augmentation/batch/${taskId}`),
}
