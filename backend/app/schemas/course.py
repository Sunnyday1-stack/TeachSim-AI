# 课程相关的「快递面单」：定义接口收什么（In）、发什么（Out），校验规则写在字段上自动执行
# 与 models/lesson.py 的分工：models 管数据库怎么存（货架），schemas 管接口怎么传（面单）

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.lesson import Course, StudentProfile


class StudentProfileIn(BaseModel):
    """入参面单：创建课程 / 替换学生名单时，前端提交的学生配置长这样"""

    name: str = Field(min_length=1, max_length=50)  # 字段级校验：名字 1-50 字
    # Literal = 枚举白名单：只许文档规定的三个取值，传别的自动 422
    knowledge_level: Literal["beginner", "intermediate", "advanced"] = "beginner"
    participation: Literal["low", "medium", "high"] = "medium"
    questioning: Literal["low", "medium", "high"] = "medium"
    personality_tags: list[str] = []  # 性格标签，如 curious / shy
    persona_prompt: str = Field(default="", max_length=1000)


class StudentProfileOut(StudentProfileIn):
    """出参面单：在入参基础上补上数据库生成的 id，返回给前端"""

    id: int
    course_id: int

    # from_attributes = 允许从 ORM 对象按属性名直接取值构造（model_validate 时用）
    model_config = ConfigDict(from_attributes=True)


class CourseCreate(BaseModel):
    """入参面单：POST /api/courses 的请求体"""

    title: str = Field(min_length=1, max_length=200)  # 必填：课程名
    subject: str = Field(default="", max_length=50)  # 选填：学科
    grade: str = Field(default="", max_length=50)  # 选填：年级
    duration_minutes: int = Field(default=10, ge=1, le=120)  # 预计时长 1-120 分钟
    objectives: list[str] = []  # 教学目标。注意接口名不带 _json：存储细节不泄露给前端
    concepts: list[str] = []  # 知识点列表
    lesson_steps: list[str] = []  # 教学步骤
    # 允许空名单——设计书流程是「先建课程 → 再进学生配置页」，两步走，不能在这里强制 3-5 人
    students: list[StudentProfileIn] = []


class CourseUpdate(BaseModel):
    """入参面单：PUT /api/courses/{id} 修订课程结构（不含学生，学生走独立接口）"""

    title: str = Field(min_length=1, max_length=200)
    subject: str = Field(default="", max_length=50)
    grade: str = Field(default="", max_length=50)
    duration_minutes: int = Field(default=10, ge=1, le=120)
    objectives: list[str] = []
    concepts: list[str] = []
    lesson_steps: list[str] = []


class SlideInfo(BaseModel):
    """单张课件的出参结构：标题+可直接访问的图片url

    注意必须定义在使用它（CourseOut）之前——Python 类体从上往下执行，
    后定义的名字在第 72 行执行时还不存在，import 会直接 NameError
    """

    title: str  # 展示用：保留上传时的原文件名
    image_path: str  # 图片 url


class CourseOut(BaseModel):
    """出参面单：所有课程接口统一返回的 JSON 结构"""

    id: int
    title: str
    subject: str
    grade: str
    duration_minutes: int
    objectives: list[str]
    concepts: list[str]
    lesson_steps: list[str]
    created_at: datetime
    students: list[StudentProfileOut] = []
    slides: list[SlideInfo] = []


def course_to_out(course: Course) -> CourseOut:
    """ORM → 出参模型的转换器。

    数据库列名（objectives_json）和接口字段名（objectives）故意不同，
    显式写转换最清晰：出问题时一眼能定位是哪一列
    """
    return CourseOut(
        id=course.id,
        title=course.title,
        subject=course.subject,
        grade=course.grade,
        duration_minutes=course.duration_minutes,
        objectives=course.objectives_json,  # 存储名 → 接口名
        concepts=course.concepts_json,
        lesson_steps=course.lesson_steps_json,
        created_at=course.created_at,
        # from_attributes 让 model_validate 能直接吃 ORM 对象
        students=[StudentProfileOut.model_validate(s) for s in course.students],
        slides=course.slides_json
    )


class CourseSummary(BaseModel):
    """课程列表的轻量面单：列表页只展示标题/学科/年级/人数+完成度三格，不发完整详情

    和 CourseOut 的区别：没有 objectives/concepts/lesson_steps/students 四个大块，
    只有一个 student_count 数字——接口按场景裁剪，不是越大越全越好
    """

    id: int
    title: str
    subject: str
    grade: str
    duration_minutes: int
    created_at: datetime
    student_count: int
    # 完成度三格（S5）：前端课程管理页用，不用再为每门课单独发详情请求（消 N+1）
    slide_count: int
    step_count: int
# === S4 新增：教案上传 + 步骤保存 ===

class LessonPlanOut(BaseModel):
    """AI 建议步骤的出参面单。故意和 CourseOut 分开：
    建议步骤不落库，只返回给前端让老师确认编辑，确认后才走 LessonStepsIn 保存。
    text 是从教案文件里提取出的原文——老师要能对照原文检查 AI 分析得对不对"""
    steps: list[str]
    text: str

class LessonStepsIn(BaseModel):
    """老师确认后的保存面单。字段名 lesson_steps 和 CourseCreate 里的保持一致"""
    lesson_steps: list[str] = Field(min_length=1, max_length=12)  # 课堂页步骤卡翻页，步骤太多翻不完

class StudentPresetIn(BaseModel):
    """预设学生入参：字段和学生配置一致 + persona_prompt"""

    name: str = Field(min_length=1, max_length=50)
    knowledge_level: Literal["beginner", "intermediate", "advanced"] = "beginner"
    participation: Literal["low", "medium", "high"] = "medium"
    questioning: Literal["low", "medium", "high"] = "medium"
    personality_tags: list[str] = []
    persona_prompt: str = Field(default="", max_length=1000)

class StudentPresetOut(StudentPresetIn):
    """预设出参：补上数据库生成的 id"""

    id: int
    model_config = ConfigDict(from_attributes=True)