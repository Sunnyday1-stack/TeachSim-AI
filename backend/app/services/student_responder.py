# 学生回应生成（S1 Mock）：模板规则、确定性——同一学生同一情境永远同一回应
# 误解建模的 S1 版：初级生凭直觉臆造机制（说错关键点），中级生正确复述，高级生理解+追问

def generate_response(student, concepts_hit, is_question: bool) -> dict:
    """返回 {"reply": str, "understood": bool, "misconception": str | None}"""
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