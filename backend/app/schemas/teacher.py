# 教师发言的面单：入参一句话，出参整场互动的摘要

from pydantic import BaseModel, Field


class TeacherUtteranceIn(BaseModel):
    """入参：教师说的这句话"""

    text: str = Field(min_length=1, max_length=2000)


class StudentResponseOut(BaseModel):
    """学生回应摘要（前端课堂页的学生气泡用）"""

    student_id: int
    student_name: str
    reply: str
    understood: bool
    misconception: str | None


class UtteranceOut(BaseModel):
    """出参：一次发言触发的全部结果"""

    trigger: dict  # {"type": ..., "student_name": ...}
    concepts: list[str]  # 命中的知识点
    teacher_segment_id: int  # 教师转录段 id
    student_response: StudentResponseOut | None  # None = 没人选/没触发互动
    student_segment_id: int | None
