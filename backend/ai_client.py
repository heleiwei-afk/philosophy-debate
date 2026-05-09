"""AI 调用封装：兼容 OpenAI 格式

说明：
- 某些新模型（如 Claude opus 4.7）不接受 `temperature` 参数，需要通过配置跳过。
- 通过环境变量 OPENAI_SUPPORTS_TEMPERATURE=false 或自动试探兜底。
"""

from typing import AsyncIterator, List, Dict

from openai import AsyncOpenAI

from .config import settings


_client: AsyncOpenAI | None = None
_supports_temperature: bool | None = None  # None=未知, True/False=已知


def get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
        )
    return _client


def _build_kwargs(
    temperature: float, stream: bool, max_tokens: int | None = None
) -> dict:
    """根据是否支持 temperature 动态构造"""
    kw = {
        "model": settings.openai_model,
        "stream": stream,
    }
    if stream is False and max_tokens:
        kw["max_tokens"] = max_tokens
    if _supports_temperature is not False:
        kw["temperature"] = temperature
    return kw


async def stream_chat(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.9,
) -> AsyncIterator[str]:
    """流式调用：逐 token yield。若检测到不支持 temperature，自动重试。"""
    global _supports_temperature
    client = get_client()
    messages: List[Dict[str, str]] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    attempt = 0
    while attempt < 2:
        try:
            kw = _build_kwargs(temperature, stream=True)
            stream = await client.chat.completions.create(messages=messages, **kw)
            async for chunk in stream:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                if delta and delta.content:
                    yield delta.content
            return
        except Exception as e:
            msg = str(e)
            if (
                "temperature" in msg
                and "deprecated" in msg
                and _supports_temperature is not False
            ):
                _supports_temperature = False
                attempt += 1
                continue
            raise


async def generate_chat(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.9,
    max_tokens: int = 4000,
) -> str:
    """非流式一次性生成。同样做 temperature 兜底。"""
    global _supports_temperature
    client = get_client()
    attempt = 0
    while attempt < 2:
        try:
            kw = _build_kwargs(temperature, stream=False, max_tokens=max_tokens)
            resp = await client.chat.completions.create(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                **kw,
            )
            return resp.choices[0].message.content or ""
        except Exception as e:
            msg = str(e)
            if (
                "temperature" in msg
                and "deprecated" in msg
                and _supports_temperature is not False
            ):
                _supports_temperature = False
                attempt += 1
                continue
            raise
    return ""
