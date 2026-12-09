import { request } from './client'
import type { Course, CourseCreateInput, CourseSummary, StudentProfileInput } from '@/types/api'/** 课程列表（轻量面单，最新在前） */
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
