// API 类型定义：与后端 Pydantic 出入参面单一一对应（schemas/*.py）
// 字段名用 snake_case，保持和 JSON 一致，不做二次映射

/* ---------- 课程 ---------- */

export type KnowledgeLevel = 'beginner' | 'intermediate' | 'advanced'
export type Level3 = 'low' | 'medium' | 'high'

/** 学生入参面单（StudentProfileIn）：创建课程 / 整批替换名单时提交 */
export interface StudentProfileInput {
  name: string
  knowledge_level: KnowledgeLevel
  participation: Level3
  questioning: Level3
  personality_tags: string[]
  /** S5 学生智能体：老师写的人设提示词（只影响说话风格，不影响调度；空串=按档案自动设定） */
  persona_prompt: string
}

/** 学生出参（StudentProfileOut）：入参 + 数据库生成的 id */
export interface StudentProfile extends StudentProfileInput {
  id: number
  course_id: number
}

/** 课程入参（CourseCreate）：允许空学生名单——先建课、后配学生两步走 */
export interface CourseCreateInput {
  title: string
  subject: string
  grade: string
  duration_minutes: number
  objectives: string[]
  concepts: string[]
  lesson_steps: string[]
  students: StudentProfileInput[]
}

/** 单张课件（SlideInfo）：title 展示名保留原文，image_path 可直接给 <img :src> */
export interface SlideInfo {
  title: string
  image_path: string
}

/** 课程出参（CourseOut） */
export interface Course {
  id: number
  title: string
  subject: string
  grade: string
  duration_minutes: number
  objectives: string[]
  concepts: string[]
  lesson_steps: string[]
  created_at: string
  students: StudentProfile[]
  slides: SlideInfo[]
}

/** AI 建议的教学步骤（LessonPlanOut）：不落库，老师确认编辑后走 PUT lesson-steps 保存。
 *  text = 教案提取原文，供老师对照检查 AI 分析是否靠谱 */
export interface LessonPlanSuggestion {
  steps: string[]
  text: string
}

/** 课程列表的轻量面单（CourseSummary）：不发详情，只带人数 */
export interface CourseSummary {
  id: number
  title: string
  subject: string
  grade: string
  duration_minutes: number
  created_at: string
  student_count: number
  slide_count: number
  step_count: number
}

/** 学生预设（StudentPresetOut）：全局预设库，不属于任何课程。
 *  按 knowledge_level 分低/中/高三档展示 */
export interface StudentPreset extends StudentProfileInput {
  id: number
}

/** 学生预设入参（StudentPresetIn）：字段与学生配置一致 */
export type StudentPresetInput = StudentProfileInput

/* ---------- 试讲会话 ---------- */

/** 七状态（LessonSession.status），与 classroom_state.py 的状态机一致 */
export type SessionStatus =
  | 'not_started'
  | 'preparing'
  | 'ongoing'
  | 'paused'
  | 'reporting'
  | 'completed'
  | 'failed'

export interface LessonSession {
  id: number
  course_id: number
  status: SessionStatus
  started_at: string | null
  ended_at: string | null
  current_slide: number
}

/** 会话列表面单（SessionSummary）：继承会话字段 + 课程标题 */
export interface SessionSummary {
  id: number
  course_id: number
  course_title: string
  status: SessionStatus
  started_at: string | null
  ended_at: string | null
  current_slide: number
}

/** 课堂事件（ClassroomEventOut）：报告结论可追溯的根基 */
export interface ClassroomEvent {
  id: number
  event_type: string
  timestamp_ms: number
  actor_id: number | null
  content: Record<string, unknown>
}

/* ---------- 教师发言 ---------- */

/** 学生回应摘要（StudentResponseOut）：课堂页的学生气泡 */
export interface StudentResponse {
  student_id: number
  student_name: string
  reply: string
  understood: boolean
  misconception: string | null
}

/** 一次教师发言触发的全部结果（UtteranceOut） */
export interface UtteranceResult {
  trigger: Record<string, unknown>
  concepts: string[]
  teacher_segment_id: number
  student_response: StudentResponse | null
  student_segment_id: number | null
}

/* ---------- 试讲报告 ---------- */

/** 报告里单个知识点的覆盖情况 */
export interface CoverageItem {
  concept: string
  mentioned: boolean
  mastered: boolean
  misunderstood: boolean
}

/** 报告里单个学生的课堂表现明细（S5 课堂回顾增强） */
export interface StudentReportItem {
  student_id: number
  name: string
  knowledge_level: KnowledgeLevel
  participation: Level3
  questioning: Level3
  personality_tags: string[]
  persona_prompt: string
  answered: number
  understood: number
  misunderstood: number
  known_concepts: string[]
  misunderstood_concepts: string[]
  responses: {
    time_ms: number
    text: string
    understood: boolean
    misconception: string | null
    concepts: string[]
  }[]
}

/** 课堂流程时间线条目（S5）：teacher 教师发言 / student 学生回应 / slide 翻页 */
export interface TimelineEntry {
  kind: 'teacher' | 'student' | 'slide'
  time_ms: number
  text: string
  trigger?: string
  concepts?: string[]
  student_id?: number
  student_name?: string
  understood?: boolean | null
  misconception?: string | null
}

/** 试讲报告（ReportOut 面单）：四块核心结论由确定性规则引擎生成，
 *  S5 增加学生明细与课堂流程时间线 */
export interface EvaluationReport {
  session_id: number
  summary: Record<string, number>
  strengths: string[]
  improvements: string[]
  coverage: CoverageItem[]
  students: StudentReportItem[]
  timeline: TimelineEntry[]
  generated_at: string
}
