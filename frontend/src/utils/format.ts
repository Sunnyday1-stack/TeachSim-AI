/**
 * 展示层的「翻译表」：状态/事件/枚举 → 中文 + 时间格式化
 * 与后端枚举一字不差对齐（改后端枚举时这里会编译报错吗？不会——Record 键多写少写都不查，
 * 所以对齐靠代码评审，改枚举要两处同步）
 */
import type { SessionStatus } from '@/types/api'

export const SESSION_STATUS_LABELS: Record<SessionStatus, string> = {
  not_started: '未开始',
  preparing: '准备中',
  ongoing: '进行中',
  paused: '已暂停',
  reporting: '报告生成中',
  completed: '已完成',
  failed: '失败',
}

/** el-tag 的 type 映射（空字符串 = 主题金色） */
export const SESSION_STATUS_TAG: Record<SessionStatus, 'primary' | 'info' | 'warning' | 'success' | 'danger' | ''> = {
  not_started: 'info',
  preparing: 'info',
  ongoing: 'primary',
  paused: 'warning',
  reporting: 'warning',
  completed: 'success',
  failed: 'danger',
}

export const EVENT_TYPE_LABELS: Record<string, string> = {
  session_start: '开始上课',
  session_end: '下课',
  student_response: '学生回应',
  slide_change: '切换幻灯片',
}

export const TRIGGER_LABELS: Record<string, string> = {
  call_by_name: '点名', // 注意：后端触发类型是 call_by_name，不是 roll_call
  question: '提问',
  statement: '陈述',
}

/** ISO 时间 → 本地可读（后端 datetime 序列化成 ISO 字符串） */
export function formatDateTime(iso: string | null): string {
  if (!iso) return '—'
  return new Date(iso).toLocaleString('zh-CN', { hour12: false })
}

/** 毫秒时间戳 → 只显示时分秒（课堂内事件都在同一天） */
export function formatTime(ms: number): string {
  return new Date(ms).toLocaleTimeString('zh-CN', { hour12: false })
}
