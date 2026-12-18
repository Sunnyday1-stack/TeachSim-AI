# 教师发言的面单：入参一句话，出参整场互动的摘要

from pydantic import BaseModel, Field


class TeacherUtteranceIn(BaseModel):
    """入参：教师说的这句话"""

    text: str = Field(min_length=1, max_length=2000)
    # S4 语音输入：浏览器 ASR 识别的置信度（0-1），打字输入时不传（None）
    # design 书约定：TranscriptSegment.confidence 为「接 ASR 后使用」，这里就是接入点
    confidence: float | None = Field(default=None, ge=0, le=1)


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
