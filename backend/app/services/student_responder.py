# 学生回应生成（S5：LLM 智能体 + 模板兜底）
# 设计书 5.2 约束：调度（触发检测 / 学生选择）永远是规则引擎；
# 只有「回应怎么生成」这一环升级为 LLM——任何失败（没配 key / 超时 / 网络 /
# JSON 非法 / 字段校验不过）一律回退模板，课堂永远能继续，不配 key 的环境自动全走模板
from app.services.llm_client import LLMError, chat_json
from app.services.prompts import build_student_response_prompt

MAX_REPLY_LEN = 120        # 气泡承受上限：超了截断（prompt 里要求 60 字以内）
LLM_TIMEOUT_SECONDS = 8.0  # 课堂互动等不了太久：超时即回退模板
LLM_TEMPERATURE = 0.7      # 角色扮演要活一点，比备课（0.3）高


def generate_response_template(student, concepts_hit, is_question: bool) -> dict:
    """模板规则版回应（确定性、可复现）——也是 LLM 失败时的兜底

    误解建模：初级生凭直觉臆造机制（说错关键点），中级生正确复述，高级生理解+追问
    返回 {"reply": str, "understood": bool, "misconception": str | None}
    """
    concept = concepts_hit[0] if concepts_hit else None

    # 初级生 + 被提问 + 涉及概念 → 误解回应（报告页「误解事件」的原料）
    if is_question and concept and student.knowledge_level == "beginner":
        return {
            "reply": f"老师，{concept}……是不是靠吸力传过去的？我说不太清楚。",
            "understood": False,
            "misconception": f"凭生活直觉臆造「吸力」机制，未掌握{concept}的正解",
        }

    # 高级生 → 理解 + 追问（把问题递回来，制造新的教学机会）
    if student.knowledge_level == "advanced":
        tail = f"那{concept}在水里也成立吗？" if concept else "那反过来成立吗？"
        base = f"我明白了：{concept}。" if concept else "我听懂了。"
        return {"reply": base + tail, "understood": True, "misconception": None}

    # 中级生 → 正确复述
    if student.knowledge_level == "intermediate":
        return {"reply": f"我明白了：{concept}。" if concept else "我听懂了。", "understood": True, "misconception": None}

    # 其余（初级生但没涉及概念）→ 跟不上
    return {"reply": "老师，我有点没跟上……", "understood": False, "misconception": None}


def _validate(payload) -> dict | None:
    """校验 LLM 返回：字段类型 / 非空 / 长度 + 一致性修正。
    不过关返回 None（调用方走模板兜底）"""
    if not isinstance(payload, dict):
        return None
    reply = payload.get("reply")
    understood = payload.get("understood")
    misconception = payload.get("misconception")

    if not isinstance(reply, str) or not reply.strip():
        return None
    reply = reply.strip()[:MAX_REPLY_LEN]  # 截断而不是拒绝：回复可用就尽量用

    if not isinstance(understood, bool):
        return None

    if misconception is not None:
        if not isinstance(misconception, str):
            return None
        misconception = misconception.strip() or None

    # 一致性修正：说「懂了」就不该同时带误解，自动清掉
    if understood and misconception:
        misconception = None

    return {"reply": reply, "understood": understood, "misconception": misconception}


def generate_response(
    student,
    concepts_hit,
    is_question: bool,
    *,
    teacher_text: str = "",
    state=None,      # StudentState：本节课已懂 / 曾误解 / 最近记忆
    course=None,     # Course：课程标题 / 学科 / 年级
    current_step: str | None = None,            # 当前教学步骤
    recent_dialogue: list[dict] | None = None,  # 最近几轮对话（让回答紧扣上下文）
) -> dict:
    """学生回应入口：先问 LLM，任何失败回退模板（可解释降级）"""
    system, user = build_student_response_prompt(
        student,
        concepts_hit,
        is_question,
        teacher_text=teacher_text,
        state=state,
        course=course,
        current_step=current_step,
        recent_dialogue=recent_dialogue,
    )
    try:
        payload = chat_json(system, user, temperature=LLM_TEMPERATURE, timeout=LLM_TIMEOUT_SECONDS)
    except LLMError:
        # 没配 key / 超时 / 网络失败 / 两次都不是合法 JSON → 模板兜底
        return generate_response_template(student, concepts_hit, is_question)

    validated = _validate(payload)
    if validated is None:
        # 字段缺失 / 类型不对 / 空回复 → 模板兜底
        return generate_response_template(student, concepts_hit, is_question)
    return validated
