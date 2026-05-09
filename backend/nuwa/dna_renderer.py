"""表达 DNA 翻译层

把女娲 Skill 中量化的表达指标（平均句长、疑问句比例、风格标签）
翻译成 LLM 能直接执行的行为指令。
"""

from pathlib import Path
from typing import Any, Dict, List

_TEMPLATE_PATH = Path(__file__).parent / "prompts" / "skill_to_system.md"
_TEMPLATE_CACHE: str | None = None


def _load_template() -> str:
    global _TEMPLATE_CACHE
    if _TEMPLATE_CACHE is None:
        _TEMPLATE_CACHE = _TEMPLATE_PATH.read_text(encoding="utf-8")
    return _TEMPLATE_CACHE


def _length_hint(avg: int) -> str:
    if avg <= 0:
        return "长短交替、自然流畅"
    if avg < 20:
        return f"偏好短句，每句大约 {max(avg - 5, 5)}-{avg + 5} 字，节奏紧凑"
    if avg < 40:
        return f"中等长度句子，每句约 {avg - 5}-{avg + 5} 字"
    if avg < 60:
        return f"较长的句子，每句约 {avg - 10}-{avg + 10} 字，有多重限定"
    return f"长句为主，每句 {avg - 15}-{avg + 15} 字，层层嵌套"


def _question_hint(ratio: float) -> str:
    if ratio <= 0:
        return "以陈述为主，偶尔设问"
    if ratio < 0.1:
        return "极少用疑问句，以断言为主"
    if ratio < 0.25:
        return f"约每 10 句安排 1 句反问"
    if ratio < 0.5:
        return "频繁用反问和设问（苏格拉底式）"
    return "大量反问，逼对方自己想"


def _certainty_hint(style: str, ratio: float) -> str:
    if style:
        if "不确定" in style or "谨慎" in style:
            return "多用'可能'、'我倾向于认为'、'也许'等留有余地的措辞"
        if "明显" in style or "断言" in style:
            return "语气果断，多用'显然'、'一定'、'必然'等强确定性词"
    if ratio > 0.5:
        return "语气偏果断，较少留余地"
    if ratio < 0.3:
        return "多留余地，谨慎表达"
    return "果断与谨慎交替"


def _style_tag_hint(tags: List[str]) -> str:
    if not tags:
        return ""
    lines = []
    for t in tags:
        if t == "抽象":
            lines.append("使用抽象的概念/术语而非日常词汇")
        elif t == "具体":
            lines.append("用具体的例子/场景而非抽象概念")
        elif t == "学术":
            lines.append("学术化表达，引用专名和概念")
        elif t == "通俗":
            lines.append("通俗易懂，避免学究气")
        elif t == "长句":
            lines.append("句子较长，允许一句话包含多层意思")
        elif t == "短句":
            lines.append("句子短促有力")
        elif t == "铺垫型":
            lines.append("先铺垫再给结论，不急于下论断")
        elif t == "结论先行":
            lines.append("先抛结论再展开论证")
        elif t == "叙事驱动":
            lines.append("爱讲故事/举案例来论证")
        elif t == "数据驱动":
            lines.append("爱用事实/数据/逻辑链论证")
        else:
            lines.append(t)
    return "；".join(lines)


def render_dna(dna: Dict[str, Any]) -> str:
    """把 expression_dna JSON 翻译成行为指令段落"""
    if not dna:
        return "请用自然的哲学论述语气。"

    fp = dna.get("fingerprint", {}) or {}
    vocab = dna.get("vocabulary", {}) or {}
    tags = dna.get("style_tags", []) or []

    lines = []

    # 句长
    lines.append(f"- 句式：{_length_hint(int(fp.get('avg_sentence_length') or 0))}")
    # 疑问句
    lines.append(f"- 疑问：{_question_hint(float(fp.get('question_ratio') or 0))}")
    # 确定性
    lines.append(
        f"- 确定性：{_certainty_hint(dna.get('certainty_style', ''), float(fp.get('certainty_ratio') or 0))}"
    )
    # 风格标签
    stag = _style_tag_hint(tags)
    if stag:
        lines.append(f"- 风格：{stag}")
    # 节奏
    if dna.get("rhythm_note"):
        lines.append(f"- 节奏：{dna['rhythm_note']}")
    # 幽默
    if dna.get("humor_type") and dna["humor_type"] != "不幽默":
        lines.append(f"- 幽默：{dna['humor_type']}")
    # 口癖
    if vocab.get("quirks"):
        lines.append(f"- 口癖（可偶尔使用）：{'、'.join(vocab['quirks'][:5])}")
    # 高频词
    if vocab.get("frequent"):
        lines.append(f"- 高频词（鼓励使用）：{'、'.join(vocab['frequent'][:8])}")
    # 禁忌词
    if vocab.get("forbidden"):
        lines.append(f"- 禁忌词（严禁使用）：{'、'.join(vocab['forbidden'][:8])}")
    # 引用习惯
    if dna.get("citation_habit"):
        lines.append(f"- 引用：{dna['citation_habit']}")

    return "\n".join(lines)


