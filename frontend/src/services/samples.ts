import { apiGet, apiPost, apiDelete, apiUpload } from './http'
import type { Sample, UploadResult, PaginatedData, Modality, SampleStatus } from '@/types'

export interface SampleListParams {
  modality?: Modality
  status?: SampleStatus
  page?: number
  page_size?: number
}

export const samplesApi = {
  upload: (file: File, modality: Modality, name?: string) => {
    const form = new FormData()
    form.append('file', file)
    form.append('modality', modality)
    if (name) form.append('name', name)
    return apiUpload<UploadResult>('/api/samples/upload', form)
  },

  list: (params?: SampleListParams) =>
    apiGet<PaginatedData<Sample>>('/api/samples', params as Record<string, unknown>),

  get: (id: string) => apiGet<Sample>(`/api/samples/${id}`),

  delete: (id: string) => apiDelete<void>(`/api/samples/${id}`),

  addTags: (id: string, tags: string[]) =>
    apiPost<void>(`/api/samples/${id}/tags`, { tags }),

  removeTags: (id: string, tags: string[]) =>
    apiDelete<void>(`/api/samples/${id}/tags`, { tags }),

  search: (params: { tags?: string; modality?: Modality; page?: number; page_size?: number }) =>
    apiGet<PaginatedData<Sample>>('/api/samples/search', params as Record<string, unknown>),
}
