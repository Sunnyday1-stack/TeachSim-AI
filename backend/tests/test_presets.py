# 学生预设库接口测试（S5 学生智能体）
# 重点覆盖：存/取/删 + persona_prompt 往返不丢 + 校验边界
# 注意：种子预设（6 个）是 init_db 对真实 teachsim.db 播种的；测试内存库是空的，
# 这里测的是接口本身的行为，不依赖种子数据存在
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


def _preset_payload(**overrides) -> dict:
    payload = {
        "name": "小实验家",
        "knowledge_level": "advanced",
        "participation": "high",
        "questioning": "high",
        "personality_tags": ["curious"],
        "persona_prompt": "你特别喜欢动手做实验，回答前先想想生活里怎么验证。",
    }
    payload.update(overrides)
    return payload


def test_create_and_list_preset_roundtrip(client: TestClient) -> None:
    """存为预设 → 列表里能拿到，persona_prompt 与各属性原样往返"""
    resp = client.post("/api/student-presets", json=_preset_payload())
    assert resp.status_code == 200
    created = resp.json()
    assert created["id"] > 0
    assert created["persona_prompt"].startswith("你特别喜欢动手做实验")

    body = client.get("/api/student-presets").json()
    assert len(body) == 1
    assert body[0]["name"] == "小实验家"
    assert body[0]["knowledge_level"] == "advanced"
    assert body[0]["personality_tags"] == ["curious"]


def test_list_presets_newest_first(client: TestClient) -> None:
    """预设列表新的在前（和课程列表一致的心智）"""
    first = client.post("/api/student-presets", json=_preset_payload(name="先存的")).json()
    second = client.post("/api/student-presets", json=_preset_payload(name="后存的")).json()

    body = client.get("/api/student-presets").json()
    assert [p["id"] for p in body] == [second["id"], first["id"]]


def test_delete_preset(client: TestClient) -> None:
    """删除预设返回 204，列表随即为空；删除不存在的返回 404"""
    preset_id = client.post("/api/student-presets", json=_preset_payload()).json()["id"]

    resp = client.delete(f"/api/student-presets/{preset_id}")
    assert resp.status_code == 204
    assert client.get("/api/student-presets").json() == []

    assert client.delete(f"/api/student-presets/{preset_id}").status_code == 404


def test_persona_prompt_validation(client: TestClient) -> None:
    """校验边界：超过 1000 字 / 非法档位 都该被面单挡下（422）"""
    too_long = client.post(
        "/api/student-presets", json=_preset_payload(persona_prompt="长" * 1001)
    )
    assert too_long.status_code == 422

    bad_level = client.post(
        "/api/student-presets", json=_preset_payload(knowledge_level="expert")
    )
    assert bad_level.status_code == 422


def test_course_student_persona_prompt_roundtrip(client: TestClient) -> None:
    """学生配置里写的人设：建课时随学生一起存下，课程详情里原样返回"""
    payload = {
        "title": "光的直线传播",
        "subject": "物理",
        "grade": "初二",
        "lesson_steps": ["导入", "新授", "小结"],
        "students": [
            {
                "name": "小林",
                "knowledge_level": "intermediate",
                "participation": "high",
                "questioning": "low",
                "personality_tags": ["curious"],
                "persona_prompt": "你爱追问为什么，说话简短。",
            }
        ],
    }
    course_id = client.post("/api/courses", json=payload).json()["id"]

    detail = client.get(f"/api/courses/{course_id}").json()
    assert detail["students"][0]["persona_prompt"] == "你爱追问为什么，说话简短。"
