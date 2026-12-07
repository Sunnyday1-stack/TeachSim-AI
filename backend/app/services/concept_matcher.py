def match_concepts(text: str, concepts: list[str]) -> list[str]:
    """这句话在讲哪些知识点？子串匹配，保持课程定义顺序"""
    return [c for c in concepts if c and c in text]