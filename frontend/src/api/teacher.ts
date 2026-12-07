import { request } from './client'
import type { UtteranceResult } from '@/types/api'

/** 教师发言：一句话触发整场调度（转录 → 检测 → 匹配 → 点名 → 回应 → 留痕） */
export function sendUtterance(sessionId: number, text: string): Promise<UtteranceResult> {
  return request<UtteranceResult>(`/sessions/${sessionId}/utterances`, {
    method: 'POST',
    body: JSON.stringify({ text }),
  })
}
