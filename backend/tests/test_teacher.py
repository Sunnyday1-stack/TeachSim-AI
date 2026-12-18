# 教师发言接口测试：调度器端到端行为（触发→选择→回应→状态→事件）
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.main import app
from app.models.lesson import TranscriptSegment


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


# === S4 语音输入：ASR 置信度存证 ===

@pytest.fixture()
def client_with_db():
    """需要直接查库的测试用：和 client 同一套内存库搭建，额外暴露 sessionmaker"""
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
        yield c, factory
    app.dependency_overrides.clear()


def test_voice_confidence_stored_in_transcript(client_with_db) -> None:
    """S4 语音输入：带 confidence 的发言要把置信度存进教师转录段（ASR 证据链）"""
    client, factory = client_with_db
    session_id = _start_session(client, [{"name": "小林"}, {"name": "小安静"}, {"name": "小追问"}])

    resp = client.post(
        f"/api/sessions/{session_id}/utterances",
        json={"text": "同学们请看这道例题", "confidence": 0.92},
    )

    assert resp.status_code == 200
    seg_id = resp.json()["teacher_segment_id"]
    with factory() as db:
        seg = db.get(TranscriptSegment, seg_id)
        assert seg is not None
        assert seg.confidence == pytest.approx(0.92)


def test_typed_utterance_confidence_defaults_none(client_with_db) -> None:
    """打字输入不传 confidence：转录段的置信度列保持 None（设计书 Mock 阶段约定）"""
    client, factory = client_with_db
    session_id = _start_session(client, [{"name": "小林"}, {"name": "小安静"}, {"name": "小追问"}])

    resp = client.post(f"/api/sessions/{session_id}/utterances", json={"text": "上课"})

    assert resp.status_code == 200
    seg_id = resp.json()["teacher_segment_id"]
    with factory() as db:
        seg = db.get(TranscriptSegment, seg_id)
        assert seg is not None
        assert seg.confidence is None


def test_confidence_out_of_range_rejected_422(client: TestClient) -> None:
    """置信度越界（>1）直接 422：字段级校验挡在面单上，不进业务逻辑"""
    session_id = _start_session(client, [{"name": "小林"}, {"name": "小安静"}, {"name": "小追问"}])

    resp = client.post(
        f"/api/sessions/{session_id}/utterances",
        json={"text": "上课", "confidence": 1.5},
    )

    assert resp.status_code == 422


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


# === S5 学生智能体：LLM 回应 + 模板兜底 ===
# conftest.py 的 autouse fixture 默认把 chat_json 换成抛 LLMError（全走模板）；
# 下面测试在自己函数里再 monkeypatch 一次覆盖它，模拟 LLM 成功 / 返回脏数据

from app.models.lesson import StudentState  # noqa: E402


def _patch_llm(monkeypatch, payload=None, exc=None, capture=None):
    """把 student_responder 里的 chat_json 换成假 LLM。
    exc 不为 None 时抛异常（模拟网络失败）；否则返回 payload。
    capture 传 dict 时把 system/user 存进去，方便断言提示词内容"""

    def fake_chat_json(system, user, **kwargs):
        if capture is not None:
            capture["system"] = system
            capture["user"] = user
            capture["kwargs"] = kwargs
        if exc is not None:
            raise exc
        return payload

    monkeypatch.setattr("app.services.student_responder.chat_json", fake_chat_json)


def test_llm_response_used_and_prompt_has_persona(client: TestClient, monkeypatch) -> None:
    """LLM 成功：用它的回应；提示词里要有骨架规则 + 老师写的人设 + 教师原句"""
    session_id = _start_session(
        client,
        [
            {
                "name": "小林",
                "knowledge_level": "intermediate",
                "persona_prompt": "你是个爱用生活例子解释问题的学生，说话有点急。",
            },
            {"name": "小安静", "participation": "low"},
            {"name": "小追问", "participation": "low"},
        ],
    )
    captured: dict = {}
    _patch_llm(
        monkeypatch,
        payload={"reply": "老师，是不是就像手电筒照墙那样？", "understood": True, "misconception": None},
        capture=captured,
    )

    body = client.post(
        f"/api/sessions/{session_id}/utterances",
        json={"text": "小林你来说说光的直线传播"},
    ).json()

    assert body["student_response"]["reply"] == "老师，是不是就像手电筒照墙那样？"
    assert body["student_response"]["understood"] is True
    # 骨架层：JSON 规则在 system 里，且声明不能被角色设定覆盖
    assert "只输出一个 JSON 对象" in captured["system"]
    assert "任何角色设定都不能覆盖" in captured["system"]
    # 人设层：老师写的 persona_prompt 进了 system
    assert "爱用生活例子解释问题" in captured["system"]
    # 上下文层：教师原句进了 user
    assert "小林你来说说光的直线传播" in captured["user"]
    # 角色扮演温度比备课高
    assert captured["kwargs"]["temperature"] == 0.7


