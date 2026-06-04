import { create } from 'zustand'
import type { HealthStatus } from '@/types'
import { systemApi } from '@/services/system'

interface GlobalState {
  // 系统健康状态
  healthStatus: HealthStatus | null
  healthLoading: boolean
  lastHealthCheck: number | null

  // 操作
  checkHealth: () => Promise<void>
}

export const useGlobalStore = create<GlobalState>((set) => ({
  healthStatus: null,
  healthLoading: false,
  lastHealthCheck: null,

  checkHealth: async () => {
    set({ healthLoading: true })
    try {
      const status = await systemApi.getHealth()
      set({ healthStatus: status, lastHealthCheck: Date.now() })
    } catch {
      // 健康检查失败不弹错误提示，只标记状态
      set({ healthStatus: null })
    } finally {
      set({ healthLoading: false })
    }
  },
}))
