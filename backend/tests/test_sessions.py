# 试讲会话接口测试：状态机流转、409 冲突、事件记录与查询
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


def _make_course(client: TestClient) -> int:
    payload = {
        "title": "光的直线传播",
        "objectives": ["理解光沿直线传播"],
        "concepts": ["光的直线传播"],
        "lesson_steps": ["导入", "新授", "小结"],
        "students": [
            {"name": "小林", "knowledge_level": "intermediate"},
            {"name": "小安静", "knowledge_level": "beginner", "participation": "low"},
            {"name": "小追问", "knowledge_level": "beginner", "questioning": "high"},
        ],
    }
    return client.post("/api/courses", json=payload).json()["id"]


def _make_session(client: TestClient, course_id: int) -> int:
    resp = client.post("/api/sessions", json={"course_id": course_id})
    assert resp.status_code == 200
    return resp.json()["id"]


def test_create_session_initializes_states(client: TestClient) -> None:
    course_id = _make_course(client)

    resp = client.post("/api/sessions", json={"course_id": course_id})

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "not_started"
    assert body["started_at"] is None
    # 初始状态没有任何事件
    events = client.get(f"/api/sessions/{body['id']}/events").json()
    assert events == []


def test_create_session_404_for_missing_course(client: TestClient) -> None:
    resp = client.post("/api/sessions", json={"course_id": 999})

    assert resp.status_code == 404


def test_start_session_transitions_and_records_event(client: TestClient) -> None:
    session_id = _make_session(client, _make_course(client))

    resp = client.post(f"/api/sessions/{session_id}/start")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ongoing"
    assert body["started_at"] is not None

    events = client.get(f"/api/sessions/{session_id}/events").json()
    assert [e["event_type"] for e in events] == ["session_start"]


def test_double_start_rejected_409(client: TestClient) -> None:
    session_id = _make_session(client, _make_course(client))
    client.post(f"/api/sessions/{session_id}/start")

    resp = client.post(f"/api/sessions/{session_id}/start")

    assert resp.status_code == 409
    assert "not_started" in resp.json()["detail"] or "ongoing" in resp.json()["detail"]


def test_pause_and_resume_round_trip(client: TestClient) -> None:
    session_id = _make_session(client, _make_course(client))
    client.post(f"/api/sessions/{session_id}/start")

    paused = client.post(f"/api/sessions/{session_id}/pause").json()
    assert paused["status"] == "paused"

    resumed = client.post(f"/api/sessions/{session_id}/pause").json()
    assert resumed["status"] == "ongoing"


def test_pause_before_start_rejected_409(client: TestClient) -> None:
    # not_started 算出的意图是 "paused"，但状态机查表拒绝——双层防线生效
    session_id = _make_session(client, _make_course(client))

    resp = client.post(f"/api/sessions/{session_id}/pause")

    assert resp.status_code == 409


def test_end_session_goes_to_reporting(client: TestClient) -> None:
    session_id = _make_session(client, _make_course(client))
    client.post(f"/api/sessions/{session_id}/start")

    resp = client.post(f"/api/sessions/{session_id}/end")

    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "reporting"
    assert body["ended_at"] is not None

    events = client.get(f"/api/sessions/{session_id}/events").json()
    assert sorted(e["event_type"] for e in events) == ["session_end", "session_start"]


def test_end_before_start_rejected_409(client: TestClient) -> None:
    # not_started → reporting 不在合法流转表里
    session_id = _make_session(client, _make_course(client))

    resp = client.post(f"/api/sessions/{session_id}/end")

    assert resp.status_code == 409


def test_list_sessions_newest_first_with_course_title(client: TestClient) -> None:
    """会话列表：按 id 倒序（自增主键 = 创建顺序），带课程标题"""
    course_id = _make_course(client)
    first_id = _make_session(client, course_id)
    second_id = _make_session(client, course_id)

    resp = client.get("/api/sessions")

    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 2
    assert [s["id"] for s in body] == [second_id, first_id]  # 倒序：新的在前
    # course_title 由后端拼好——这是 SessionSummary 区别于 SessionOut 的唯一新字段
    # （之前漏写它，Pydantic 静默丢字段，接口照常 200——所以必须断言）
    assert body[0]["course_title"] == "光的直线传播"
    assert body[0]["status"] == "not_started"