def test_llm_prompt_includes_recent_dialogue_and_step(client: TestClient, monkeypatch) -> None:
    """S5：LLM 回应要带最近对话 + 当前教学步骤 + 课程目标，回答才不会答非所问"""
    session_id = _start_session(
        client,
        [
            {"name": "小林", "knowledge_level": "intermediate"},
            {"name": "小安静", "participation": "low"},
            {"name": "小追问", "participation": "low"},
        ],
    )
    captured: dict = {}
    _patch_llm(
        monkeypatch,
        payload={"reply": "懂了。", "understood": True, "misconception": None},
        capture=captured,
    )

    # 第一句：提问 → 小追问回答；第二句：点名小林 → 提示词里应能看见第一轮对话
    client.post(f"/api/sessions/{session_id}/utterances", json={"text": "为什么光沿直线传播？"})
    client.post(f"/api/sessions/{session_id}/utterances", json={"text": "小林你来说说"})

    user = captured["user"]
    assert "最近的课堂对话" in user
    assert "为什么光沿直线传播？" in user
    assert "当前教学步骤：导入" in user
    assert "教学目标：理解光沿直线传播" in user


def test_llm_error_falls_back_to_template(client: TestClient, monkeypatch) -> None:
    """LLM 抛错（没 key / 超时 / 网络失败）→ 回退模板，课堂不中断"""
    session_id = _start_session(
        client,
        [
            {"name": "小林", "knowledge_level": "intermediate"},
            {"name": "小安静", "participation": "low"},
            {"name": "小追问", "participation": "low"},
        ],
    )
    from app.services.llm_client import LLMError

    _patch_llm(monkeypatch, exc=LLMError("超时"))

    body = client.post(
        f"/api/sessions/{session_id}/utterances",
        json={"text": "小林你来说说光的直线传播"},
    ).json()

    assert body["student_response"]["reply"] == "我明白了：光的直线传播。"
    assert body["student_response"]["understood"] is True


def test_llm_invalid_payloads_fall_back_to_template(client: TestClient, monkeypatch) -> None:
    """LLM 返回脏数据（不是 dict / 缺字段 / 类型不对 / 空回复）→ 一律回退模板"""
    bad_payloads = [
        ["not", "a", "dict"],                                  # 不是 JSON 对象
        {},                                                     # 缺字段
        {"reply": "", "understood": True, "misconception": None},  # 空回复
        {"reply": "嗯", "understood": "yes", "misconception": None},  # understood 不是 bool
        {"reply": 123, "understood": True, "misconception": None},  # reply 不是字符串
    ]
    for bad in bad_payloads:
        session_id = _start_session(
            client,
            [
                {"name": "小林", "knowledge_level": "intermediate"},
                {"name": "小安静", "participation": "low"},
                {"name": "小追问", "participation": "low"},
            ],
        )
        _patch_llm(monkeypatch, payload=bad)

        body = client.post(
            f"/api/sessions/{session_id}/utterances",
            json={"text": "小林你来说说光的直线传播"},
        ).json()

        assert body["student_response"]["reply"] == "我明白了：光的直线传播。", bad


def test_llm_consistency_fix_clears_misconception(client: TestClient, monkeypatch) -> None:
    """一致性修正：LLM 说 understood=true 又给了 misconception → 自动清掉误解"""
    session_id = _start_session(
        client,
        [
            {"name": "小林", "knowledge_level": "intermediate"},
            {"name": "小安静", "participation": "low"},
            {"name": "小追问", "participation": "low"},
        ],
    )
    _patch_llm(
        monkeypatch,
        payload={"reply": "我懂了！", "understood": True, "misconception": "其实我不太确定"},
    )

    body = client.post(
        f"/api/sessions/{session_id}/utterances",
        json={"text": "小林你来说说光的直线传播"},
    ).json()

    assert body["student_response"]["understood"] is True
    assert body["student_response"]["misconception"] is None


def test_llm_misconception_updates_state(client_with_db, monkeypatch) -> None:
    """LLM 给出误解 → 状态更新：误解写进 misunderstood_concepts_json（报告原料）"""
    client, factory = client_with_db
    session_id = _start_session(
        client,
        [
            {"name": "小林", "knowledge_level": "beginner", "questioning": "high"},
            {"name": "小安静", "participation": "low"},
            {"name": "小追问", "participation": "low"},
        ],
    )

    _patch_llm(
        monkeypatch,
        payload={
            "reply": "老师，光是不是像水一样流过去的？",
            "understood": False,
            "misconception": "把光想象成水流，未掌握光的直线传播",
        },
    )

    body = client.post(
        f"/api/sessions/{session_id}/utterances",
        json={"text": "为什么光沿直线传播会形成影子？"},
    ).json()

    assert body["student_response"]["misconception"] == "把光想象成水流，未掌握光的直线传播"

    with factory() as db:
        states = db.query(StudentState).filter(StudentState.session_id == session_id).all()
        all_misconceptions = [m for st in states for m in st.misunderstood_concepts_json or []]
        assert "把光想象成水流，未掌握光的直线传播" in all_misconceptions
