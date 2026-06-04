import { apiGet, apiPost } from './http'
import type { RadarTask, ProcessTypeInfo, RadarProcessParams, ProcessType } from '@/types'

export const radarApi = {
  preprocess: (params: {
    sample_id: string
    process_types: ProcessType[]
    params?: RadarProcessParams
  }) => apiPost<{ task_id: string; status: string }>('/api/radar/preprocess', params),

  getTaskStatus: (taskId: string) => apiGet<RadarTask>(`/api/radar/preprocess/${taskId}`),

  getProcessTypes: () => apiGet<ProcessTypeInfo[]>('/api/radar/process-types'),
}
