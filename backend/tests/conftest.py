# 测试全局配置（pytest 自动加载，不需要 import）
import pytest

from app.services.llm_client import LLMError


@pytest.fixture(autouse=True)
def _no_real_llm(monkeypatch):
    """测试环境禁止课堂回应打真实 LLM——本地 backend/.env 可能有真 key，
    不拦的话测试会真打网络：慢、花钱、结果不确定，还会把模板断言冲垮。
    默认一律走模板兜底；要测 LLM 路径的用例在自己测试里再 monkeypatch 一次覆盖即可"""

    def _raise(*args, **kwargs):
        raise LLMError("测试环境禁用真实 LLM")

    monkeypatch.setattr("app.services.student_responder.chat_json", _raise)
