# 试讲会话接口：创建 → 开始 → 暂停/恢复 → 结束，全程记录课堂事件
# 状态流转规则在 services/classroom_state.py，本文件只负责 HTTP 概念（404/409）

import time
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.lesson import ClassroomEvent, Course, LessonSession, StudentState
from app.schemas.session import (
    ClassroomEventOut,
    SessionCreate,
    SessionOut,
    SessionSummary,
    SlideUpdate,
    event_to_out,
)
from app.services.classroom_state import ensure_transition

router = APIRouter(prefix="/sessions", tags=["sessions"])


def _now_ms() -> int:
    """当前毫秒时间戳。设计书规定：事件排序统一用毫秒时间戳"""
    return int(time.time() * 1000)


def _get_session_or_404(db: Session, session_id: int) -> LessonSession:
    """按 id 查会话，查不到抛 404

    约定：辅助函数 db 在前、资源 id 在后（与 _get_course_or_404 一致）。
    定义改成什么样，所有调用处必须跟着改——位置参数按位置硬塞，不一致就炸
    """
    session = db.get(LessonSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    return session


def _transition_or_409(session: LessonSession, target: str) -> None:
    """调用状态机校验流转；service 层抛的 ValueError 在这里翻译成 HTTP 409

    注意：不需要 db 参数——校验只读内存里的状态，不碰数据库
    （旧版签名里带 db 但从未使用，属于多余参数，已删）
    """
    try:
        ensure_transition(session.status, target)
    except ValueError as e:
        # 409 Conflict = 请求内容和数据都合法，错在「此刻状态不允许」（时机问题）
        # 和 422（请求格式/内容不合法）是两回事
        raise HTTPException(status_code=409, detail=f"状态转换冲突：{e}")


def _record_event(
    db: Session,
    session_id: int,
    event_type: str,
    content: dict,
    actor_id: int | None = None,
) -> ClassroomEvent:
    """记一条课堂事件。所有状态变化都留痕——这是「可追溯性」的根基

    关键字参数必须和 ORM 列名一字不差：
    content_json（不是 content）、evidence_segment_ids_json（segment 单数）
    """
    event = ClassroomEvent(
        session_id=session_id,
        event_type=event_type,
        timestamp_ms=_now_ms(),
        actor_id=actor_id,
        content_json=content,
        evidence_segment_ids_json=[],
    )
    db.add(event)
    return event


@router.post("", response_model=SessionOut)
def create_session(data: SessionCreate, db: Session = Depends(get_db)) -> SessionOut:
    """创建试讲会话，并为每名学生初始化一份课堂状态"""
    # 1) 课程必须存在（不复用课程模块的私有函数，各自自查更清晰）
    course = db.get(Course, data.course_id)
    if course is None:
        raise HTTPException(status_code=404, detail="课程不存在")

    # 2) 造会话草稿，flush 拿到 session.id
    session = LessonSession(course_id=course.id)
    db.add(session)
    db.flush()

    # 3) 每名学生一份初始课堂状态（known/misunderstood/memory 都从空开始）
    for student in course.students:
        db.add(
            StudentState(
                session_id=session.id,
                student_profile_id=student.id,
                known_concepts_json=[],
                misunderstood_concepts_json=[],
                recent_memory_json=[],
            )
        )
    db.commit()
    db.refresh(session)
    return SessionOut.model_validate(session)


@router.post("/{session_id}/start", response_model=SessionOut)
def start_session(session_id: int, db: Session = Depends(get_db)) -> SessionOut:
    """开始试讲：not_started → ongoing，记录 session_start 事件"""
    session = _get_session_or_404(db, session_id)
    _transition_or_409(session, "ongoing")

    session.status = "ongoing"
    session.started_at = datetime.now()  # datetime 给人看；事件排序用毫秒时间戳
    _record_event(db, session_id, "session_start", {"slide": session.current_slide})
    db.commit()
    db.refresh(session)
    return SessionOut.model_validate(session)


@router.post("/{session_id}/pause", response_model=SessionOut)
def pause_or_resume(session_id: int, db: Session = Depends(get_db)) -> SessionOut:
    """暂停 / 恢复：一个接口切换两种状态，具体去哪由当前状态决定"""
    session = _get_session_or_404(db, session_id)
    # 三元表达式只算「意图」；合法性由 ensure_transition 查表把关——双层防线
    # （not_started 算出的 "paused" 会被状态机拒绝 → 409，不会真的暂停）
    target = "ongoing" if session.status == "paused" else "paused"
    _transition_or_409(session, target)

    session.status = target
    db.commit()
    db.refresh(session)
    return SessionOut.model_validate(session)


@router.post("/{session_id}/end", response_model=SessionOut)
def end_session(session_id: int, db: Session = Depends(get_db)) -> SessionOut:
    """结束试讲：进行中/暂停中 → reporting。报告生成（模块 5）再把 reporting → completed"""
    session = _get_session_or_404(db, session_id)
    _transition_or_409(session, "reporting")

    session.status = "reporting"
    session.ended_at = datetime.now()
    _record_event(db, session.id, "session_end", {})
    db.commit()
    db.refresh(session)
    return SessionOut.model_validate(session)


@router.get("/{session_id}/events", response_model=list[ClassroomEventOut])
def list_events(session_id: int, db: Session = Depends(get_db)) -> list[ClassroomEventOut]:
    """按时间顺序返回本次试讲的所有课堂事件"""
    session = _get_session_or_404(db, session_id)
    events = (
        db.query(ClassroomEvent)
        .filter(ClassroomEvent.session_id == session.id)
        .order_by(ClassroomEvent.timestamp_ms)  # 模块 1 建的联合索引在这里生效
        .all()
    )
    return [event_to_out(e) for e in events]


@router.get("", response_model=list[SessionSummary])
def list_sessions(db:Session = Depends(get_db)) -> list[SessionSummary]:
    """会话列表：工作台「最近试讲」用

    按 id 倒序而不是 created_at——LessonSession 没有 created_at 列，
    自增主键本身就是天然的创建顺序（id 越大创建越晚）
    """
    sessions = db.query(LessonSession).order_by(LessonSession.id.desc()).all()
    return [
        SessionSummary(
            id=s.id,
            course_id=s.course_id,
            course_title=s.course.title,  # relationship 惰性加载，同样存在 N+1
            status=s.status,
            started_at=s.started_at,
            ended_at=s.ended_at,
            current_slide=s.current_slide,
        )
        for s in sessions
    ]

@router.get("/{session_id}", response_model=SessionOut)
def get_session(session_id: int, db: Session = Depends(get_db)) -> SessionOut:
    """单个会话详情：课堂页刷新/轮询状态用（复用现成的 404 工具函数）"""
    return SessionOut.model_validate(_get_session_or_404(db, session_id))

@router.put("/{session_id}/slide", response_model=SessionOut)
def change_slide(
    session_id: int, data: SlideUpdate, db: Session = Depends(get_db)
) -> SessionOut:
    """翻页：0-based；ongoing/paused 记 slide_change 事件，not_started 是备课预览不记"""
    session = _get_session_or_404(db, session_id)
    course = db.get(Course, session.course_id)

    # 范围校验：有课件以课件张数为准（S3 定案），没课件才用教学步骤数兜底
    # （列名核对过：slides_json / lesson_steps_json）
    total = len(course.slides_json) or len(course.lesson_steps_json)
    if total == 0:
        raise HTTPException(status_code=422, detail="该课程未上传课件且未配置教学步骤，无法翻页")
    if data.slide >= total:
        raise HTTPException(status_code=422, detail=f"页码超出范围：共 {total} 页（0~{total - 1}）")

    # 事件记录规则：讲课中（ongoing/paused）翻页是课堂事件；
    # 未开课翻页是备课预览、已结束后翻页是回看——都不污染时间线
    if session.status in ("ongoing", "paused"):
        _record_event(db, session_id, "slide_change", {"slide": data.slide})

    session.current_slide = data.slide
    db.commit()
    db.refresh(session)
    return SessionOut.model_validate(session)