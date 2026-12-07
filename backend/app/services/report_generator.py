# 报告生成：确定性规则引擎——同一份输入永远生成同一份报告
# 这是「报告结论可追溯」的另一半：结论不只存了证据，生成过程本身也确定可复现

from app.models.lesson import ClassroomEvent, StudentState
from app.services.trigger_detector import detect_trigger

def generate_report(
    teacher_texts: list[str],   # 本次试讲所有教师发言原文（从转录表取）
    events: list[ClassroomEvent],
    states: list[StudentState],
    concepts: list[str],        # 课程知识点列表
    student_names: list[str],   # 学生名单——点名判定（call_by_name）必须知道有哪些名字
) -> dict:
    """纯函数：输入数据 → 报告 dict。零依赖、不碰数据库，所以测试极好写

    教师发言没单独记事件，但触发判定是确定性规则——
    对转录离线重跑 detect_trigger 就能统计提问/点名次数，结果和课堂当时完全一致
    （这就是「可复现」的实战价值：随时可以事后审计）
    """
    questions = sum(1 for t in teacher_texts if detect_trigger(t, student_names)["type"] == "question")
    # 注意触发类型是 call_by_name（见 trigger_detector），不是想当然的 roll_call
    roll_calls = sum(1 for t in teacher_texts if detect_trigger(t, student_names)["type"] == "call_by_name")

    # 学生侧统计：只看 student_response 事件（其余事件类型不计入）
    responses = [e for e in events if e.event_type == "student_response"]
    understood_count = sum(
        1 for e in responses if (e.content_json or {}).get("understood")
    )
    misconception_count = sum(
        1 for e in responses if (e.content_json or {}).get("misconception")
    )
    participants = {e.actor_id for e in responses if e.actor_id is not None}

    summary = {
        "teacher_utterances": len(teacher_texts),
        "questions": questions,
        "roll_calls": roll_calls,
        "student_responses": len(responses),
        "understood": understood_count,
        "misconceptions": misconception_count,
        "participants": len(participants),
        "students_total": len(states),
    }

    # 知识点覆盖：mentioned=课上提到过 / mastered=至少一名学生已掌握 / misunderstood=有人误解过
    # known_concepts_json 存的是裸概念名（teacher.py 直接 append concepts_hit）→ 精确匹配
    # misunderstood_concepts_json 存的是误解句（如「…未掌握光的直线传播的正解」）→ 必须子串判定！
    known_all = {c for st in states for c in (st.known_concepts_json or [])}
    misunderstood_all = {c for st in states for c in (st.misunderstood_concepts_json or [])}
    mentioned = {c for e in responses for c in (e.content_json or {}).get("concepts", [])}

    coverage = [
        {
            "concept": c,
            "mentioned": c in mentioned,
            "mastered": c in known_all,
            "misunderstood": any(c in m for m in misunderstood_all),
        }
        for c in concepts
    ]
    mastered_count = sum(1 for item in coverage if item["mastered"])

    # 亮点 / 建议：全部由数字推导，无任何随机和模型
    strengths: list[str] = []
    if concepts and mastered_count / len(concepts) >= 0.5:
        strengths.append(f"知识点掌握率过半（{mastered_count}/{len(concepts)}）")
    if summary["students_total"] > 0 and len(participants) == summary["students_total"]:
        strengths.append("全班学生都被点到过，覆盖面完整")
    if questions >= 3:
        strengths.append(f"提问引导充分（共 {questions} 次）")

    improvements: list[str] = []
    for item in coverage:
        if not item["mentioned"]:
            improvements.append(f"知识点「{item['concept']}」整节课未被提及，建议下次课堂覆盖")
        elif item["misunderstood"] and not item["mastered"]:
            improvements.append(f"知识点「{item['concept']}」仍有学生误解且无人掌握，建议课堂末尾集中纠正")
    if roll_calls == 0:
        improvements.append("整节课没有点名互动，建议主动点名检查理解")

    return {
        "summary": summary,
        "strengths": strengths,
        "improvements": improvements,
        "coverage": coverage,
    }