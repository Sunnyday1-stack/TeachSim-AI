import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import Base
from app.models.lesson import (
    ClassroomEvent,
    Course,
    EvaluationReport,
    LessonSession,
    StudentProfile,
    StudentState,
    TranscriptSegment,
)

@pytest.fixture()
def db() -> Session:
    engine = create_engine(
        "sqlite:///:memory:", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()

def _make_course_and_student(db: Session) -> tuple[LessonSession, StudentProfile]:
    course = Course(title="光的直线传播", subject="物理", grade="初二")
    db.add(course)
    db.flush()

    student = StudentProfile(
        course_id=course.id, name="小林", knowledge_level="intermediate"
    )
    db.add(student)
    db.flush()

    lesson = LessonSession(course_id=course.id)
    db.add(lesson)
    db.flush()
    return lesson, student

def test_create_course_persists(db: Session) -> None:
    course = Course(title="光的直线传播", objectives_json=["理解光沿直线传播"])
    db.add(course)
    db.commit()
    db.refresh(course)

    assert course.id is not None
    assert course.created_at is not None

def test_session_relationships(db: Session) -> None:
    lesson, student = _make_course_and_student(db)

    db.add_all(
        [
            StudentState(session_id=lesson.id, student_profile_id=student.id),
            TranscriptSegment(
                session_id=lesson.id, speaker_type="teacher", text="今天学习光沿直线传播"
            ),
            ClassroomEvent(
                session_id=lesson.id, event_type="session_start", timestamp_ms=0
            ),
            EvaluationReport(session_id=lesson.id, summary_json={"events": 1}),
        ]
    )
    db.commit()
    db.refresh(lesson)

    assert len(lesson.states) == 1
    assert len(lesson.transcript) == 1
    assert len(lesson.events) == 1
    assert lesson.report is not None

def test_duplicate_student_state_rejected(db: Session) -> None:
    lesson, student = _make_course_and_student(db)
    db.add(StudentState(session_id=lesson.id, student_profile_id=student.id))
    db.add(StudentState(session_id=lesson.id, student_profile_id=student.id))

    with pytest.raises(IntegrityError):
        db.commit()

def test_cascade_delete_session(db: Session) -> None:
    lesson, student = _make_course_and_student(db)
    db.add_all(
        [
            StudentState(session_id=lesson.id, student_profile_id=student.id),
            TranscriptSegment(session_id=lesson.id, speaker_type="teacher", text="测试"),
            ClassroomEvent(session_id=lesson.id, event_type="session_start"),
            EvaluationReport(session_id=lesson.id, summary_json={}),
        ]
    )
    db.commit()
    session_id = lesson.id

    db.delete(lesson)
    db.commit()

    assert db.query(TranscriptSegment).filter_by(session_id=session_id).count() == 0
    assert db.query(ClassroomEvent).filter_by(session_id=session_id).count() == 0
    assert db.query(EvaluationReport).filter_by(session_id=session_id).count() == 0
    assert db.query(StudentState).filter_by(session_id=session_id).count() == 0