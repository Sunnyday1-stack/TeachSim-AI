# 触发检测：纯规则、零依赖（不 import fastapi/sqlalchemy），离线可测
# 设计书 5.3：三类触发——点名（学生名字出现在话里）、提问（疑问句）、普通陈述

QUESTION_WORDS = ("什么", "为什么", "怎么", "如何", "哪个", "哪些", "是否", "是不是", "谁")

def detect_trigger(text: str, student_names: list[str]) -> dict:
    """判断教师发言触发什么类型的互动

    永远返回 dict（这是一个「分类」问题，分类总有答案，所以不抛异常）：
      {"type": "call_by_name" | "question" | "statement", "student_name": str | None}
    """
    cleaned = text.strip()

    # 规则 1（优先级最高）：点名——教师喊了学生的名字
    for name in student_names:
        if name and name in cleaned:
            return {"type": "call_by_name", "student_name": name}

    # 规则 2：提问——句末是问号，或句末带疑问语气词，或含疑问词
    if cleaned.endswith(("？", "?")) or cleaned.endswith(("吗", "呢")):
        return {"type": "question", "student_name": None}
    if any(word in cleaned for word in QUESTION_WORDS):
        return {"type": "question", "student_name": None}

    # 规则 3：其余一切——普通陈述（自愿发言的土壤）
    return {"type": "statement", "student_name": None}