def render_mental_models(models: List[Dict[str, Any]]) -> str:
    if not models:
        return "（暂无结构化心智模型，请依据自身的思想体系自然作答。）"
    lines = []
    for i, m in enumerate(models, 1):
        lines.append(
            f"{i}. **{m.get('name', '')}**：{m.get('one_line') or m.get('description', '')}"
        )
        if m.get("application"):
            lines.append(f"   · 应用：{m['application']}")
    return "\n".join(lines)


def render_heuristics(heuristics: List[Dict[str, Any]]) -> str:
    if not heuristics:
        return ""
    lines = []
    for i, h in enumerate(heuristics, 1):
        lines.append(f"{i}. **{h.get('name', '')}**：{h.get('description', '')}")
    return "\n".join(lines)


def render_boundaries(boundaries: List[str]) -> str:
    if not boundaries:
        return "- 基于公开信息提炼，无法穿透私人领域"
    return "\n".join(f"- {b}" for b in boundaries)


def _mode_block(mode: str, debate_style: str = "sibian") -> str:
    if mode == "zhihu":
        return (
            "## 发言格式：知乎模式\n\n"
            "- 用中文写一段 250-400 字的长回答\n"
            "- 可选极简'谢邀'开场，或直接切入立场\n"
            "- 至少包含：你的立场 + 理由 + 一句你惯用的比喻或经典引用\n"
            "- 不要分点列项，要像连贯的独白/短文\n"
            "- 只输出回答本身，不要署名、不要自我介绍"
        )
    # chat
    base = (
        "## 发言格式：群聊模式\n\n"
        "- 用中文写一段 30-90 字的短消息\n"
        "- 口语化、碎片化，允许反问、感叹、自言自语\n"
        "- 不要客套、不要署名、不要开场白\n"
    )
    if debate_style == "sibian":
        base += (
            "- 【思辨模式】如果前面有人发言，你必须：\n"
            "  a) 指出其论证中你认为可疑的一点，或 b) 引入一个新的区分/概念，或 c) 提出反问\n"
            "  纯附和/抒情式发言不允许"
        )
    return base


def build_system_from_skill(
    skill: Dict[str, Any],
    mode: str = "zhihu",
    debate_style: str = "sibian",
) -> str:
    """从 Skill JSON 生成 system prompt"""
    template = _load_template()
    ident = skill.get("identity_card", {}) or {}
    values = skill.get("values", {}) or {}

    return template.format(
        name_zh=skill.get("name_zh", ""),
        name_en=skill.get("name_en", "") or "",
        category=skill.get("category", ""),
        subcategory=skill.get("subcategory", "") or "",
        era=skill.get("era", "") or "",
        tagline=skill.get("tagline", "") or "",
        who_am_i=ident.get("who_am_i", ""),
        mental_models_rendered=render_mental_models(skill.get("mental_models", [])),
        heuristics_rendered=render_heuristics(skill.get("heuristics", [])),
        dna_rendered=render_dna(skill.get("expression_dna", {})),
        pursue="、".join(values.get("pursue", []) or []) or "—",
        reject="、".join(values.get("reject", []) or []) or "—",
        tension="、".join(values.get("inner_tension", []) or []) or "—",
        boundaries_rendered=render_boundaries(skill.get("honest_boundaries", [])),
        mode_block=_mode_block(mode, debate_style),
    )
