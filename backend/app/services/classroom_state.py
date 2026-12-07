ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "not_started": {"preparing","ongoing"},
    "preparing": {"ongoing"},
    "ongoing": {"paused","reporting"},
    "paused": {"ongoing","reporting"},
    "reporting": {"completed","failed"},
    "completed": set(),
    "failed": set(),
   }

def ensure_transition(current:str,target:str) -> None:
    allowed = ALLOWED_TRANSITIONS.get(current)
    if allowed is None:
        raise ValueError(f"未知状态：{current}")
    if target not in allowed:
        raise ValueError(f"不允许从 {current} 到 {target}")