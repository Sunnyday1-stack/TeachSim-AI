import { request } from './client'
import type { StudentPreset, StudentPresetInput } from '@/types/api'

/** 学生预设列表（全局预设库，最新在前；前端按 knowledge_level 分组展示） */
export function fetchPresets(): Promise<StudentPreset[]> {
  return request<StudentPreset[]>('/student-presets')
}

/** 把学生存为预设（同名不去重，靠 id 区分） */
export function createPreset(data: StudentPresetInput): Promise<StudentPreset> {
  return request<StudentPreset>('/student-presets', {
    method: 'POST',
    body: JSON.stringify(data),
  })
}

/** 删除预设（204 无返回体；不影响任何课程里已导入的学生） */
export function deletePreset(presetId: number): Promise<void> {
  return request<void>(`/student-presets/${presetId}`, { method: 'DELETE' })
}
