# 语音转文字接口面单（S5）
from pydantic import BaseModel


class ASROut(BaseModel):
    """出参：识别出的文字（可能为空串——确实没说话时返回空串，由前端提示重说）"""

    text: str
