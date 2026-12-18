# 试讲报告的面单。EvaluationReport 模型早已建好（summary/strengths/improvements/coverage 四列），
# 这里只定「接口上长什么样」——存储名 _json 照例不泄露
from datetime import datetime

from pydantic import BaseModel

class ReportOut(BaseModel):
    """出参面单：GET/POST 报告接口统一返回"""

    session_id: int
    summary: dict           # 数字摘要：发言/提问/点名/回应/理解/误解次数
    strengths: list[str]    # 亮点（每条一句话）
    improvements: list[str] # 改进建议（每条一句话）
    coverage: list[dict]    # 每个知识点的覆盖情况，形状见 report_generator
    students: list[dict] = []  # S5：每个学生的档案 + 课堂表现明细
    timeline: list[dict] = []  # S5：课堂流程时间线（教师发言 / 学生回应 / 翻页）
    generated_at: datetime