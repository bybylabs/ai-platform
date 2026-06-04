import { apiGet, apiPost } from './http'
import type {
  Dataset,
  DatasetVersion,
  DatasetSplit,
  Modality,
  TaskType,
  PaginatedData,
  Sample,
} from '@/types'

export const datasetsApi = {
  create: (body: {
    name: string
    description?: string
    modality: Modality
    task_type: TaskType
  }) => apiPost<{ dataset_id: string; fiftyone_dataset_name: string }>('/api/datasets', body),

  list: (params?: { page?: number; page_size?: number }) =>
    apiGet<PaginatedData<Dataset>>('/api/datasets', params as Record<string, unknown>),

  get: (id: string) => apiGet<Dataset>(`/api/datasets/${id}`),

  getBrowseUrl: (id: string) => apiGet<{ browse_url: string }>(`/api/datasets/${id}/browse`),

  addSamples: (
    id: string,
    body: {
      sample_ids?: string[]
      augmented_sample_ids?: string[]
      split: DatasetSplit
    }
  ) =>
    apiPost<{ added_count: number; rejected_gan_count: number; message: string }>(
      `/api/datasets/${id}/samples`,
      body
    ),

  filterSamples: (
    id: string,
    body: {
      tags?: string[]
      annotation_status?: string
      split?: DatasetSplit
      include_augmented?: boolean
      page?: number
      page_size?: number
    }
  ) => apiPost<PaginatedData<Sample>>(`/api/datasets/${id}/samples/filter`, body),

  createSubset: (
    id: string,
    body: {
      name: string
      filter: {
        tags?: string[]
        annotation_status?: string
        split?: DatasetSplit
      }
      target_split: DatasetSplit
    }
  ) => apiPost<{ dataset_id: string; sample_count: number }>(`/api/datasets/${id}/create-subset`, body),

  export: (
    id: string,
    body: {
      format: 'yolo' | 'coco'
      split_include?: DatasetSplit[]
      version_name?: string
    }
  ) => apiPost<{ version_id: string; status: string }>(`/api/datasets/${id}/export`, body),

  getExportStatus: (versionId: string) =>
    apiGet<DatasetVersion>(`/api/datasets/export/${versionId}`),
}
