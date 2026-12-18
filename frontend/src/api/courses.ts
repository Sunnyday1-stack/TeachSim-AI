import { request } from './client'
import type {
  Course,
  CourseCreateInput,
  CourseSummary,
  LessonPlanSuggestion,
  StudentProfileInput,
} from '@/types/api'

/** 课程列表（轻量面单，最新在前） */
export function fetchCourses(): Promise<CourseSummary[]> {
  return request<CourseSummary[]>('/courses')
}

/** 创建课程（可空名单，学生后配） */
export function createCourse(data: CourseCreateInput): Promise<Course> {
  return request<Course>('/courses', { method: 'POST', body: JSON.stringify(data) })
}

/** 课程详情（含学生名单） */
export function fetchCourse(courseId: number): Promise<Course> {
  return request<Course>(`/courses/${courseId}`)
}

/** 修订课程结构（PUT 全量覆盖；学生名单走 replaceStudents） */
export function updateCourse(
  courseId: number,
  data: Omit<CourseCreateInput, 'students'>,
): Promise<Course> {
  return request<Course>(`/courses/${courseId}`, {
    method: 'PUT',
    body: JSON.stringify(data),
  })
}

/** 整批替换学生名单（后端强制 3-5 人） */
export function replaceStudents(
  courseId: number,
  students: StudentProfileInput[],
): Promise<Course> {
  return request<Course>(`/courses/${courseId}/students`, {
    method: 'PUT',
    body: JSON.stringify(students),
  })
}

/** 批量上传图片课件（multipart；字段名 files 与后端 File(...) 参数一致） */
export function uploadSlides(courseId: number, files: File[]): Promise<Course> {
  const form = new FormData()
  for (const file of files) {
    form.append('files', file)
  }
  return request<Course>(`/courses/${courseId}/slides`, {
    method: 'POST',
    body: form, // FormData：client 不会给它设 JSON 头，浏览器自动补 multipart boundary
  })
}

/** 删除课程（级联删学生/会话/课件文件；204 无返回体） */
export function deleteCourse(courseId: number): Promise<void> {
  return request<void>(`/courses/${courseId}`, { method: 'DELETE' })
}

/** 上传教案 → AI 建议教学步骤（S4；multipart 单文件，字段名 file 与后端参数一致）
 *  只返回建议不落库——AI 辅助备课、教师定稿 */
export function generateLessonPlan(courseId: number, file: File): Promise<LessonPlanSuggestion> {
  const form = new FormData()
  form.append('file', file)
  return request<LessonPlanSuggestion>(`/courses/${courseId}/lesson-plan`, {
    method: 'POST',
    body: form,
  })
}

/** 保存老师确认后的教学步骤（轻量接口：只动步骤一列，1-12 步由后端 schema 校验） */
export function saveLessonSteps(courseId: number, steps: string[]): Promise<Course> {
  return request<Course>(`/courses/${courseId}/lesson-steps`, {
    method: 'PUT',
    body: JSON.stringify({ lesson_steps: steps }),
  })
}
