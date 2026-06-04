import axios from 'axios'
import { message } from 'antd'
import type { ApiResponse } from '@/types'

// 所有请求经过 gateway（Vite dev server 代理 /api → http://localhost:8000）
const http = axios.create({
  baseURL: '/',
  timeout: 30000,
  headers: {
    'Content-Type': 'application/json',
  },
})

// 请求拦截器
http.interceptors.request.use(
  (config) => config,
  (error) => Promise.reject(error)
)

// 响应拦截器：统一处理业务错误码
http.interceptors.response.use(
  (response) => {
    const data = response.data as ApiResponse
    if (data.code !== 0) {
      message.error(data.message || '请求失败')
      return Promise.reject(new Error(data.message))
    }
    return response
  },
  (error) => {
    const msg =
      error.response?.data?.message ||
      error.message ||
      '网络错误，请检查服务状态'
    message.error(msg)
    return Promise.reject(error)
  }
)

// 提取 data 字段的辅助函数
export async function apiGet<T>(url: string, params?: Record<string, unknown>): Promise<T> {
  const res = await http.get<ApiResponse<T>>(url, { params })
  return res.data.data
}

export async function apiPost<T>(url: string, body?: unknown): Promise<T> {
  const res = await http.post<ApiResponse<T>>(url, body)
  return res.data.data
}

export async function apiPatch<T>(url: string, body?: unknown): Promise<T> {
  const res = await http.patch<ApiResponse<T>>(url, body)
  return res.data.data
}

export async function apiDelete<T>(url: string, body?: unknown): Promise<T> {
  const res = await http.delete<ApiResponse<T>>(url, { data: body })
  return res.data.data
}

// 文件上传（multipart/form-data）
export async function apiUpload<T>(url: string, formData: FormData): Promise<T> {
  const res = await http.post<ApiResponse<T>>(url, formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 120000, // 文件上传允许更长超时
  })
  return res.data.data
}

// 创建 WebSocket 连接（训练日志实时推送）
export function createWebSocket(path: string): WebSocket {
  const wsBase = window.location.protocol === 'https:' ? 'wss://' : 'ws://'
  const host = window.location.host
  return new WebSocket(`${wsBase}${host}${path}`)
}

export default http
