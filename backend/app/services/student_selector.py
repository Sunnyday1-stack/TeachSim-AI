# 学生选择：参与倾向 + 知识相关性 + 冷却，全部确定性规则——「可复现」的根基
# 确定性意味着：同一份输入永远选出同一名学生（平分时取列表靠前者）

COOLDOWN_MS = 30_000  # 刚回答过的学生 30 秒内不再被普通提问选中（点名无视冷却）

PARTICIPATION_WEIGHT = {"high": 3, "medium": 2, "low": 1}
QUESTIONING_WEIGHT = {"high": 2, "medium": 1, "low": 0}

def _in_cooldown(state, now_ms: int) -> bool:
    """recent_memory_json 最新一条记录距今 30 秒内 = 冷却中（模块 1 的伏笔在这里收线）"""
    memory = state.recent_memory_json or []
    if not memory:
        return False
    return now_ms - memory[-1].get("ts", 0) < COOLDOWN_MS

def select_student(trigger, students, states, concepts_hit, now_ms):
    """从学生中选出至多一名回应者；没有合适人选返回 None

    students: StudentProfile 列表；states: student_id → StudentState 本节课状态
    """
    # 1) 点名：显式指令必须执行，直接返回被点名的学生（无视冷却）
    if trigger["type"] == "call_by_name":
        for s in students:
            if s.name == trigger["student_name"]:
                return s
        return None

    # 2) 过滤冷却中的学生
    candidates = [s for s in students if not _in_cooldown(states[s.id], now_ms)]
    if not candidates:
        return None

    if trigger["type"] == "statement":
        # 3a) 陈述 = 自愿接话：参与倾向权重 < 2 的不接话；平分取列表靠前者
        best = None
        for s in candidates:
            w = PARTICIPATION_WEIGHT[s.participation]
            if w < 2:
                continue
            if best is None or w > PARTICIPATION_WEIGHT[best.participation]:
                best = s
        return best

    # 3b) 提问 = 打分制：参与倾向 + 爱提问 + 没掌握涉及的概念（加 2 分，优先暴露误解）
    best, best_score = None, -1
    for s in candidates:
        score = PARTICIPATION_WEIGHT[s.participation] + QUESTIONING_WEIGHT[s.questioning]
        known = set(states[s.id].known_concepts_json or [])
        if concepts_hit and not set(concepts_hit).issubset(known):
            score += 2
        if score > best_score:
            best, best_score = s, score
    return best