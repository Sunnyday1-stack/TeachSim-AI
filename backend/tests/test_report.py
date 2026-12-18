# 报告接口测试：生成流程、状态校验、数字正确性、确定性（可复现承诺）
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


_DEFAULT_STUDENTS = [
    {"name": "小林", "knowledge_level": "intermediate"},
    {"name": "小安静", "knowledge_level": "beginner", "participation": "low"},
    {"name": "小追问", "knowledge_level": "beginner", "questioning": "high"},
]


def _make_course(client: TestClient, students: list[dict] | None = None) -> int:
    payload = {
        "title": "光的直线传播",
        "concepts": ["光的直线传播"],
        "objectives": ["理解光沿直线传播"],
        "lesson_steps": ["导入", "新授", "小结"],
        "students": students if students is not None else _DEFAULT_STUDENTS,
    }
    return client.post("/api/courses", json=payload).json()["id"]


def _start_session(client: TestClient, course_id: int) -> int:
    session_id = client.post("/api/sessions", json={"course_id": course_id}).json()["id"]
    assert client.post(f"/api/sessions/{session_id}/start").status_code == 200
    return session_id


def _run_standard_lesson(client: TestClient, session_id: int) -> None:
    """标准课堂脚本：一次提问（初级生暴露误解）+ 一次点名（中级生理解）+ 下课"""
    client.post(
        f"/api/sessions/{session_id}/utterances",
        json={"text": "为什么光的直线传播会形成影子？"},
    )
    client.post(
        f"/api/sessions/{session_id}/utterances",
        json={"text": "小林你来说说看"},
    )
    assert client.post(f"/api/sessions/{session_id}/end").status_code == 200


def test_report_flow_and_numbers(client: TestClient) -> None:
    """完整流程：上课 → 发言 → 下课 → 生成报告 → 数字逐项核对"""
    session_id = _start_session(client, _make_course(client))
    _run_standard_lesson(client, session_id)

    resp = client.post(f"/api/sessions/{session_id}/report")

    assert resp.status_code == 200
    body = resp.json()

    # 摘要数字：教师 2 句 = 1 提问 + 1 点名；学生回应 2 次（小追问误解 + 小林理解）
    summary = body["summary"]
    assert summary["teacher_utterances"] == 2
    assert summary["questions"] == 1
    assert summary["roll_calls"] == 1
    assert summary["student_responses"] == 2
    assert summary["misconceptions"] == 1
    assert summary["participants"] == 2  # 小追问 + 小林（小安静全程沉默）
    assert summary["students_total"] == 3

    # 覆盖矩阵：概念被提及、有人误解（误解句含概念原文 → 子串判定）、无人掌握
    coverage = body["coverage"]
    assert len(coverage) == 1
    item = coverage[0]
    assert item["concept"] == "光的直线传播"
    assert item["mentioned"] is True
    assert item["misunderstood"] is True
    assert item["mastered"] is False  # 小林点名时话术不含概念 → known 没积累

    # 状态已到 completed；重复生成 → 409（completed 是终态）
    assert client.get(f"/api/sessions/{session_id}").json()["status"] == "completed"
    assert client.post(f"/api/sessions/{session_id}/report").status_code == 409

    # GET 取回的是同一份报告
    fetched = client.get(f"/api/sessions/{session_id}/report").json()
    assert fetched["summary"] == body["summary"]
    assert fetched["strengths"] == body["strengths"]
    assert fetched["improvements"] == body["improvements"]


def test_report_rejected_when_not_reporting_409(client: TestClient) -> None:
    """没下课就生成报告 → 状态机拒绝（先校验后写入）"""
    session_id = _start_session(client, _make_course(client))

    resp = client.post(f"/api/sessions/{session_id}/report")

    assert resp.status_code == 409


def test_report_404_for_missing_session(client: TestClient) -> None:
    resp = client.post("/api/sessions/999/report")

    assert resp.status_code == 404


def test_get_report_404_when_not_generated(client: TestClient) -> None:
    """GET 是纯读取：没生成过返回 404，绝不顺手生成（GET 无副作用语义）"""
    session_id = _start_session(client, _make_course(client))

    resp = client.get(f"/api/sessions/{session_id}/report")

    assert resp.status_code == 404


def test_report_is_deterministic(client: TestClient) -> None:
    """可复现承诺：同课程开两次会话、说同样的话 → 报告逐字段一致"""
    course_id = _make_course(client)
    s1 = _start_session(client, course_id)
    s2 = _start_session(client, course_id)
    _run_standard_lesson(client, s1)
    _run_standard_lesson(client, s2)

    r1 = client.post(f"/api/sessions/{s1}/report").json()
    r2 = client.post(f"/api/sessions/{s2}/report").json()

    assert r1["summary"] == r2["summary"]
    assert r1["strengths"] == r2["strengths"]
    assert r1["improvements"] == r2["improvements"]
    assert r1["coverage"] == r2["coverage"]


def test_report_includes_student_details_and_timeline(client: TestClient) -> None:
    """S5 课堂回顾增强：每位学生明细 + 课堂流程时间线（可复现老师思路）"""
    session_id = _start_session(client, _make_course(client))
    _run_standard_lesson(client, session_id)

    body = client.post(f"/api/sessions/{session_id}/report").json()

    # 每位学生都有明细：档案 + 回应统计 + 概念状态
    students = body["students"]
    assert len(students) == 3
    by_name = {s["name"]: s for s in students}
    assert by_name["小林"]["answered"] == 1
    assert by_name["小林"]["understood"] == 1
    assert by_name["小林"]["knowledge_level"] == "intermediate"
    assert by_name["小追问"]["misunderstood"] == 1
    assert by_name["小安静"]["answered"] == 0
    assert len(by_name["小追问"]["responses"]) == 1
    assert by_name["小追问"]["responses"][0]["misconception"] is not None

    # 课堂流程时间线：教师发言 + 学生回应按时间顺序，含触发类型与命中知识点
    timeline = body["timeline"]
    kinds = [item["kind"] for item in timeline]
    assert kinds.count("teacher") == 2
    assert kinds.count("student") == 2
    teacher_items = [item for item in timeline if item["kind"] == "teacher"]
    assert teacher_items[0]["text"] == "为什么光的直线传播会形成影子？"
    assert teacher_items[0]["trigger"] == "question"
    assert teacher_items[0]["concepts"] == ["光的直线传播"]
    student_items = [item for item in timeline if item["kind"] == "student"]
    assert student_items[0]["student_name"] == "小追问"
    assert student_items[0]["understood"] is False

    # GET 持久化回读一致（新字段也落库了）
    fetched = client.get(f"/api/sessions/{session_id}/report").json()
    assert fetched["students"] == students
    assert fetched["timeline"] == timeline
