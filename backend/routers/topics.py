"""问题/命题 API（问题广场）"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, func
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from typing import Optional, List

from ..auth.deps import get_current_user, get_current_user_optional
from ..database import get_db
from ..models import Debate, Topic, User

router = APIRouter()


class TopicCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    proposition: str = Field(min_length=1)
    category: Optional[str] = None


def _topic_to_dict(t: Topic, debate_count: Optional[int] = None) -> dict:
    return {
        "id": t.id,
        "title": t.title,
        "proposition": t.proposition,
        "category": t.category,
        "author_user_id": t.author_user_id,
        "is_preset": bool(t.is_preset),
        "debate_count": debate_count
        if debate_count is not None
        else (t.debate_count or 0),
        "follow_count": t.follow_count or 0,
        "created_at": t.created_at.isoformat() if t.created_at else None,
    }


@router.post("")
def create_topic(
    payload: TopicCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    t = Topic(
        title=payload.title.strip(),
        proposition=payload.proposition.strip(),
        category=(payload.category or "").strip() or None,
        author_user_id=user.id,
        is_preset=False,
    )
    db.add(t)
    db.commit()
    db.refresh(t)
    return _topic_to_dict(t)


@router.get("")
def list_topics(
    sort: str = "latest",
    q: Optional[str] = None,
    limit: int = 50,
    db: Session = Depends(get_db),
):
    """问题广场列表：支持 latest/hot 排序 + 关键词搜索"""
    query = db.query(Topic)
    if q:
        kw = f"%{q}%"
        query = query.filter((Topic.title.like(kw)) | (Topic.proposition.like(kw)))

    # 实时统计 debate_count（使用 topic_id 关联）
    counts = dict(
        db.query(Debate.topic_id, func.count(Debate.id))
        .filter(Debate.topic_id.isnot(None))
        .group_by(Debate.topic_id)
        .all()
    )

    if sort == "hot":
        # 辩论数 + follow
        topics = query.all()
        topics.sort(
            key=lambda t: counts.get(t.id, 0) * 3 + (t.follow_count or 0),
            reverse=True,
        )
        topics = topics[:limit]
    else:
        topics = query.order_by(desc(Topic.created_at)).limit(limit).all()

    return [_topic_to_dict(t, counts.get(t.id, 0)) for t in topics]


@router.get("/{topic_id}")
def get_topic(topic_id: int, db: Session = Depends(get_db)):
    t = db.query(Topic).filter(Topic.id == topic_id).first()
    if not t:
        raise HTTPException(404, "话题不存在")
    count = db.query(Debate).filter(Debate.topic_id == topic_id).count()
    return _topic_to_dict(t, count)


@router.get("/{topic_id}/debates")
def list_topic_debates(
    topic_id: int,
    db: Session = Depends(get_db),
):
    """某话题下的所有辩论"""
    if not db.query(Topic).filter(Topic.id == topic_id).first():
        raise HTTPException(404, "话题不存在")

    from ..models import DebateParticipant

    debates = (
        db.query(Debate)
        .filter(Debate.topic_id == topic_id)
        .order_by(desc(Debate.created_at))
        .all()
    )
    result = []
    for d in debates:
        ids = [p.philosopher_id for p in d.participants]
        result.append(
            {
                "id": d.id,
                "title": d.title,
                "proposition": d.proposition,
                "mode": d.mode,
                "debate_style": d.debate_style,
                "status": d.status,
                "participant_ids": ids,
                "created_at": d.created_at.isoformat() if d.created_at else None,
                "view_count": d.view_count or 0,
                "like_count": d.like_count or 0,
            }
        )
    return result


@router.post("/{topic_id}/follow")
def follow_topic(
    topic_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    t = db.query(Topic).filter(Topic.id == topic_id).first()
    if not t:
        raise HTTPException(404, "话题不存在")
    t.follow_count = (t.follow_count or 0) + 1
    db.commit()
    return {"follow_count": t.follow_count}
