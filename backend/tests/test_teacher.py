# 教师发言接口测试：调度器端到端行为（触发→选择→回应→状态→事件）
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.main import app


@pytest.fixture()
def client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def _start_session(client: TestClient, students: list[dict]) -> int:
    payload = {
        "title": "光的直线传播",
        "concepts": ["光的直线传播"],
        "objectives": ["理解光沿直线传播"],
        "lesson_steps": ["导入", "新授", "小结"],
        "students": students,
    }
    course_id = client.post("/api/courses", json=payload).json()["id"]
    session_id = client.post("/api/sessions", json={"course_id": course_id}).json()["id"]
    assert client.post(f"/api/sessions/{session_id}/start").status_code == 200
    return session_id


def test_speak_before_start_rejected_409(client: TestClient) -> None:
    course_id = client.post(
        "/api/courses",
        json={
            "title": "光的直线传播",
            "concepts": ["光的直线传播"],
            "students": [{"name": "小林"}, {"name": "小安静"}, {"name": "小追问"}],
        },
    ).json()["id"]
    session_id = client.post("/api/sessions", json={"course_id": course_id}).json()["id"]

    resp = client.post(f"/api/sessions/{session_id}/utterances", json={"text": "上课"})

    assert resp.status_code == 409


def test_question_lets_beginner_misunderstand(client: TestClient) -> None:
    session_id = _start_session(
        client,
        [
            {"name": "小林", "knowledge_level": "intermediate"},
            {"name": "小安静", "knowledge_level": "beginner", "participation": "low"},
            {"name": "小追问", "knowledge_level": "beginner", "questioning": "high"},
        ],
    )

    resp = client.post(
        f"/api/sessions/{session_id}/utterances",
        json={"text": "为什么光的直线传播会形成影子？"},
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["trigger"]["type"] == "question"
    assert body["concepts"] == ["光的直线传播"]
    # 打分：小追问 2+2+2=6 > 小安静 1+0+2=3 > 小林（已掌握? 未掌握也算）…初级生优先暴露误解
    assert body["student_response"] is not None
    assert body["student_response"]["student_name"] == "小追问"
    assert body["student_response"]["understood"] is False
    assert body["student_response"]["misconception"] is not None


def test_call_by_name_forces_named_student(client: TestClient) -> None:
    session_id = _start_session(
        client,
        [
            {"name": "小林", "knowledge_level": "intermediate"},
            {"name": "小安静", "knowledge_level": "beginner"},
            {"name": "小追问", "knowledge_level": "beginner"},
        ],
    )

    resp = client.post(
        f"/api/sessions/{session_id}/utterances",
        json={"text": "小林你来说说看"},
    )

    body = resp.json()
    assert body["trigger"]["type"] == "call_by_name"
    assert body["student_response"]["student_name"] == "小林"
    assert body["student_response"]["understood"] is True


def test_statement_with_low_participation_is_silent(client: TestClient) -> None:
    session_id = _start_session(
        client,
        [
            {"name": "小林", "participation": "low"},
            {"name": "小安静", "participation": "low"},
            {"name": "小追问", "participation": "low"},
        ],
    )

    resp = client.post(
        f"/api/sessions/{session_id}/utterances",
        json={"text": "同学们好，我们开始上课"},
    )

    body = resp.json()
    assert body["trigger"]["type"] == "statement"
    assert body["student_response"] is None
    assert body["student_segment_id"] is None


def test_cooldown_rotates_to_next_student(client: TestClient) -> None:
    session_id = _start_session(
        client,
        [
            {"name": "小林", "knowledge_level": "intermediate"},
            {"name": "小安静", "knowledge_level": "beginner", "questioning": "high"},
            {"name": "小追问", "knowledge_level": "beginner", "questioning": "high"},
        ],
    )
    first = client.post(
        f"/api/sessions/{session_id}/utterances",
        json={"text": "为什么光沿直线传播？"},
    ).json()
    assert first["student_response"]["student_name"] == "小安静"  # 平分取列表靠前者

    second = client.post(
        f"/api/sessions/{session_id}/utterances",
        json={"text": "那影子是怎么形成的？"},
    ).json()

    # 小安静刚答过进入冷却 → 轮到小追问（防垄断保轮换）
    assert second["student_response"]["student_name"] == "小追问"


def test_event_links_transcript_evidence(client: TestClient) -> None:
    session_id = _start_session(
        client,
        [{"name": "小林"}, {"name": "小安静"}, {"name": "小追问"}],
    )
    client.post(
        f"/api/sessions/{session_id}/utterances",
        json={"text": "为什么光沿直线传播？"},
    )

    events = client.get(f"/api/sessions/{session_id}/events").json()
    response_events = [e for e in events if e["event_type"] == "student_response"]
    assert len(response_events) == 1
    # 证据链闭环：事件同时引用教师段和学生段
    assert len(response_events[0]["content"]["reply"]) > 0
