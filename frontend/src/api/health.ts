import { request } from './client'
import type { HealthResponse } from '@/types/health'

/** 健康检查：导航栏的「后端在线」状态点用 */
export function fetchHealth(): Promise<HealthResponse> {
  return request<HealthResponse>('/health')
}
