"""搜索 API 适配层

女娲 Phase 1 的"搜索补强"环节使用。LLM 自有知识为主，搜索为辅。
未配置 key 时返回空列表，自动降级。
"""

from typing import List, Dict, Optional

import httpx

from ..config import settings


class SearchResult(Dict):
    """{title, url, content, score}"""


async def search(query: str, max_results: int = 5) -> List[Dict]:
    """统一搜索入口。返回 [{title, url, content}]"""
    provider = (settings.search_provider or "").lower()

    if provider == "tavily":
        if not settings.tavily_api_key:
            return []
        return await _tavily(query, max_results)

    return []


async def _tavily(query: str, max_results: int = 5) -> List[Dict]:
    url = "https://api.tavily.com/search"
    payload = {
        "api_key": settings.tavily_api_key,
        "query": query,
        "search_depth": "basic",  # 也可 advanced
        "max_results": max_results,
        "include_answer": False,
        "include_raw_content": False,
    }
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(url, json=payload)
            resp.raise_for_status()
            data = resp.json()
            return [
                {
                    "title": r.get("title", ""),
                    "url": r.get("url", ""),
                    "content": r.get("content", ""),
                }
                for r in data.get("results", [])
            ]
    except Exception as e:
        print(f"[nuwa.search] Tavily error: {type(e).__name__}: {e}")
        return []


def is_search_enabled() -> bool:
    if settings.search_provider == "tavily":
        return bool(settings.tavily_api_key)
    return False
