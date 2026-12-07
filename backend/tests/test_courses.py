# 课程接口测试。核心技巧：用 dependency_overrides 把 get_db 替换成内存库，
# 接口代码零改动、不污染磁盘上的 teachsim.db
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.main import app


@pytest.fixture()
def client():
    # StaticPool：整个测试共享同一条内存连接。
    # 不加的话每个请求各自连一个全新的空内存库，接口之间数据互相看不见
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

    # 依赖注入的价值时刻：正式 get_db 被替换成测试版，路由代码毫不知情
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def _course_payload() -> dict:
    """一份符合 CourseCreate 的完整请求体（3 名学生）"""
    return {
        "title": "光的直线传播",
        "subject": "物理",
        "grade": "初二",
        "duration_minutes": 10,
        "objectives": ["理解光沿直线传播"],
        "concepts": ["光的直线传播"],
        "lesson_steps": ["导入", "新授", "小结"],
        "students": [
            {
                "name": "小林",
                "knowledge_level": "intermediate",
                "participation": "high",
                "questioning": "low",
                "personality_tags": ["curious"],
            },
            {
                "name": "小安静",
                "knowledge_level": "beginner",
                "participation": "low",
                "questioning": "low",
                "personality_tags": ["shy"],
            },
            {
                "name": "小追问",
                "knowledge_level": "beginner",
                "participation": "medium",
                "questioning": "high",
                "personality_tags": ["curious"],
            },
        ],
    }


def test_create_course_with_students(client: TestClient) -> None:
    resp = client.post("/api/courses", json=_course_payload())

    assert resp.status_code == 200
    body = resp.json()
    assert body["id"] > 0
    assert body["objectives"] == ["理解光沿直线传播"]  # 存储名 _json 没有泄露到接口
    assert len(body["students"]) == 3
    assert body["students"][0]["course_id"] == body["id"]


def test_create_course_rejects_bad_knowledge_level(client: TestClient) -> None:
    payload = _course_payload()
    payload["students"][0]["knowledge_level"] = "顶级"  # 不在 Literal 白名单里

    resp = client.post("/api/courses", json=payload)

    assert resp.status_code == 422


def test_get_course_404(client: TestClient) -> None:
    resp = client.get("/api/courses/999")

    assert resp.status_code == 404


def test_update_course(client: TestClient) -> None:
    course_id = client.post("/api/courses", json=_course_payload()).json()["id"]

    resp = client.put(
        f"/api/courses/{course_id}",
        json={
            "title": "光的直线传播（修订）",
            "objectives": ["目标A"],
            "concepts": ["概念A"],
            "lesson_steps": ["步骤A"],
        },
    )

    assert resp.status_code == 200
    body = resp.json()
    assert body["title"] == "光的直线传播（修订）"
    assert body["students"][0]["name"] == "小林"  # 课程修订不影响学生名单


def test_replace_students_rejects_2_students(client: TestClient) -> None:
    course_id = client.post("/api/courses", json=_course_payload()).json()["id"]
    only_two = _course_payload()["students"][:2]

    resp = client.put(f"/api/courses/{course_id}/students", json=only_two)

    assert resp.status_code == 422


def test_replace_students_replaces_whole_list(client: TestClient) -> None:
    course_id = client.post("/api/courses", json=_course_payload()).json()["id"]
    new_students = [
        {
            "name": "新甲",
            "knowledge_level": "advanced",
            "participation": "high",
            "questioning": "medium",
            "personality_tags": [],
        },
        {
            "name": "新乙",
            "knowledge_level": "beginner",
            "participation": "low",
            "questioning": "low",
            "personality_tags": ["shy"],
        },
        {
            "name": "新丙",
            "knowledge_level": "intermediate",
            "participation": "medium",
            "questioning": "high",
            "personality_tags": [],
        },
    ]

    resp = client.put(f"/api/courses/{course_id}/students", json=new_students)

    assert resp.status_code == 200
    names = [s["name"] for s in resp.json()["students"]]
    assert names == ["新甲", "新乙", "新丙"]  # 旧名单（小林们）已被整批替换


def test_list_courses_returns_summary_newest_first(client: TestClient) -> None:
    """课程列表：轻量面单 + 最新创建在前"""
    first_id = client.post("/api/courses", json=_course_payload()).json()["id"]
    second_payload = _course_payload()
    second_payload["title"] = "第二门课"
    second_payload["students"] = []  # 空名单课程也允许（先建课后配学生）
    second_id = client.post("/api/courses", json=second_payload).json()["id"]

    resp = client.get("/api/courses")

    assert resp.status_code == 200
    body = resp.json()
    assert len(body) == 2
    assert [c["id"] for c in body] == [second_id, first_id]  # 倒序：新的在前

    newest = body[0]
    assert newest["student_count"] == 0  # 摘要里的人数来自学生表，不是猜的
    assert newest["title"] == "第二门课"
    # 摘要面单不该泄露完整详情字段（存/传分离的契约检查）
    assert "students" not in newest
    assert "objectives" not in newest

    oldest = body[1]
    assert oldest["student_count"] == 3  # _course_payload 带了 3 名学生


def test_list_courses_empty(client: TestClient) -> None:
    """空库时课程列表返回空数组，而不是 404——列表查无数据是正常态"""
    resp = client.get("/api/courses")

    assert resp.status_code == 200
    assert resp.json() == []
