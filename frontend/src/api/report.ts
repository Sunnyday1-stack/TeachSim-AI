import { request } from './client'
import type { EvaluationReport } from '@/types/api'

/** 生成报告（POST 有副作用：插报告 + 留痕事件 + 会话 → completed；仅 reporting 可调） */
export function generateReport(sessionId: number): Promise<EvaluationReport> {
  return request<EvaluationReport>(`/sessions/${sessionId}/report`, { method: 'POST' })
}

/** 查看已生成的报告（GET 纯读取；没生成过 404） */
export function fetchReport(sessionId: number): Promise<EvaluationReport> {
  return request<EvaluationReport>(`/sessions/${sessionId}/report`)
}
