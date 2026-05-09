"""个人中心 API：聚合用户的辩论/问题/克隆/评论"""

from fastapi import APIRouter, Depends
from sqlalchemy import desc
from sqlalchemy.orm import Session

from ..auth.deps import get_current_user
from ..database import get_db
from ..models import CloneJob, Comment, Debate, DebateParticipant, Topic, User

router = APIRouter()


@router.get("/summary")
def summary(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    debates_n = db.query(Debate).filter(Debate.author_user_id == user.id).count()
    topics_n = db.query(Topic).filter(Topic.author_user_id == user.id).count()
    clones_n = (
        db.query(CloneJob)
        .filter(CloneJob.user_id == user.id, CloneJob.status == "done")
        .count()
    )
    comments_n = db.query(Comment).filter(Comment.user_id == user.id).count()

    return {
        "user": {
            "id": user.id,
            "username": user.username,
            "display_name": user.display_name,
            "avatar_emoji": user.avatar_emoji,
            "avatar_color": user.avatar_color,
            "created_at": user.created_at.isoformat() if user.created_at else None,
        },
        "stats": {
            "debates": debates_n,
            "topics": topics_n,
            "clones": clones_n,
            "comments": comments_n,
        },
    }


@router.get("/debates")
def my_debates(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(Debate)
        .filter(Debate.author_user_id == user.id)
        .order_by(desc(Debate.created_at))
        .limit(100)
        .all()
    )
    out = []
    for d in rows:
        pids = [p.philosopher_id for p in d.participants]
        out.append(
            {
                "id": d.id,
                "title": d.title,
                "proposition": d.proposition,
                "mode": d.mode,
                "status": d.status,
                "participant_ids": pids,
                "view_count": d.view_count or 0,
                "like_count": d.like_count or 0,
                "created_at": d.created_at.isoformat() if d.created_at else None,
            }
        )
    return out


@router.get("/topics")
def my_topics(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    from sqlalchemy import func

    counts = dict(
        db.query(Debate.topic_id, func.count(Debate.id))
        .filter(Debate.topic_id.isnot(None))
        .group_by(Debate.topic_id)
        .all()
    )
    rows = (
        db.query(Topic)
        .filter(Topic.author_user_id == user.id)
        .order_by(desc(Topic.created_at))
        .limit(100)
        .all()
    )
    return [
        {
            "id": t.id,
            "title": t.title,
            "proposition": t.proposition,
            "category": t.category,
            "debate_count": counts.get(t.id, 0),
            "follow_count": t.follow_count or 0,
            "created_at": t.created_at.isoformat() if t.created_at else None,
        }
        for t in rows
    ]


@router.get("/comments")
def my_comments(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(Comment)
        .filter(Comment.user_id == user.id, Comment.sender_type == "user")
        .order_by(desc(Comment.created_at))
        .limit(100)
        .all()
    )
    return [
        {
            "id": c.id,
            "debate_id": c.debate_id,
            "message_id": c.message_id,
            "content": c.content,
            "created_at": c.created_at.isoformat() if c.created_at else None,
        }
        for c in rows
    ]
