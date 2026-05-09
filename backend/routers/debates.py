"""辩论 CRUD"""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session

from ..auth.deps import get_current_user, get_current_user_optional
from ..database import get_db
from ..models import Debate, DebateParticipant, Message, User, UserMessage
from ..schemas import DebateBrief, DebateCreate, DebateDetail, MessageOut

router = APIRouter()

MAX_USER_MESSAGES_PER_DEBATE = 10


def _brief(d: Debate) -> DebateBrief:
    out = DebateBrief.model_validate(d)
    out.participant_ids = [p.philosopher_id for p in d.participants]
    return out


@router.post("", response_model=DebateBrief)
def create_debate(
    payload: DebateCreate,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    if payload.mode not in ("zhihu", "chat"):
        raise HTTPException(400, "mode must be zhihu or chat")
    if not payload.participant_ids:
        raise HTTPException(400, "participant_ids cannot be empty")
    if payload.debate_style not in ("normal", "sibian"):
        payload.debate_style = "sibian"

    debate = Debate(
        title=payload.title.strip() or payload.proposition[:30],
        proposition=payload.proposition.strip(),
        mode=payload.mode,
        debate_style=payload.debate_style,
        topic_id=payload.topic_id,
        author_user_id=user.id if user else None,
        status="pending",
    )
    db.add(debate)
    db.flush()

    for i, pid in enumerate(payload.participant_ids):
        db.add(
            DebateParticipant(
                debate_id=debate.id,
                philosopher_id=pid,
                seat_index=i,
            )
        )

    db.commit()
    db.refresh(debate)
    return _brief(debate)


@router.get("", response_model=list[DebateBrief])
def list_debates(
    sort: str = "latest",
    limit: int = 30,
    mode: Optional[str] = None,
    author_user_id: Optional[int] = None,
    db: Session = Depends(get_db),
):
    q = db.query(Debate)
    if mode in ("zhihu", "chat"):
        q = q.filter(Debate.mode == mode)
    if author_user_id is not None:
        q = q.filter(Debate.author_user_id == author_user_id)
    if sort == "hot":
        q = q.order_by(desc(Debate.view_count + Debate.like_count * 3))
    else:
        q = q.order_by(desc(Debate.created_at))
    debates = q.limit(limit).all()
    return [_brief(d) for d in debates]


@router.get("/{debate_id}", response_model=DebateDetail)
def get_debate(debate_id: int, db: Session = Depends(get_db)):
    debate = db.query(Debate).filter(Debate.id == debate_id).first()
    if not debate:
        raise HTTPException(404, "debate not found")
    debate.view_count = (debate.view_count or 0) + 1
    db.commit()
    db.refresh(debate)

    out = DebateDetail.model_validate(debate)
    out.participant_ids = [p.philosopher_id for p in debate.participants]
    out.messages = [MessageOut.model_validate(m) for m in debate.messages]
    return out


@router.get("/{debate_id}/user-messages")
def list_user_messages(debate_id: int, db: Session = Depends(get_db)):
    rows = (
        db.query(UserMessage)
        .filter(UserMessage.debate_id == debate_id)
        .order_by(UserMessage.order_index)
        .all()
    )
    user_ids = {r.user_id for r in rows}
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
    return [
        {
            "id": r.id,
            "user_id": r.user_id,
            "content": r.content,
            "mentions": list(r.mentions or []),
            "order_index": r.order_index,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "user": users.get(r.user_id),
        }
        for r in rows
    ]


class UserMentionCreate(BaseModel):
    content: str = Field(min_length=1, max_length=1000)
    mentions: List[int] = []


@router.post("/{debate_id}/mention")
def create_user_mention(
    debate_id: int,
    payload: UserMentionCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    debate = db.query(Debate).filter(Debate.id == debate_id).first()
    if not debate:
        raise HTTPException(404, "debate not found")
    if debate.mode != "chat":
        raise HTTPException(400, "仅群聊模式支持 @ 追问")

    # 限数量
    existing = db.query(UserMessage).filter(UserMessage.debate_id == debate_id).count()
    if existing >= MAX_USER_MESSAGES_PER_DEBATE:
        raise HTTPException(
            429, f"每场辩论最多 {MAX_USER_MESSAGES_PER_DEBATE} 条用户消息"
        )

    # 校验 @ 的哲学家是本场参与者
    part_ids = {
        p.philosopher_id
        for p in db.query(DebateParticipant)
        .filter(DebateParticipant.debate_id == debate_id)
        .all()
    }
    valid_mentions = [mid for mid in payload.mentions if mid in part_ids]

    # order_index：所有 messages + user_messages 中最大 +1
    max_order = 0
    mx = (
        db.query(Message)
        .filter(Message.debate_id == debate_id)
        .order_by(Message.order_index.desc())
        .first()
    )
    if mx:
        max_order = max(max_order, mx.order_index or 0)
    ux = (
        db.query(UserMessage)
        .filter(UserMessage.debate_id == debate_id)
        .order_by(UserMessage.order_index.desc())
        .first()
    )
    if ux:
        max_order = max(max_order, ux.order_index or 0)

    um = UserMessage(
        debate_id=debate_id,
        user_id=user.id,
        content=payload.content.strip(),
        mentions=valid_mentions,
        order_index=max_order + 1,
    )
    db.add(um)
    db.commit()
    db.refresh(um)
    return {
        "id": um.id,
        "content": um.content,
        "mentions": valid_mentions,
        "order_index": um.order_index,
        "created_at": um.created_at.isoformat() if um.created_at else None,
    }


@router.post("/{debate_id}/like")
def like_debate(debate_id: int, db: Session = Depends(get_db)):
    debate = db.query(Debate).filter(Debate.id == debate_id).first()
    if not debate:
        raise HTTPException(404, "debate not found")
    debate.like_count = (debate.like_count or 0) + 1
    db.commit()
    return {"like_count": debate.like_count}
