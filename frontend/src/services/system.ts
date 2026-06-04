import { apiGet } from './http'
import type { HealthStatus } from '@/types'

export const systemApi = {
  getHealth: () => apiGet<HealthStatus>('/api/health'),
}
