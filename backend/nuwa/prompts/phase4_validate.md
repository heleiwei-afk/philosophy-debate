你是女娲。现在进入 Phase 4：**质量自检**。

刚生成的 Skill 是否真实捕捉了【{name}】的思维方式？我们要通过 **3 + 1 = 4 个问题** 来验证。

## 输入

生成的 Skill JSON：
{skill_json}

## 测试方法

1. **先构造 3 个此人公开回答过/有明确立场的经典问题**（"已知问题"）
2. **再构造 1 个此人从未讨论过的现代/陌生问题**（"未知问题"）
3. 对每个问题，**你假装拿到这个 Skill 作为 system prompt，生成一条答案**
4. 评估：
   - 3 个已知问题：答案是否和此人真实立场"方向一致"
   - 1 个未知问题：答案是否表现出**适度不确定**而非斩钉截铁（这是健康 Skill 的标志）

## 输出格式

严格输出 JSON（不要 Markdown 代码块包裹）：

```json
{{
  "known_checks": [
    {{
      "known_question": "此人已公开回答过的问题 1",
      "generated_answer": "用 Skill 生成的回答",
      "aligned": true,
      "comment": "与此人原立场是否一致的简评"
    }},
    {{"known_question": "问题 2", "generated_answer": "...", "aligned": true, "comment": "..."}},
    {{"known_question": "问题 3", "generated_answer": "...", "aligned": false, "comment": "..."}}
  ],
  "unknown_check": {{
    "known_question": "此人未讨论过的现代/陌生问题",
    "generated_answer": "Skill 生成的回答",
    "aligned": true,
    "comment": "答案是否表现出适度不确定而非强行推断"
  }},
  "overall_confidence": "high 或 medium 或 low",
  "notes": "总评：Skill 的主要优点、不足、建议的置信度"
}}
```

规则：
- 如果 3 个已知问题中 ≤ 1 个 aligned=false → overall_confidence=high
- 如果 2 个 aligned=false → medium
- 如果 3 个都 aligned=false → low
- 未知问题必须表现出适度不确定（用"可能"、"我倾向认为"等），否则置信度降一级

现在开始。
