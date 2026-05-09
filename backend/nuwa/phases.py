"""女娲 4 阶段 pipeline

每个 phase 接收前一阶段的产物，返回本阶段的 JSON 结果。
所有与 AI 交互的地方都带 JSON 容错解析。
"""

import json
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from openai import AsyncOpenAI

from ..config import settings
from . import search as nuwa_search

_PROMPT_DIR = Path(__file__).parent / "prompts"
_prompt_cache: Dict[str, str] = {}


def _load_prompt(name: str) -> str:
    if name not in _prompt_cache:
        _prompt_cache[name] = (_PROMPT_DIR / f"{name}.md").read_text(encoding="utf-8")
    return _prompt_cache[name]


_ai_client: Optional[AsyncOpenAI] = None
_supports_temperature: bool | None = None


def _get_ai() -> AsyncOpenAI:
    global _ai_client
    if _ai_client is None:
        _ai_client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
        )
    return _ai_client


async def _ask_ai(
    system: str,
    user: str,
    temperature: float = 0.7,
    max_tokens: int = 4000,
) -> str:
    global _supports_temperature
    client = _get_ai()
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]
    attempt = 0
    while attempt < 2:
        try:
            kw = {
                "model": settings.effective_nuwa_model,
                "messages": messages,
                "max_tokens": max_tokens,
            }
            if _supports_temperature is not False:
                kw["temperature"] = temperature
            resp = await client.chat.completions.create(**kw)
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


