# LLM 客户端（S4 新增）：封装对 DeepSeek 的调用
# DeepSeek 的 API 是 OpenAI 兼容格式，用项目里已有的 httpx 直接发 HTTP 请求即可，
# 不需要额外装 openai SDK——依赖越少，部署越稳
#
# 设计底线（答辩要点）：LLM 只在「备课」和「学生回应」两处使用，
# 课堂的触发判定仍是规则引擎——保证演示可复现，不依赖网络

import json

import httpx

from app.core.config import get_settings

DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"


class LLMError(Exception):
    """LLM 调用失败（没配 key / 网络错误 / 返回的不是合法 JSON）。
    自定义异常的好处：接口层 catch 它就能统一转成 HTTP 502/503。"""
    pass


def chat(
    system: str,
    user: str,
    *,
    json_mode: bool = True,
    temperature: float = 0.3,
    timeout: float = 120.0,
) -> str:
    """发一次对话请求，返回模型回复的纯文本。

    system   = 设定角色和输出规则的系统提示词
    user     = 本次真正要处理的内容（如教案全文）
    json_mode= True 时让模型必须输出 JSON 对象（DeepSeek 支持 response_format），
               后面解析就不用从一堆散文里抠 JSON 了
    temperature = 0~1 的「发散度」。备课要稳 → 0.3；
                  学生角色扮演要活 → 调用方自己传高一点
    timeout  = 超时秒数。默认 120s（备课可慢慢等）；
               课堂学生回应要快——调用方传小一点，超时即回退模板
    """
    settings = get_settings()
    if not settings.deepseek_api_key:
        raise LLMError("未配置 DeepSeek API key（backend/.env 里的 TEACHSIM_DEEPSEEK_API_KEY）")

    payload = {
        "model": settings.llm_model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": temperature,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    try:
        resp = httpx.post(
            DEEPSEEK_URL,
            headers={"Authorization": f"Bearer {settings.deepseek_api_key}"},
            json=payload,
            timeout=timeout,  # 备课给足超时；课堂回应由调用方收紧
        )
        resp.raise_for_status()  # 非 2xx 直接抛异常，进下面的统一处理
    except httpx.HTTPError as e:
        raise LLMError(f"调用 DeepSeek 失败：{e}") from e

    # OpenAI 兼容格式：choices[0].message.content 才是回复正文
    return resp.json()["choices"][0]["message"]["content"]


def chat_json(system: str, user: str, **kwargs) -> dict | list:
    """chat 的 JSON 版：拿回复文本并解析成 Python 对象。
    解析失败重试一次（模型偶尔会在 JSON 外面包一句话），再失败就抛 LLMError"""
    for attempt in range(2):
        text = chat(system, user, **kwargs)
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            if attempt == 0:
                continue  # 第一次失败：再问一次
            raise LLMError(f"模型两次都没返回合法 JSON：{text[:200]}")
    raise LLMError("unreachable")  # range(2) 走完必然 return 或 raise，这行只是类型检查友好