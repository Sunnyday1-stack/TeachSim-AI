# S4 教案上传 + AI 建议步骤测试。
# 关键技巧：monkeypatch 替换 app.api.courses 里的 chat_json——
# courses.py 是 `from app.services.llm_client import chat_json` 导入的，
# 名字已经落在了 courses 模块的命名空间里，所以要 patch courses.chat_json
# 而不是 llm_client.chat_json（后者 patch 了 courses 也看不见）。
# 测试全程不碰真网络、不花钱、不依赖 key
import io

import pytest
from docx import Document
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


@pytest.fixture()
def course_id(client: TestClient) -> int:
    """建一门课（无学生），返回 id"""
    resp = client.post(
        "/api/courses",
        json={
            "title": "光的直线传播",
            "subject": "物理",
            "grade": "初二",
            "duration_minutes": 10,
            "objectives": ["理解光沿直线传播"],
            "concepts": ["光的直线传播"],
            "lesson_steps": [],
            "students": [],
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["id"]


def _mock_llm(monkeypatch, payload=None, exc=None):
    """把 courses 模块里的 chat_json 换成假 LLM。
    exc 不为 None 时抛异常（模拟网络失败），否则返回 payload"""

    def fake_chat_json(system, user, **kwargs):
        # 顺带断言 prompt 里真的带了教案正文和课程目标（prompt 拼装质量检查）
        assert "教案全文" in user
        assert "光的直线传播" in user
        if exc is not None:
            raise exc
        return payload

    monkeypatch.setattr("app.api.courses.chat_json", fake_chat_json)


GOOD_PLAN = {"steps": ["导入：生活现象", "新授：直线传播", "小结"]}


# === POST /courses/{id}/lesson-plan ===

def test_plan_txt_success_and_not_saved(client, course_id, monkeypatch):
    """txt 教案 → 200 返回建议步骤；且不落库（AI 只建议，老师定稿后才存）"""
    _mock_llm(monkeypatch, GOOD_PLAN)
    resp = client.post(
        f"/api/courses/{course_id}/lesson-plan",
        files={"file": ("教案.txt", "本节课讲解光的直线传播，通过小孔成像实验引入。".encode("utf-8"), "text/plain")},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["steps"] == GOOD_PLAN["steps"]
    # S4 联调反馈：教案原文也要返回——老师要对照原文检查 AI 分析得对不对
    assert "光的直线传播" in data["text"]
    assert "小孔成像" in data["text"]

    # 关键断言：课程详情里 lesson_steps 还是空的——建议步骤没有悄悄写进库
    detail = client.get(f"/api/courses/{course_id}").json()
    assert detail["lesson_steps"] == []


def test_plan_docx_success(client, course_id, monkeypatch):
    """docx 教案：用 python-docx 现场造一个真 docx，覆盖 _extract_plan_text 的 docx 分支"""
    _mock_llm(monkeypatch, GOOD_PLAN)
    buf = io.BytesIO()
    doc = Document()
    doc.add_paragraph("一、教学目标：理解光沿直线传播")
    doc.add_paragraph("")  # 空段落要被过滤掉
    doc.add_paragraph("二、通过小孔成像实验引入新课")
    doc.save(buf)
    buf.seek(0)
    resp = client.post(
        f"/api/courses/{course_id}/lesson-plan",
        files={"file": ("教案.docx", buf.read(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert resp.status_code == 200, resp.text
    assert len(resp.json()["steps"]) == 3


def test_plan_rejects_bad_ext(client, course_id, monkeypatch):
    """白名单外的扩展名（.pdf）→ 422，且 LLM 根本不该被调用"""
    _mock_llm(monkeypatch, GOOD_PLAN)

    def explode(*args, **kwargs):
        raise AssertionError("格式不合格时不应调用 LLM（省钱的闸要在 LLM 之前）")

    monkeypatch.setattr("app.api.courses.chat_json", explode)
    resp = client.post(
        f"/api/courses/{course_id}/lesson-plan",
        files={"file": ("教案.pdf", b"%PDF-1.4 fake", "application/pdf")},
    )
    assert resp.status_code == 422
    assert "txt/md/docx" in resp.json()["detail"]


def test_plan_rejects_tiny_content(client, course_id, monkeypatch):
    """正文不足 10 字 → 422（喂给 LLM 之前先拦住）"""
    _mock_llm(monkeypatch, GOOD_PLAN)
    resp = client.post(
        f"/api/courses/{course_id}/lesson-plan",
        files={"file": ("教案.txt", "太短".encode("utf-8"), "text/plain")},
    )
    assert resp.status_code == 422
    assert "太少" in resp.json()["detail"]


def test_plan_llm_bad_format_returns_502(client, course_id, monkeypatch):
    """LLM 返回的 JSON 缺 steps 字段 → 502（不信任模型输出，手动校验）"""
    _mock_llm(monkeypatch, {"foo": "bar"})  # json_object 只保证是 JSON，不保证字段对
    resp = client.post(
        f"/api/courses/{course_id}/lesson-plan",
        files={"file": ("教案.txt", "本节课讲解光的直线传播，通过小孔成像实验引入。".encode("utf-8"), "text/plain")},
    )
    assert resp.status_code == 502
    assert "格式异常" in resp.json()["detail"]


def test_plan_llm_error_returns_502(client, course_id, monkeypatch):
    """LLM 网络失败抛 LLMError → 接口统一转 502，不裸奔 NameError/连接错误"""
    from app.services.llm_client import LLMError

    _mock_llm(monkeypatch, exc=LLMError("网络超时"))
    resp = client.post(
        f"/api/courses/{course_id}/lesson-plan",
        files={"file": ("教案.txt", "本节课讲解光的直线传播，通过小孔成像实验引入。".encode("utf-8"), "text/plain")},
    )
    assert resp.status_code == 502
    assert "AI 分析失败" in resp.json()["detail"]


# === PUT /courses/{id}/lesson-steps ===

def test_save_lesson_steps(client, course_id):
    """老师确认后的保存：PUT 之后课程详情里步骤已更新"""
    resp = client.put(
        f"/api/courses/{course_id}/lesson-steps",
        json={"lesson_steps": ["导入：小孔成像", "新授", "小结"]},
    )
    assert resp.status_code == 200, resp.text
    detail = client.get(f"/api/courses/{course_id}").json()
    assert detail["lesson_steps"] == ["导入：小孔成像", "新授", "小结"]


def test_save_lesson_steps_rejects_empty(client, course_id):
    """空步骤列表 → 422（schema 的 min_length=1 拦的，接口代码一行没写）"""
    resp = client.put(f"/api/courses/{course_id}/lesson-steps", json={"lesson_steps": []})
    assert resp.status_code == 422


def test_save_lesson_steps_rejects_over_12(client, course_id):
    """超过 12 步 → 422（课堂页步骤卡翻不完）"""
    resp = client.put(
        f"/api/courses/{course_id}/lesson-steps",
        json={"lesson_steps": [f"步骤{i}" for i in range(13)]},
    )
    assert resp.status_code == 422


def test_save_lesson_steps_404(client):
    """课程不存在 → 404（永远不返回 null 让前端猜）"""
    resp = client.put("/api/courses/999/lesson-steps", json={"lesson_steps": ["导入"]})
    assert resp.status_code == 404
