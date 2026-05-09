"""女娲引擎主流程

对外 API：
  async def clone_person(name, name_en, category, subcategory, on_event) -> Skill dict
  def skill_to_markdown(skill) -> str
"""

import json
from datetime import datetime
from typing import Any, Awaitable, Callable, Dict, Optional

from . import phases


EventHandler = Callable[[str, Dict[str, Any]], Awaitable[None]]


async def clone_person(
    name: str,
    name_en: str = "",
    category: str = "哲学家",
    subcategory: str = "",
    on_event: Optional[EventHandler] = None,
) -> Dict[str, Any]:
    """女娲主流程。on_event(kind, payload) 用于进度广播。

    kind: "log" | "phase_start" | "phase_done" | "error" | "done"
    """

    async def emit(kind: str, payload: Dict[str, Any]):
        if on_event:
            await on_event(kind, payload)

    def make_log(phase: int):
        async def _alog(msg: str):
            await emit("log", {"phase": phase, "message": msg})

        # phases 里用的是同步 on_log，包装成 fire-and-forget
        def _slog(msg: str):
            import asyncio

            try:
                asyncio.get_event_loop().create_task(_alog(msg))
            except Exception:
                pass

        return _slog

    # Phase 0
    await emit("phase_start", {"phase": 0, "title": "素材充足度校验"})
    p0 = await phases.phase0_validate(name, make_log(0))
    await emit("phase_done", {"phase": 0, "data": p0})

    if not p0.get("exists", True) or p0.get("material_level") == "none":
        reason = p0.get("reason", "公开素材不足，无法蒸馏")
        raise ValueError(f"女娲无法克隆：{reason}")

    # 若用户未填英文名/分类，采纳 Phase 0 建议
    if not name_en and p0.get("suggested_name_en"):
        name_en = p0["suggested_name_en"]
    if not subcategory:
        # subcategory 留空由 LLM 补
        pass
    if not category or category == "其它":
        category = p0.get("suggested_category") or category

    # Phase 1
    await emit("phase_start", {"phase": 1, "title": "六路素材采集"})
    p1 = await phases.phase1_collect(name, name_en, category, subcategory, make_log(1))
    await emit(
        "phase_done",
        {
            "phase": 1,
            "data_preview": {
                "works_len": len(p1.get("works", "")),
                "interviews_len": len(p1.get("interviews", "")),
                "citations": len(p1.get("search_citations", [])),
            },
        },
    )

    # Phase 2
    await emit("phase_start", {"phase": 2, "title": "三重验证提炼"})
    p2 = await phases.phase2_extract(name, p1, make_log(2))
    await emit(
        "phase_done",
        {
            "phase": 2,
            "data_preview": {
                "candidates": len(p2.get("candidates", [])),
                "mental_models": len(p2.get("approved_models", [])),
                "heuristics": len(p2.get("approved_heuristics", [])),
            },
        },
    )

    # Phase 3
    await emit("phase_start", {"phase": 3, "title": "构建 Skill"})
    skill = await phases.phase3_build(
        name, name_en, category, subcategory, p1, p2, make_log(3)
    )
    await emit(
        "phase_done",
        {
            "phase": 3,
            "data_preview": {
                "tagline": skill.get("tagline", ""),
                "avatar_emoji": skill.get("avatar_emoji", ""),
            },
        },
    )

    # Phase 4
    await emit("phase_start", {"phase": 4, "title": "质量自检"})
    p4 = await phases.phase4_validate(name, skill, make_log(4))
    skill["confidence"] = p4.get("overall_confidence") or skill.get(
        "confidence", "medium"
    )
    skill["generated_at"] = datetime.utcnow().isoformat()
    skill["generator_version"] = "nuwa-v1"
    skill["_phase4"] = p4  # 留痕

    await emit(
        "phase_done", {"phase": 4, "data_preview": {"confidence": skill["confidence"]}}
    )
    await emit("done", {"skill": skill})

    return skill


# ============ Skill → Markdown ============
def _as_list(v):
    if isinstance(v, list):
        return v
    if v is None:
        return []
    if isinstance(v, str):
        return [v]
    return [v]


def _as_dict(v):
    return v if isinstance(v, dict) else {}


