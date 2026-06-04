import { create } from 'zustand'
import type { WsMessage, WsMetricMessage, WsLogMessage, JobStatus } from '@/types'
import { createWebSocket } from '@/services/http'

interface MetricPoint {
  epoch: number
  [key: string]: number
}

interface TrainingState {
  // 当前正在监控的训练任务
  activeJobId: string | null
  jobStatus: JobStatus | null

  // 实时指标数据（用于 Recharts 折线图）
  metrics: MetricPoint[]

  // 实时日志
  logs: WsLogMessage[]

  // WebSocket 连接
  ws: WebSocket | null
  wsConnected: boolean

  // 操作
  connectToJob: (jobId: string) => void
  disconnectFromJob: () => void
  clearLogs: () => void
}

export const useTrainingStore = create<TrainingState>((set, get) => ({
  activeJobId: null,
  jobStatus: null,
  metrics: [],
  logs: [],
  ws: null,
  wsConnected: false,

  connectToJob: (jobId: string) => {
    // 先断开旧连接
    get().disconnectFromJob()

    const ws = createWebSocket(`/api/training/jobs/${jobId}/log`)

    ws.onopen = () => {
      set({ wsConnected: true })
    }

    ws.onmessage = (event: MessageEvent) => {
      try {
        const msg = JSON.parse(event.data as string) as WsMessage

        if (msg.type === 'metric') {
          const m = msg as WsMetricMessage
          set((state) => ({
            metrics: [
              ...state.metrics,
              { epoch: m.epoch, ...m.metrics },
            ],
          }))
        } else if (msg.type === 'log') {
          const l = msg as WsLogMessage
          set((state) => ({
            logs: [...state.logs.slice(-500), l], // 最多保留 500 条日志
          }))
        } else if (msg.type === 'status') {
          set({ jobStatus: msg.status })
        }
      } catch {
        // 忽略非 JSON 消息（如心跳 ping）
      }
    }

    ws.onerror = () => {
      set({ wsConnected: false })
    }

    ws.onclose = () => {
      set({ wsConnected: false, ws: null })
    }

    set({ ws, activeJobId: jobId, metrics: [], logs: [], jobStatus: null })
  },

  disconnectFromJob: () => {
    const { ws } = get()
    if (ws && ws.readyState !== WebSocket.CLOSED) {
      ws.close()
    }
    set({ ws: null, wsConnected: false, activeJobId: null })
  },

  clearLogs: () => set({ logs: [] }),
}))
