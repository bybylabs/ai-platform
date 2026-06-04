import { apiGet, apiPost } from './http'
import type {
  AnnotationProject,
  AnnotationProjectDetail,
  AutoAnnotateTask,
  Modality,
  TaskType,
  PaginatedData,
} from '@/types'

export const annotationApi = {
  listProjects: (params?: { dataset_id?: string; page?: number; page_size?: number }) =>
    apiGet<PaginatedData<AnnotationProject>>('/api/annotation/projects', params as Record<string, unknown>),

  createProject: (body: {
    dataset_id?: string
    name: string
    modality: Modality
    task_type: TaskType
    classes: string[]
  }) => apiPost<AnnotationProjectDetail>('/api/annotation/projects', body),

  importSamples: (projectId: string, sampleIds: string[]) =>
    apiPost<{ imported_count: number; skipped_count: number }>(
      `/api/annotation/projects/${projectId}/import`,
      { sample_ids: sampleIds }
    ),

  autoAnnotate: (
    projectId: string,
    body: {
      model_name: string
      confidence_threshold?: number
      sample_ids?: string[]
    }
  ) =>
    apiPost<{ task_id: string; status: string; estimated_count: number }>(
      `/api/annotation/projects/${projectId}/auto-annotate`,
      body
    ),

  getAutoAnnotateStatus: (taskId: string) =>
    apiGet<AutoAnnotateTask>(`/api/annotation/auto-annotate/${taskId}`),

  exportAnnotations: (projectId: string, includeUnreviewed?: boolean) =>
    apiPost<{ exported_count: number; skipped_count: number }>(
      `/api/annotation/projects/${projectId}/export`,
      { include_unreviewed_auto: includeUnreviewed ?? false }
    ),

  getProjectStats: (projectId: string) =>
    apiGet<{
      total_tasks: number
      annotated: number
      unannotated: number
      auto_annotated: number
      auto_reviewed: number
      manually_annotated: number
      class_distribution: Record<string, number>
    }>(`/api/annotation/projects/${projectId}/stats`),
}