def test_list_sessions_empty(client: TestClient) -> None:
    resp = client.get("/api/sessions")

    assert resp.status_code == 200
    assert resp.json() == []


def test_get_session_detail_and_404(client: TestClient) -> None:
    """单个会话详情：课堂页轮询状态用；查不到 404"""
    course_id = _make_course(client)
    session_id = _make_session(client, course_id)

    resp = client.get(f"/api/sessions/{session_id}")

    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] == session_id
    assert body["status"] == "not_started"

    missing = client.get("/api/sessions/999")
    assert missing.status_code == 404


def test_slide_change_records_event_when_ongoing(client: TestClient) -> None:
    """讲课中翻页 = 课堂事件（页码 + 毫秒时间戳），paused 同理"""
    course_id = _make_course(client)  # lesson_steps: 导入/新授/小结 → 共 3 页
    session_id = _make_session(client, course_id)
    client.post(f"/api/sessions/{session_id}/start")

    resp = client.put(f"/api/sessions/{session_id}/slide", json={"slide": 1})

    assert resp.status_code == 200
    assert resp.json()["current_slide"] == 1

    events = client.get(f"/api/sessions/{session_id}/events").json()
    slide_events = [e for e in events if e["event_type"] == "slide_change"]
    assert len(slide_events) == 1
    assert slide_events[0]["content"]["slide"] == 1


def test_slide_preview_before_start_records_nothing(client: TestClient) -> None:
    """备课预览翻页：只更新页码，不产生任何事件（时间线零噪音）"""
    course_id = _make_course(client)
    session_id = _make_session(client, course_id)

    resp = client.put(f"/api/sessions/{session_id}/slide", json={"slide": 2})

    assert resp.status_code == 200
    assert resp.json()["current_slide"] == 2
    assert client.get(f"/api/sessions/{session_id}/events").json() == []


def test_slide_out_of_range_422(client: TestClient) -> None:
    """页码越界 422；负数被 schema 的 ge=0 直接 422"""
    course_id = _make_course(client)
    session_id = _make_session(client, course_id)

    too_big = client.put(f"/api/sessions/{session_id}/slide", json={"slide": 3})
    assert too_big.status_code == 422
    assert "超出范围" in too_big.json()["detail"]

    negative = client.put(f"/api/sessions/{session_id}/slide", json={"slide": -1})
    assert negative.status_code == 422


def test_slide_uses_slides_when_no_steps(client: TestClient) -> None:
    """S3：上传了课件时页数上限 = 课件张数——没有教学步骤也能翻页

    用真实 multipart 上传 2 张课件（png 假字节），再验证 slide=1 可翻、slide=2 越界
    """
    import io

    course_id = client.post(
        "/api/courses",
        json={
            "title": "无步骤课程",
            "objectives": [],
            "concepts": [],
            "lesson_steps": [],  # 关键：教学步骤留空
            "students": [
                {"name": "小林", "knowledge_level": "intermediate"},
                {"name": "小安静", "knowledge_level": "beginner", "participation": "low"},
                {"name": "小追问", "knowledge_level": "beginner", "questioning": "high"},
            ],
        },
    ).json()["id"]

    png = b"\x89PNG\r\n\x1a\n" + b"0" * 50
    upload = client.post(
        f"/api/courses/{course_id}/slides",
        files=[
            ("files", ("a.png", io.BytesIO(png), "image/png")),
            ("files", ("b.png", io.BytesIO(png), "image/png")),
        ],
    )
    assert upload.status_code == 200

    session_id = _make_session(client, course_id)
    client.post(f"/api/sessions/{session_id}/start")

    ok = client.put(f"/api/sessions/{session_id}/slide", json={"slide": 1})
    assert ok.status_code == 200
    assert ok.json()["current_slide"] == 1

    too_big = client.put(f"/api/sessions/{session_id}/slide", json={"slide": 2})
    assert too_big.status_code == 422
    assert "超出范围" in too_big.json()["detail"]
