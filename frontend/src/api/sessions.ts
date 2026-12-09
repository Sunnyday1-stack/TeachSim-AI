import { request } from './client'
import type { ClassroomEvent, LessonSession, SessionSummary } from '@/types/api'

/** 会话列表（工作台「最近试讲」，最新在前） */
export function fetchSessions(): Promise<SessionSummary[]> {
  return request<SessionSummary[]>('/sessions')
}

/** 单个会话详情（课堂页轮询状态用） */
export function fetchSession(sessionId: number): Promise<LessonSession> {
  return request<LessonSession>(`/sessions/${sessionId}`)
}

/** 创建试讲会话（同时为每名学生初始化课堂状态） */
export function createSession(courseId: number): Promise<LessonSession> {
  return request<LessonSession>('/sessions', {
    method: 'POST',
    body: JSON.stringify({ course_id: courseId }),
  })
}

/** 开始试讲：not_started → ongoing */
export function startSession(sessionId: number): Promise<LessonSession> {
  return request<LessonSession>(`/sessions/${sessionId}/start`, { method: 'POST' })
}

/** 暂停 / 恢复（一个接口按当前状态自动切换） */
export function togglePause(sessionId: number): Promise<LessonSession> {
  return request<LessonSession>(`/sessions/${sessionId}/pause`, { method: 'POST' })
}

/** 结束试讲：→ reporting（报告生成后 → completed，接口在补） */
export function endSession(sessionId: number): Promise<LessonSession> {
  return request<LessonSession>(`/sessions/${sessionId}/end`, { method: 'POST' })
}

/** 翻页：not_started 是备课预览（不记事件）；ongoing/paused 记 slide_change 事件 */
export function updateSlide(sessionId: number, slide: number): Promise<LessonSession> {
  return request<LessonSession>(`/sessions/${sessionId}/slide`, {
    method: 'PUT',
    body: JSON.stringify({ slide }),
  })
}

/** 按时间顺序取本次试讲的全部课堂事件 */
export function fetchEvents(sessionId: number): Promise<ClassroomEvent[]> {
  return request<ClassroomEvent[]>(`/sessions/${sessionId}/events`)
}
