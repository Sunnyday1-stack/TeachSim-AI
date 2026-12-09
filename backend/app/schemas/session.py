# 试讲会话的面单：创建入参、出参、课堂事件出参

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# 七状态枚举。SessionOut 和 SessionSummary 都用，提取成别名避免两处维护
SessionStatus = Literal[
    "not_started","preparing","ongoing","paused","reporting","completed","failed"
]
class SessionCreate(BaseModel):
    """入参面单：从哪门课创建试讲会话"""

    course_id: int = Field(ge=1)

class SessionOut(BaseModel):
    """出参面单：会话状态（前端课堂页靠 status 渲染不同的界面）"""

    id: int
    course_id: int
    status: SessionStatus
    started_at: datetime | None
    ended_at: datetime | None
    current_slide: int

    model_config = ConfigDict(from_attributes=True)

class ClassroomEventOut(BaseModel):
    """出参面单：单条课堂事件"""

    id: int
    event_type: str  # session_start / session_end / student_response / slide_change ...
    timestamp_ms: int  # 毫秒时间戳（设计书统一用毫秒）
    actor_id: int | None  # 谁触发的（学生 id / 教师= None）
    content: dict  # 事件内容，结构随 event_type 变化，所以用 dict

def event_to_out(event) -> ClassroomEventOut:
    """ORM → 出参（content_json 列 → content 字段）"""
    return ClassroomEventOut(
        id=event.id,
        event_type=event.event_type,
        timestamp_ms=event.timestamp_ms,
        actor_id=event.actor_id,
        content=event.content_json,
    )


class SessionSummary(SessionOut):
    """会话列表面单：工作台「最近试讲」用。继承 SessionOut，只补课程标题

    注意：继承的字段（id/status/...）不用重新声明；这里唯一的新字段是 course_title。
    之前漏写它 → 接口传了 course_title 被 Pydantic 静默丢弃，返回里没有课程标题，
    这类「不报错但字段丢了」的 bug 比 ImportError 难查——测试必须断言新字段真的在
    """

    course_title: str

class SlideUpdate(BaseModel):
    """翻页入参：只收页码，合法性（范围/状态）由接口层和状态机管"""

    slide: int = Field(ge=0)  # 0-based；显示时前端 +1