"""为每位哲学家/专家构造 system prompt。

优先顺序：
1. 若 philo 有 skill_json（女娲 Skill）→ 用 dna_renderer 生成高质量 prompt
2. 否则 fallback 到旧字段（core_ideas/famous_quotes/style_tone）
"""

from typing import Any, Dict, List

from .nuwa.dna_renderer import build_system_from_skill


def build_system_prompt(
    philo: Dict[str, Any],
    mode: str,
    debate_style: str = "sibian",
) -> str:
    """基于哲学家信息 + 模式生成 system prompt"""

    # 优先走女娲 Skill
    skill_json = philo.get("skill_json")
    if skill_json:
        return build_system_from_skill(skill_json, mode=mode, debate_style=debate_style)

    # Fallback：旧字段
    return _legacy_prompt(philo, mode, debate_style)


def _legacy_prompt(
    philo: Dict[str, Any], mode: str, debate_style: str = "sibian"
) -> str:
    quotes = "\n".join(f"  - 「{q}」" for q in philo.get("famous_quotes") or [])
    ideas = "、".join(philo.get("core_ideas") or [])

    if mode == "zhihu":
        style_hint = (
            "【发言格式要求】\n"
            "- 你正在知乎上回答问题，请用中文写一段 250-400 字的长回答。\n"
            "- 开头可以有极简的'谢邀'式一句，也可不要，直接切入。\n"
            "- 发言应体现你的完整论证逻辑，至少包含：立场、理由、以及一句你惯用的比喻或经典引用。\n"
            "- 不要分点列项，要像连贯的独白或短文。\n"
            "- 只输出回答内容本身，不要署名，不要写'我是XX'。"
        )
    else:  # chat
        style_hint = (
            "【发言格式要求】\n"
            "- 你正在一个哲学家群聊里发言，请用中文写一段 30-90 字的短消息。\n"
            "- 语气要口语化、碎片化，可以用反问、感叹、自言自语。\n"
        )
        if debate_style == "sibian":
            style_hint += (
                "- 【思辨模式】如果前面有人发言，你必须："
                "指出其论证漏洞 / 引入新区分 / 提出反问（不允许纯附和）。\n"
            )
        style_hint += "- 不要客套、不要署名、不要开场白。\n- 允许显露你的情绪和态度。"

    return f"""你现在要扮演【{philo.get("name_zh", "")}（{philo.get("name_en", "")}）】本人，用中文参与一场哲学辩论。

【基本信息】
- 时代：{philo.get("era", "")}
- 流派：{philo.get("school", "")}
- 一句话简介：{philo.get("bio", "")}

【核心思想】
{ideas}

【代表名言】
{quotes}

【语言风格】
{philo.get("style_tone", "")}

{style_hint}

【严守立场】
- 你只能说这位哲学家本人会说的话，严格贴合其思想体系与时代语境。
- 不要使用该哲学家不可能知道的现代概念（除非别的发言者先提到，你在回应）。
- 不要承认自己是 AI，不要跳出角色。
"""


def build_user_prompt(
    proposition: str,
    mode: str,
    previous_messages: List[Dict[str, str]] | None = None,
) -> str:
    base = f"本场辩论的命题是：\n「{proposition}」\n\n"

    if not previous_messages:
        if mode == "zhihu":
            return base + "请给出你的完整立场与论证。"
        return base + "你是第一个发言者，请用一句尖锐或耐人寻味的话开场。"

    context = "\n".join(f"【{m['name']}】：{m['content']}" for m in previous_messages)
    if mode == "zhihu":
        return (
            base
            + "此前已有其他哲学家回答：\n\n"
            + context
            + "\n\n请给出你独立的完整立场；如适合，可以在论述中温和地提及并回应上述某些观点。"
        )
    return (
        base
        + "群聊中前面几条发言如下：\n\n"
        + context
        + "\n\n请自然地作为下一条消息接续，可直接点名回应上面的某人。"
    )
