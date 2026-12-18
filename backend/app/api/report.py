# 报告接口：POST 生成（reporting → completed），GET 查看已生成的报告
import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.lesson import (
    ClassroomEvent,
    Course,
    EvaluationReport,
    LessonSession,
    StudentState,
    TranscriptSegment,
)
from app.schemas.report import ReportOut
from app.services.classroom_state import ensure_transition
from app.services.report_generator import generate_report

router = APIRouter(prefix="/sessions", tags=["report"])


def _now_ms() -> int:
    return int(time.time() * 1000)

@router.post("/{session_id}/report", response_model=ReportOut)
def generate(session_id: int, db: Session = Depends(get_db)) -> ReportOut:
    """生成报告：仅 reporting 状态可生成（其他状态 409），生成后 → completed"""
    session = db.get(LessonSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="会话不存在")

    # 复用状态机：不是 reporting 就拒绝（409 翻译，和 sessions.py 同款写法）
    try:
        ensure_transition(session.status, "completed")
    except ValueError as e:
        raise HTTPException(status_code=409, detail=f"状态转换冲突：{e}")

    course = db.get(Course, session.course_id)
    all_segments = (
        db.query(TranscriptSegment)
        .filter(TranscriptSegment.session_id == session_id)
        .order_by(TranscriptSegment.start_ms, TranscriptSegment.id)
        .all()
    )
    teacher_texts = [seg.text for seg in all_segments if seg.speaker_type == "teacher"]
    events = (
        db.query(ClassroomEvent)
        .filter(ClassroomEvent.session_id == session_id)
        .order_by(ClassroomEvent.timestamp_ms)
        .all()
    )
    states = db.query(StudentState).filter(StudentState.session_id == session_id).all()

    result = generate_report(
        teacher_texts,
        events,
        states,
        course.concepts_json,
        [s.name for s in course.students],  # 点名判定需要学生名单（和 teacher.py 同款）
        transcript=all_segments,            # S5：课堂流程复现
        students=course.students,           # S5：每个学生的明细
    )

    # 模型列名是 *_json（存储层），面单字段不带 _json（接口层）
    report = EvaluationReport(
        session_id=session_id,
        summary_json=result["summary"],
        strengths_json=result["strengths"],
        improvements_json=result["improvements"],
        coverage_json=result["coverage"],
        students_json=result["students"],
        timeline_json=result["timeline"],
    )
    db.add(report)
    db.flush()  # 必须 flush 才能拿到 report.id——不 flush 这里是 None，事件里就存了个 null

    # 报告生成也留痕——「一切皆事件」贯穿到底
    db.add(
        ClassroomEvent(
            session_id=session_id,
            event_type="report_generated",
            timestamp_ms=_now_ms(),
            actor_id=None,
            content_json={"report_id": report.id, "concepts_total": len(course.concepts_json)},
            evidence_segment_ids_json=[],
        )
    )

    session.status = "completed"  # 状态机已校验过 reporting → completed 合法
    db.commit()
    db.refresh(report)

    return ReportOut(
        session_id=session_id,
        summary=report.summary_json,
        strengths=report.strengths_json,
        improvements=report.improvements_json,
        coverage=report.coverage_json,
        students=report.students_json or [],
        timeline=report.timeline_json or [],
        generated_at=report.generated_at,
    )

@router.get("/{session_id}/report", response_model=ReportOut)
def get_report(session_id: int, db: Session = Depends(get_db)) -> ReportOut:
    """查看已生成的报告；没生成过返回 404（不返回 null 让前端猜）"""
    report = db.query(EvaluationReport).filter(EvaluationReport.session_id == session_id).first()
    if report is None:
        raise HTTPException(status_code=404, detail="报告尚未生成")
    return ReportOut(
        session_id=session_id,
        summary=report.summary_json,
        strengths=report.strengths_json,
        improvements=report.improvements_json,
        coverage=report.coverage_json,
        students=report.students_json or [],
        timeline=report.timeline_json or [],
        generated_at=report.generated_at,
    )