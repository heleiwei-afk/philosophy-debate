"""知乎评论 API

用户评论答案 → 该答案的哲学家作者必须回复（流式）
- 每场辩论 AI 回复 ≤ 20 次
- 用户与同一答案的评论间隔 ≥ 30s
- 嵌套深度 ≤ 3
"""

import asyncio
import json
from datetime import datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from ..ai_client import stream_chat
from ..auth.deps import get_current_user, get_current_user_optional
from ..database import SessionLocal, get_db
from ..models import Comment, Debate, Message, Philosopher, User
from ..prompt_builder import build_system_prompt

router = APIRouter()

MAX_AI_REPLIES_PER_DEBATE = 20
USER_COMMENT_COOLDOWN_SEC = 30
MAX_NEST_DEPTH = 2  # 0 / 1 / 2，共 3 层


class CommentCreate(BaseModel):
    debate_id: int
    message_id: int  # 被评论的答案
    parent_comment_id: Optional[int] = None
    content: str = Field(min_length=1, max_length=2000)


def _philo_dict(p: Philosopher) -> dict:
    return {
        "id": p.id,
        "name_zh": p.name_zh,
        "name_en": p.name_en,
        "avatar_emoji": p.avatar_emoji,
        "avatar_text": p.avatar_text,
        "color": p.color,
        "category": p.category,
        "era": p.era,
    }


def _comment_to_dict(
    c: Comment, philo: Optional[dict] = None, user_map: Optional[dict] = None
) -> dict:
    d = {
        "id": c.id,
        "debate_id": c.debate_id,
        "message_id": c.message_id,
        "parent_comment_id": c.parent_comment_id,
        "sender_type": c.sender_type,
        "user_id": c.user_id,
        "philosopher_id": c.philosopher_id,
        "content": c.content,
        "depth": c.depth or 0,
        "created_at": c.created_at.isoformat() if c.created_at else None,
    }
    if c.sender_type == "philo" and philo:
        d["philosopher"] = philo
    if c.sender_type == "user" and user_map and c.user_id in user_map:
        d["user"] = user_map[c.user_id]
    return d


@router.get("/debate/{debate_id}")
def list_comments(
    debate_id: int,
    db: Session = Depends(get_db),
):
    """列出某辩论的所有评论（按 message_id 和时间排序）"""
    comments = (
        db.query(Comment)
        .filter(Comment.debate_id == debate_id)
        .order_by(Comment.message_id, Comment.id)
        .all()
    )
    # 预加载相关用户 / 哲学家
    user_ids = {c.user_id for c in comments if c.user_id}
    philo_ids = {c.philosopher_id for c in comments if c.philosopher_id}
    users = (
        {
            u.id: {
                "id": u.id,
                "username": u.username,
                "display_name": u.display_name,
                "avatar_emoji": u.avatar_emoji,
                "avatar_color": u.avatar_color,
            }
            for u in db.query(User).filter(User.id.in_(user_ids)).all()
        }
        if user_ids
        else {}
    )
    philos = (
        {
            p.id: _philo_dict(p)
            for p in db.query(Philosopher).filter(Philosopher.id.in_(philo_ids)).all()
        }
        if philo_ids
        else {}
    )

    return [_comment_to_dict(c, philos.get(c.philosopher_id), users) for c in comments]


