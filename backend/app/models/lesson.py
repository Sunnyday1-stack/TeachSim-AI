from datetime import datetime

from sqlalchemy import JSON, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Course(Base):
    __tablename__ = "courses"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    subject: Mapped[str] = mapped_column(String(50), default="")
    grade: Mapped[str] = mapped_column(String(50), default="")
    duration_minutes: Mapped[int] = mapped_column(Integer, default=10)
    objectives_json: Mapped[list] = mapped_column(JSON, default=list)
    concepts_json: Mapped[list] = mapped_column(JSON, default=list)
    lesson_steps_json: Mapped[list] = mapped_column(JSON, default=list)
    # 图片课件：[{"title": "原文件名", "image_path": "/api/uploads/courses/1/xxx.png"}, ...]
    # 存完整 URL 路径，前端拿到 <img :src> 直接能用，不用再拼字符串
    slides_json:Mapped[list] = mapped_column(JSON,default=list)
    created_at: Mapped[datetime] = mapped_column(default=datetime.now)

    students: Mapped[list["StudentProfile"]] = relationship(
        back_populates="course", cascade="all, delete-orphan"
    )
    # S3 新增：课程要能级联删除自己的会话。
    # LessonSession.course 那边要同步改成 back_populates="sessions"
    sessions: Mapped[list["LessonSession"]] = relationship(
        back_populates="course", cascade="all, delete-orphan"
    )


class StudentProfile(Base):
    __tablename__ = "student_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"))
    name: Mapped[str] = mapped_column(String(50))
    knowledge_level: Mapped[str] = mapped_column(String(20), default="beginner")   # beginner/intermediate/advanced
    participation: Mapped[str] = mapped_column(String(10), default="medium")       # low/medium/high
    questioning: Mapped[str] = mapped_column(String(10), default="medium")         # low/medium/high
    personality_tags_json: Mapped[list] = mapped_column(JSON, default=list)

    persona_prompt:Mapped[str] = mapped_column(String(1000),default="")
    course: Mapped[Course] = relationship(back_populates="students")

    @property
    def personality_tags(self) -> list:
        """存储列叫 personality_tags_json，面单字段叫 personality_tags。
        StudentProfileOut.model_validate(ORM对象) 按属性名取数——没有这个 property
        它会静默用默认值 []，性格标签就永远传不回前端（S5 修过）"""
        return self.personality_tags_json
    states: Mapped[list["StudentState"]] = relationship(
        back_populates="profile", cascade="all, delete-orphan"
    )


class LessonSession(Base):
    __tablename__ = "lesson_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"))
    status: Mapped[str] = mapped_column(String(20), default="not_started")  # not_started/preparing/ongoing/paused/reporting/completed/failed
    started_at: Mapped[datetime | None] = mapped_column(default=None)
    ended_at: Mapped[datetime | None] = mapped_column(default=None)
    current_slide: Mapped[int] = mapped_column(Integer, default=0)
    config_json: Mapped[dict] = mapped_column(JSON, default=dict)

    course: Mapped[Course] = relationship(back_populates="sessions")
    states: Mapped[list["StudentState"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )
    transcript: Mapped[list["TranscriptSegment"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )
    events: Mapped[list["ClassroomEvent"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )
    report: Mapped["EvaluationReport | None"] = relationship(
        back_populates="session", uselist=False, cascade="all, delete-orphan"
    )


class StudentState(Base):
    __tablename__ = "student_states"
    __table_args__ = (
        UniqueConstraint("session_id", "student_profile_id", name="uq_state_session_student"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("lesson_sessions.id"))
    student_profile_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.id"))
    known_concepts_json: Mapped[list] = mapped_column(JSON, default=list)
    misunderstood_concepts_json: Mapped[list] = mapped_column(JSON, default=list)
    recent_memory_json: Mapped[list] = mapped_column(JSON, default=list)

    session: Mapped[LessonSession] = relationship(back_populates="states")
    profile: Mapped[StudentProfile] = relationship(back_populates="states")


class TranscriptSegment(Base):
    __tablename__ = "transcript_segments"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("lesson_sessions.id"))
    speaker_type: Mapped[str] = mapped_column(String(20))          # teacher/student
    speaker_id: Mapped[int | None] = mapped_column(default=None)   # student 时为 StudentProfile.id
    text: Mapped[str] = mapped_column(Text)
    start_ms: Mapped[int] = mapped_column(Integer, default=0)
    end_ms: Mapped[int] = mapped_column(Integer, default=0)
    confidence: Mapped[float | None] = mapped_column(default=None)  # Mock 阶段为 None，接 ASR 后使用

    session: Mapped[LessonSession] = relationship(back_populates="transcript")


class ClassroomEvent(Base):
    __tablename__ = "classroom_events"
    __table_args__ = (Index("ix_events_session_time", "session_id", "timestamp_ms"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("lesson_sessions.id"))
    event_type: Mapped[str] = mapped_column(String(30))  # teacher_utterance/teacher_question/roll_call/student_response/slide_change/session_start/session_end
    timestamp_ms: Mapped[int] = mapped_column(Integer, default=0)
    actor_id: Mapped[int | None] = mapped_column(default=None)
    content_json: Mapped[dict] = mapped_column(JSON, default=dict)
    evidence_segment_ids_json: Mapped[list] = mapped_column(JSON, default=list)

    session: Mapped[LessonSession] = relationship(back_populates="events")


class EvaluationReport(Base):
    __tablename__ = "evaluation_reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("lesson_sessions.id"), unique=True)
    summary_json: Mapped[dict] = mapped_column(JSON, default=dict)
    strengths_json: Mapped[list] = mapped_column(JSON, default=list)
    improvements_json: Mapped[list] = mapped_column(JSON, default=list)
    coverage_json: Mapped[list] = mapped_column(JSON, default=list)
    # S5 课堂回顾增强：每个学生的表现明细 + 课堂流程时间线（复现老师思路与内容）
    students_json: Mapped[list] = mapped_column(JSON, default=list)
    timeline_json: Mapped[list] = mapped_column(JSON, default=list)
    generated_at: Mapped[datetime] = mapped_column(default=datetime.now)

    session: Mapped[LessonSession] = relationship(back_populates="report")

class StudentPreset(Base):
    """不属于任何课程的预设学生，供学生配置页「从预设导入」。

    按 knowledge_level 天然分三档（beginner/intermediate/advanced = 低/中/高），
    前端按这个字段分组渲染；老师把调好的学生「存为预设」也存到这张表
    """
    __tablename__ = "student_presets"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50))
    knowledge_level: Mapped[str] = mapped_column(String(20), default="beginner")
    participation: Mapped[str] = mapped_column(String(10), default="medium")
    questioning: Mapped[str] = mapped_column(String(10), default="medium")
    personality_tags_json: Mapped[list] = mapped_column(JSON, default=list)
    persona_prompt: Mapped[str] = mapped_column(String(1000), default="")
    created_at: Mapped[datetime] = mapped_column(default=datetime.now)

    @property
    def personality_tags(self) -> list:
        """同 StudentProfile：桥接存储列名与面单字段名"""
        return self.personality_tags_json