def skill_to_markdown(skill: Dict[str, Any]) -> str:
    lines = []
    name = skill.get("name_zh", "")
    en = skill.get("name_en", "")
    lines.append(f"# {name}" + (f" ({en})" if en else "") + " · 思维操作系统")
    if skill.get("tagline"):
        lines.append(f"\n> {skill['tagline']}")
    lines.append(
        f"\n**分类**：{skill.get('category', '')} / {skill.get('subcategory', '')}"
    )
    lines.append(f"**时代**：{skill.get('era', '')} · {skill.get('region', '')}")
    lines.append(f"**置信度**：{skill.get('confidence', 'medium')}")
    lines.append(f"**生成时间**：{skill.get('generated_at', '')}\n")

    ident = _as_dict(skill.get("identity_card"))
    if ident:
        lines.append("## 身份卡\n")
        if ident.get("who_am_i"):
            lines.append(f"**我是谁**：{ident['who_am_i']}\n")
        if ident.get("origin"):
            lines.append(f"**我的起点**：{ident['origin']}\n")
        if ident.get("now_doing"):
            lines.append(f"**我现在在做什么**：{ident['now_doing']}\n")

    mm = _as_list(skill.get("mental_models"))
    if mm:
        lines.append("## 核心心智模型\n")
        for i, m in enumerate(mm, 1):
            m = _as_dict(m) if not isinstance(m, dict) else m
            lines.append(f"### {i}. {m.get('name', '')}")
            if m.get("one_line"):
                lines.append(f"*一句话*：{m['one_line']}\n")
            if m.get("description"):
                lines.append(f"{m['description']}\n")
            evi = _as_list(m.get("evidence"))
            if evi:
                lines.append("*证据*：")
                for e in evi:
                    e = _as_dict(e) if not isinstance(e, dict) else e
                    lines.append(
                        f"- [{e.get('domain', '')}] {e.get('quote_or_source', '')}"
                    )
                lines.append("")
            if m.get("application"):
                lines.append(f"*应用*：{m['application']}")
            if m.get("limitation"):
                lines.append(f"*局限*：{m['limitation']}")
            lines.append("")

    h = _as_list(skill.get("heuristics"))
    if h:
        lines.append("## 决策启发式\n")
        for i, r in enumerate(h, 1):
            r = _as_dict(r) if not isinstance(r, dict) else r
            lines.append(f"{i}. **{r.get('name', '')}**:{r.get('description', '')}")
            if r.get("example"):
                lines.append(f"   案例：{r['example']}")
        lines.append("")

    dna = _as_dict(skill.get("expression_dna"))
    if dna:
        lines.append("## 表达 DNA\n")
        tags = _as_list(dna.get("style_tags"))
        if tags:
            lines.append(f"- 风格标签：{'、'.join(str(x) for x in tags)}")
        vocab = _as_dict(dna.get("vocabulary"))
        if _as_list(vocab.get("frequent")):
            lines.append(
                f"- 高频词：{'、'.join(str(x) for x in _as_list(vocab['frequent'])[:10])}"
            )
        if _as_list(vocab.get("quirks")):
            lines.append(
                f"- 口癖：{'、'.join(str(x) for x in _as_list(vocab['quirks'])[:10])}"
            )
        if _as_list(vocab.get("forbidden")):
            lines.append(
                f"- 禁忌词：{'、'.join(str(x) for x in _as_list(vocab['forbidden'])[:10])}"
            )
        if dna.get("rhythm_note"):
            lines.append(f"- 节奏：{dna['rhythm_note']}")
        if dna.get("certainty_style"):
            lines.append(f"- 确定性：{dna['certainty_style']}")
        lines.append("")

    tl = _as_list(skill.get("timeline"))
    if tl:
        lines.append("## 时间线\n")
        for t in tl:
            t = _as_dict(t) if not isinstance(t, dict) else t
            lines.append(
                f"- **{t.get('time', '')}** · {t.get('event', '')} · {t.get('impact', '')}"
            )
        lines.append("")

    v = _as_dict(skill.get("values"))
    if v:
        lines.append("## 价值观\n")
        if _as_list(v.get("pursue")):
            lines.append(f"- 追求：{'、'.join(str(x) for x in _as_list(v['pursue']))}")
        if _as_list(v.get("reject")):
            lines.append(f"- 拒绝：{'、'.join(str(x) for x in _as_list(v['reject']))}")
        if _as_list(v.get("inner_tension")):
            lines.append(
                f"- 内在张力：{'、'.join(str(x) for x in _as_list(v['inner_tension']))}"
            )
        lines.append("")

    hb = _as_list(skill.get("honest_boundaries"))
    if hb:
        lines.append("## 诚实边界\n")
        for b in hb:
            lines.append(f"- {b}")
        lines.append("")

    src = _as_dict(skill.get("sources"))
    if _as_list(src.get("key_quotes")):
        lines.append("## 代表语录\n")
        for q in _as_list(src["key_quotes"]):
            lines.append(f"> {q}")
        lines.append("")

    lines.append("\n---\n*本 Skill 由女娲（Nuwa）心智提取引擎生成。*")
    return "\n".join(lines)