async def _ask_ai_json(
    system: str,
    user: str,
    temperature: float = 0.7,
    max_tokens: int = 4000,
    max_retry: int = 2,
) -> tuple[Optional[Any], str]:
    """调用 AI 并抽取 JSON。失败会重试一次（追加更强的 JSON 约束）"""
    attempt = 0
    last_raw = ""
    while attempt <= max_retry:
        suffix = ""
        if attempt > 0:
            suffix = (
                "\n\n【严格注意】你上次的回复无法被解析为 JSON。"
                "请严格返回单个 JSON 对象，以 { 开头、} 结尾；"
                "不要加任何 Markdown 代码块包裹、不要在 JSON 前后添加任何文字。"
            )
        raw = await _ask_ai(
            system=system + suffix,
            user=user + suffix,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        last_raw = raw
        parsed = _extract_json(raw)
        if parsed is not None:
            return parsed, raw
        attempt += 1
    return None, last_raw


def _extract_json(text: str) -> Optional[Any]:
    """从 LLM 输出中抽取 JSON：兼容 Markdown 代码块包裹、前后文字干扰"""
    if not text:
        return None
    # 剥除代码块
    m = re.search(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", text, re.DOTALL)
    candidate = m.group(1) if m else text

    # 找首个 { 到匹配 }
    start = candidate.find("{")
    if start < 0:
        return None
    depth = 0
    end = -1
    for i in range(start, len(candidate)):
        ch = candidate[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                end = i
                break
    if end < 0:
        return None
    snippet = candidate[start : end + 1]
    try:
        return json.loads(snippet)
    except json.JSONDecodeError:
        # 尝试修复常见错误：去除 trailing comma
        fixed = re.sub(r",(\s*[}\]])", r"\1", snippet)
        try:
            return json.loads(fixed)
        except Exception:
            return None


# ============ Phase 0：预校验 ============
async def phase0_validate(
    name: str, on_log: Optional[Callable[[str], None]] = None
) -> Dict[str, Any]:
    """预校验：人物是否真实存在、素材是否充足"""
    log = on_log or (lambda _: None)
    log(f"[Phase 0] 校验 '{name}' 是否有足够公开素材...")

    system = "你是一个人物素材充足度评估器。严格输出 JSON。"
    user = (
        f"人物名：{name}\n\n"
        f"请评估：\n"
        f"1. 你的训练数据中对此人是否有了解？\n"
        f"2. 公开素材是否足以蒸馏其思维方式？\n"
        f"3. 是否涉及高度敏感或争议话题？\n\n"
        f"严格输出 JSON：\n"
        f"{{\n"
        f'  "exists": true/false,\n'
        f'  "material_level": "rich/moderate/sparse/none",\n'
        f'  "sensitive": true/false,\n'
        f'  "reason": "简要说明（中文，不超过 80 字）",\n'
        f'  "suggested_name_en": "推荐的英文名（若已知）",\n'
        f'  "suggested_category": "推荐分类：哲学家/科学家/企业家/艺术家/文学家/政治家/宗教领袖/运动员/其它"\n'
        f"}}\n\n"
        f"不要 Markdown 包裹。"
    )

    parsed, raw = await _ask_ai_json(
        system, user, temperature=0.2, max_tokens=400, max_retry=1
    )
    parsed = parsed or {}
    if not parsed:
        log("[Phase 0] 解析失败，默认通过")
        return {
            "exists": True,
            "material_level": "moderate",
            "sensitive": False,
            "reason": "解析失败，按存在处理",
        }
    log(
        f"[Phase 0] exists={parsed.get('exists')}, material={parsed.get('material_level')}, sensitive={parsed.get('sensitive')}"
    )
    return parsed


# ============ Phase 1：六路并行采集 ============
async def phase1_collect(
    name: str,
    name_en: str = "",
    category: str = "哲学家",
    subcategory: str = "",
    on_log: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    log = on_log or (lambda _: None)
    log(f"[Phase 1] 六路素材采集：{name}")

    # Step A: LLM 自述
    template = _load_prompt("phase1_collect")
    prompt = template.format(
        name=name,
        name_en=name_en or "未知",
        category=category,
        subcategory=subcategory or "未指定",
        search_context="（暂无，请以你自有知识为主）",
    )
    log("[Phase 1 · A] LLM 自述起草中...")
    draft, raw_a = await _ask_ai_json(
        system="你是女娲心智提取引擎。严格输出 JSON。",
        user=prompt,
        temperature=0.4,
        max_tokens=3000,
    )
    draft = draft or {}
    uncertainty = draft.get("uncertainty_notes", []) or []
    log(f"[Phase 1 · A] 完成，标注 {len(uncertainty)} 条不确定")

    # Step B: 搜索补强（仅不确定条目）
    search_citations: List[str] = []
    search_queries: List[str] = []
    search_enabled = nuwa_search.is_search_enabled()

    if search_enabled and uncertainty:
        log(f"[Phase 1 · B] Tavily 补强 {min(len(uncertainty), 3)} 条...")
        for item in uncertainty[:3]:
            q = f"{name} {item}"
            search_queries.append(q)
            results = await nuwa_search.search(q, max_results=3)
            for r in results:
                if r.get("url"):
                    search_citations.append(r["url"])
            # 把结果拼回 context 下一步用
            if results:
                search_context = "\n\n".join(
                    f"[{r.get('title')}]({r.get('url')})\n{r.get('content')}"
                    for r in results
                )
                # Step C: LLM 整合
                integ = await _ask_ai(
                    system="你在补充一个人物的调研资料。严格返回整合后的该维度摘要文本（不要 JSON）。",
                    user=(
                        f"不确定条目：{item}\n\n"
                        f"搜索结果：\n{search_context}\n\n"
                        f"请以不超过 200 字整合这些新信息到对 '{item}' 的回答中。"
                    ),
                    temperature=0.3,
                    max_tokens=400,
                )
                # 把整合结果并进 draft（作为附注）
                draft.setdefault("search_supplements", []).append(
                    {"item": item, "supplement": integ.strip()}
                )
    elif not search_enabled:
        log("[Phase 1 · B] 搜索未启用，跳过补强")

    draft["search_citations"] = search_citations
    draft["search_queries"] = search_queries

    # 归一化必要字段
    for k in ("works", "interviews", "social", "critics", "decisions", "timeline"):
        draft.setdefault(k, "")

    log("[Phase 1] 完成")
    return draft


# ============ Phase 2：三重验证 ============
async def phase2_extract(
    name: str,
    phase1: Dict[str, Any],
    on_log: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    log = on_log or (lambda _: None)
    log("[Phase 2] 三重验证提炼心智模型...")

    template = _load_prompt("phase2_extract")
    prompt = template.format(
        name=name,
        phase1_json=json.dumps(phase1, ensure_ascii=False, indent=2),
    )

    parsed, raw = await _ask_ai_json(
        system="你是女娲心智提取引擎。严格输出 JSON。",
        user=prompt,
        temperature=0.5,
        max_tokens=5000,
    )
    if parsed is None:
        log(f"[Phase 2] JSON 解析失败，原始输出 {len(raw)} 字，使用空兜底")
        parsed = {}
    parsed.setdefault("candidates", [])
    parsed.setdefault("approved_models", [])
    parsed.setdefault("approved_heuristics", [])

    log(
        f"[Phase 2] 候选 {len(parsed['candidates'])} → "
        f"心智模型 {len(parsed['approved_models'])}, "
        f"启发式 {len(parsed['approved_heuristics'])}"
    )
    return parsed


# ============ Phase 3：构建 Skill ============
async def phase3_build(
    name: str,
    name_en: str,
    category: str,
    subcategory: str,
    phase1: Dict[str, Any],
    phase2: Dict[str, Any],
    on_log: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    log = on_log or (lambda _: None)
    log("[Phase 3] 构建完整 Skill JSON...")

    phase1_summary = json.dumps(
        {
            k: v
            for k, v in phase1.items()
            if k not in ("search_citations", "search_queries", "uncertainty_notes")
        },
        ensure_ascii=False,
        indent=2,
    )
    phase2_summary = json.dumps(
        {
            "approved_models": phase2.get("approved_models", []),
            "approved_heuristics": phase2.get("approved_heuristics", []),
        },
        ensure_ascii=False,
        indent=2,
    )

    template = _load_prompt("phase3_build")
    prompt = template.format(
        name=name,
        name_en=name_en or "",
        category=category,
        subcategory=subcategory or "",
        phase1_summary=phase1_summary[:8000],
        phase2_summary=phase2_summary[:8000],
    )

    raw_skill, raw_text = await _ask_ai_json(
        system="你是女娲心智提取引擎。严格输出 JSON。",
        user=prompt,
        temperature=0.5,
        max_tokens=6000,
    )
    skill = raw_skill if isinstance(raw_skill, dict) else {}

    # 合并 Phase 2 的权威数据（避免 Phase 3 重写时遗漏）
    if not skill.get("mental_models"):
        skill["mental_models"] = phase2.get("approved_models", [])
    if not skill.get("heuristics"):
        skill["heuristics"] = phase2.get("approved_heuristics", [])

    # 归一化必要字段
    skill.setdefault("name_zh", name)
    skill.setdefault("name_en", name_en)
    skill.setdefault("category", category)
    skill.setdefault("subcategory", subcategory)

    log(
        f"[Phase 3] 完成：{len(skill.get('mental_models', []))} 模型 + {len(skill.get('heuristics', []))} 启发式"
    )
    return skill


# ============ Phase 4：质量自检 ============
async def phase4_validate(
    name: str,
    skill: Dict[str, Any],
    on_log: Optional[Callable[[str], None]] = None,
) -> Dict[str, Any]:
    log = on_log or (lambda _: None)
    log("[Phase 4] 质量自检...")

    template = _load_prompt("phase4_validate")
    skill_slim = {
        k: v
        for k, v in skill.items()
        if k
        in (
            "name_zh",
            "name_en",
            "tagline",
            "mental_models",
            "heuristics",
            "expression_dna",
            "values",
        )
    }
    prompt = template.format(
        name=name,
        skill_json=json.dumps(skill_slim, ensure_ascii=False, indent=2)[:6000],
    )
    parsed, raw = await _ask_ai_json(
        system="你是女娲质量自检引擎。严格输出 JSON。",
        user=prompt,
        temperature=0.3,
        max_tokens=3000,
        max_retry=1,
    )
    parsed = parsed or {}
    confidence = parsed.get("overall_confidence") or "medium"
    log(f"[Phase 4] 完成，置信度 = {confidence}")
    return parsed