@router.post("")
async def create_comment(
    payload: CommentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """发评论：立即返回评论 id，AI 哲学家回复通过 SSE 推送"""
    debate = db.query(Debate).filter(Debate.id == payload.debate_id).first()
    if not debate:
        raise HTTPException(404, "辩论不存在")
    if debate.mode != "zhihu":
        raise HTTPException(400, "仅知乎模式支持评论")

    message = db.query(Message).filter(Message.id == payload.message_id).first()
    if not message or message.debate_id != debate.id:
        raise HTTPException(404, "答案不存在或不属于此辩论")

    # 父评论 & 深度
    depth = 0
    parent = None
    if payload.parent_comment_id:
        parent = (
            db.query(Comment).filter(Comment.id == payload.parent_comment_id).first()
        )
        if not parent or parent.debate_id != debate.id:
            raise HTTPException(400, "父评论无效")
        depth = (parent.depth or 0) + 1
        if depth > MAX_NEST_DEPTH:
            raise HTTPException(400, f"嵌套深度超过 {MAX_NEST_DEPTH + 1} 层")

    # 用户冷却：同一用户对同一 message 30 秒内只能发一条
    cooldown_ago = datetime.utcnow() - timedelta(seconds=USER_COMMENT_COOLDOWN_SEC)
    recent = (
        db.query(Comment)
        .filter(
            Comment.debate_id == debate.id,
            Comment.message_id == payload.message_id,
            Comment.user_id == user.id,
            Comment.sender_type == "user",
            Comment.created_at >= cooldown_ago,
        )
        .first()
    )
    if recent:
        raise HTTPException(429, f"请 {USER_COMMENT_COOLDOWN_SEC} 秒后再评论")

    # 检查总 AI 回复数
    ai_reply_count = (
        db.query(Comment)
        .filter(Comment.debate_id == debate.id, Comment.sender_type == "philo")
        .count()
    )
    will_trigger_ai = ai_reply_count < MAX_AI_REPLIES_PER_DEBATE

    # 插入用户评论
    c = Comment(
        debate_id=debate.id,
        message_id=payload.message_id,
        parent_comment_id=payload.parent_comment_id,
        sender_type="user",
        user_id=user.id,
        content=payload.content.strip(),
        depth=depth,
    )
    db.add(c)
    db.commit()
    db.refresh(c)

    return {
        "comment": _comment_to_dict(
            c,
            None,
            {
                user.id: {
                    "id": user.id,
                    "username": user.username,
                    "display_name": user.display_name,
                    "avatar_emoji": user.avatar_emoji,
                    "avatar_color": user.avatar_color,
                }
            },
        ),
        "ai_reply_will_trigger": will_trigger_ai,
        "ai_replies_used": ai_reply_count,
        "ai_replies_limit": MAX_AI_REPLIES_PER_DEBATE,
    }


@router.get("/stream/{comment_id}/reply")
async def stream_ai_reply(comment_id: int, request: Request):
    """对一条用户评论，让被评答案的作者哲学家流式回复。"""
    db = SessionLocal()
    try:
        c = db.query(Comment).filter(Comment.id == comment_id).first()
        if not c:
            raise HTTPException(404, "评论不存在")
        if c.sender_type != "user":
            raise HTTPException(400, "只能触发用户评论的 AI 回复")

        # 已有回复，直接返回
        existing = (
            db.query(Comment)
            .filter(
                Comment.parent_comment_id == c.id,
                Comment.sender_type == "philo",
            )
            .first()
        )
        if existing:

            async def replay():
                yield {
                    "event": "start",
                    "data": json.dumps({"comment_id": existing.id, "replay": True}),
                }
                yield {
                    "event": "delta",
                    "data": json.dumps({"delta": existing.content}, ensure_ascii=False),
                }
                yield {
                    "event": "done",
                    "data": json.dumps(
                        {"comment_id": existing.id, "content": existing.content},
                        ensure_ascii=False,
                    ),
                }

            return EventSourceResponse(replay())

        # 检查 AI 次数上限
        ai_reply_count = (
            db.query(Comment)
            .filter(Comment.debate_id == c.debate_id, Comment.sender_type == "philo")
            .count()
        )
        if ai_reply_count >= MAX_AI_REPLIES_PER_DEBATE:

            async def denied():
                yield {
                    "event": "denied",
                    "data": json.dumps(
                        {
                            "message": f"此辩论的 AI 回复已达上限 {MAX_AI_REPLIES_PER_DEBATE} 次，无法继续触发"
                        },
                        ensure_ascii=False,
                    ),
                }

            return EventSourceResponse(denied())

        # 组装上下文
        msg = db.query(Message).filter(Message.id == c.message_id).first()
        philo = (
            db.query(Philosopher).filter(Philosopher.id == msg.philosopher_id).first()
        )
        debate = db.query(Debate).filter(Debate.id == c.debate_id).first()

        # 上游评论链（parent 链）
        parent_chain = []
        p = c
        while p.parent_comment_id:
            p = db.query(Comment).filter(Comment.id == p.parent_comment_id).first()
            if not p:
                break
            parent_chain.append(p)
        parent_chain.reverse()

        # 用户信息（parent_chain 中需要）
        user_ids = {pc.user_id for pc in parent_chain + [c] if pc.user_id}
        users = {u.id: u for u in db.query(User).filter(User.id.in_(user_ids)).all()}

        philo_dict = {
            "id": philo.id,
            "name_zh": philo.name_zh,
            "name_en": philo.name_en,
            "era": philo.era,
            "school": philo.school,
            "bio": philo.bio,
            "style_tone": philo.style_tone,
            "core_ideas": list(philo.core_ideas or []),
            "famous_quotes": list(philo.famous_quotes or []),
            "skill_json": dict(philo.skill_json) if philo.skill_json else None,
        }
        original_answer = msg.content
        proposition = debate.proposition
        user_question = c.content
        history_lines = []
        for pc in parent_chain:
            if pc.sender_type == "user":
                un = users.get(pc.user_id)
                name = (un.display_name or un.username) if un else "读者"
                history_lines.append(f"【{name}】：{pc.content}")
            else:
                history_lines.append(f"【{philo.name_zh}】：{pc.content}")
    finally:
        db.close()

    # 构造 system + user prompt（用女娲 skill 或 legacy）
    sys_prompt = build_system_prompt(philo_dict, mode="zhihu", debate_style="normal")
    user_prompt = (
        f"本场辩论的命题是：\n「{proposition}」\n\n"
        f"你之前给出的答案是：\n「{original_answer}」\n\n"
        + (
            "此前评论区的对话：\n" + "\n".join(history_lines) + "\n\n"
            if history_lines
            else ""
        )
        + f"现在读者提问：\n「{user_question}」\n\n"
        + "请以你本人的视角回复这位读者的评论。要求：\n"
        + "- 字数 80-180 字，语气自然平和\n"
        + "- 可以承认自己原答案的不足、也可以坚持并进一步论证\n"
        + "- 不要重复原答案的大段内容，聚焦在用户新提的点上\n"
        + "- 直接输出回复内容本身，不要署名、不要自我介绍"
    )

    async def event_gen():
        yield {
            "event": "start",
            "data": json.dumps({"comment_id": comment_id}, ensure_ascii=False),
        }

        buffer = []
        try:
            async for token in stream_chat(sys_prompt, user_prompt, temperature=0.85):
                buffer.append(token)
                yield {
                    "event": "delta",
                    "data": json.dumps({"delta": token}, ensure_ascii=False),
                }
                if await request.is_disconnected():
                    break
        except Exception as e:
            err = f"[AI 回复失败：{type(e).__name__}: {str(e)[:150]}]"
            buffer.append(err)
            yield {
                "event": "delta",
                "data": json.dumps({"delta": err}, ensure_ascii=False),
            }

        content = "".join(buffer).strip()

        # 持久化
        db2 = SessionLocal()
        try:
            reply = Comment(
                debate_id=c.debate_id,
                message_id=c.message_id,
                parent_comment_id=c.id,
                sender_type="philo",
                philosopher_id=msg.philosopher_id if msg else None,
                content=content,
                depth=min((c.depth or 0) + 1, MAX_NEST_DEPTH),
            )
            db2.add(reply)
            db2.commit()
            db2.refresh(reply)
            reply_id = reply.id
        finally:
            db2.close()

        yield {
            "event": "done",
            "data": json.dumps(
                {"comment_id": reply_id, "content": content}, ensure_ascii=False
            ),
        }

    return EventSourceResponse(event_gen())
