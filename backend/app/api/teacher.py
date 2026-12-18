# 教师发言接口：调度器五环节的「串装车间」
# 流程：记转录 → 触发检测 → 概念匹配 → 学生选择 → 回应生成 → 状态更新 → 事件记录
# 注意：JSON 列不能就地 append（ORM 追踪不到），必须整体重新赋值——本文件多处体现

import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.lesson import (
    ClassroomEvent,
    Course,
    LessonSession,
    StudentState,
    TranscriptSegment,
)
from app.schemas.teacher import StudentResponseOut, TeacherUtteranceIn, UtteranceOut
from app.services.concept_matcher import match_concepts
from app.services.student_responder import generate_response
from app.services.student_selector import select_student
from app.services.trigger_detector import detect_trigger

router = APIRouter(prefix="/sessions", tags=["teacher"])


def _now_ms() -> int:
    return int(time.time() * 1000)


@router.post("/{session_id}/utterances", response_model=UtteranceOut)
def teacher_speak(
    session_id: int, data: TeacherUtteranceIn, db: Session = Depends(get_db)
) -> UtteranceOut:
    # 0) 会话必须存在且进行中——不在 ongoing 状态发言属于时序错误（409）
    session = db.get(LessonSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    if session.status != "ongoing":
        raise HTTPException(
            status_code=409, detail=f"会话处于 {session.status} 状态，进行中才能发言"
        )

    course = db.get(Course, session.course_id)

    # 1) 教师发言先入转录（speaker_id 留空 = 教师）
    teacher_seg = TranscriptSegment(
        session_id=session.id,
        speaker_type="teacher",
        start_ms=_now_ms(),
        text=data.text,
        confidence=data.confidence,
    )
    db.add(teacher_seg)
    db.flush()  # 拿 teacher_seg.id，后面事件要引用它作证据

    # 2) 触发检测 + 概念匹配（两个纯规则服务，零依赖）
    trigger = detect_trigger(data.text, [s.name for s in course.students])
    concepts_hit = match_concepts(data.text, course.concepts_json)

    # 3) 学生选择：先把本节课所有学生的状态查出来（student_id → StudentState）
    states = {
        st.student_profile_id: st
        for st in db.query(StudentState)
        .filter(StudentState.session_id == session.id)
        .all()
    }
    selected = select_student(trigger, course.students, states, concepts_hit, _now_ms())

    student_out = None
    student_seg_id = None
    if selected is not None:
        # 4) 回应生成（S5：LLM 智能体 + 模板兜底；调度仍是规则引擎）
        # 把学生档案、本节课状态、教师原句、命中知识点、当前步骤、最近对话一起交给 LLM；
        # 任何失败（没 key/超时/格式不对）内部自动回退模板，课堂不中断
        recent_segments = (
            db.query(TranscriptSegment)
            .filter(
                TranscriptSegment.session_id == session.id,
                TranscriptSegment.id < teacher_seg.id,
            )
            .order_by(TranscriptSegment.id.desc())
            .limit(6)
            .all()
        )[::-1]  # 倒序取最近 6 条再翻回正序（按时间先后喂给 LLM）
        name_by_id = {s.id: s.name for s in course.students}
        recent_dialogue = [
            {
                "speaker": "老师" if seg.speaker_type == "teacher" else name_by_id.get(seg.speaker_id, "学生"),
                "text": seg.text,
            }
            for seg in recent_segments
        ]
        steps = course.lesson_steps_json or []
        current_step = steps[session.current_slide] if 0 <= session.current_slide < len(steps) else None

        response = generate_response(
            selected,
            concepts_hit,
            trigger["type"] == "question",
            teacher_text=data.text,
            state=states[selected.id],
            course=course,
            current_step=current_step,
            recent_dialogue=recent_dialogue,
        )

        seg = TranscriptSegment(
            session_id=session.id,
            speaker_type="student",
            speaker_id=selected.id,  # 模型列名是 speaker_id（不是 actor_id）
            start_ms=_now_ms(),
            text=response["reply"],
        )
        db.add(seg)
        db.flush()  # 拿 seg.id
        student_seg_id = seg.id

        # 5) 更新课堂状态——JSON 列必须整体重新赋值，就地 append ORM 感知不到！
        state = states[selected.id]
        if response["understood"]:
            known = list(state.known_concepts_json or [])
            for c in concepts_hit:
                if c not in known:
                    known.append(c)
            state.known_concepts_json = known
        elif response["misconception"]:
            state.misunderstood_concepts_json = list(state.misunderstood_concepts_json or []) + [
                response["misconception"]
            ]
        # 冷却的记忆写进 recent_memory_json（student_selector 读的就在这）
        state.recent_memory_json = list(state.recent_memory_json or []) + [
            {"ts": _now_ms(), "event": "responded", "reply": response["reply"]}
        ]

        # 6) 课堂事件：引用教师段+学生段作证据——「结论可追溯到课堂事件」的闭环
        db.add(
            ClassroomEvent(
                session_id=session.id,
                event_type="student_response",
                timestamp_ms=_now_ms(),
                actor_id=selected.id,
                content_json={
                    "reply": response["reply"],
                    "understood": response["understood"],
                    "misconception": response["misconception"],
                    "trigger": trigger,
                    "concepts": concepts_hit,
                },
                evidence_segment_ids_json=[teacher_seg.id, seg.id],
            )
        )

        student_out = StudentResponseOut(
            student_id=selected.id,
            student_name=selected.name,
            reply=response["reply"],
            understood=response["understood"],
            misconception=response["misconception"],
        )

    db.commit()
    return UtteranceOut(
        trigger=trigger,
        concepts=concepts_hit,
        teacher_segment_id=teacher_seg.id,
        student_response=student_out,
        student_segment_id=student_seg_id,
    )
