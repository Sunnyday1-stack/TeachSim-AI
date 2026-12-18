import { request } from './client'
import type { UtteranceResult } from '@/types/api'

/**
 * 教师发言：一句话触发整场调度（转录 → 检测 → 匹配 → 点名 → 回应 → 留痕）
 * confidence：S4 语音输入时传浏览器 ASR 的识别置信度（0-1）；打字输入不传（后端存 None）
 */
export function sendUtterance(
  sessionId: number,
  text: string,
  confidence?: number | null,
): Promise<UtteranceResult> {
  // 置信度仅在确有值时携带：不往请求体里塞 null 字段，打字输入的请求保持原样
  const body: Record<string, unknown> = { text }
  if (confidence != null) body.confidence = confidence
  return request<UtteranceResult>(`/sessions/${sessionId}/utterances`, {
    method: 'POST',
    body: JSON.stringify(body),
  })
}
