"""管理员接口

- 重造预置哲学家（系统任务，最小侵入更新原记录）
- 查看队列状态
- 暂停 / 恢复 / 重试

鉴权：仅 is_admin=True 用户可调用
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

from ..auth.deps import get_current_user
from ..database import get_db
from ..models import CloneJob, Philosopher, User

router = APIRouter()


def require_admin(user: User = Depends(get_current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(403, "需要管理员权限")
    return user


# ============ 内部 helper：可被 main.py lifespan 调用 ============
def _enqueue_all_unbuilt(limit: Optional[int] = None) -> int:
    """把所有 is_preset=True AND skill_version=0 且没有进行中任务的哲学家排队。
    返回排队数量。
    """
    from ..database import SessionLocal

    db = SessionLocal()
    try:
        # 已经有进行中任务的 philosopher_id（避免重复排队）
        in_progress_ids = {
            row[0]
            for row in db.query(CloneJob.target_philosopher_id)
            .filter(
                CloneJob.target_philosopher_id.isnot(None),
                CloneJob.status.in_(["pending", "running", "paused"]),
            )
            .all()
        }

        q = (
            db.query(Philosopher)
            .filter(
                Philosopher.is_preset == True,
                (Philosopher.skill_version == None) | (Philosopher.skill_version == 0),  # noqa
            )
            .order_by(Philosopher.id)
        )
        philos = q.all()
        philos = [p for p in philos if p.id not in in_progress_ids]

        if limit:
            philos = philos[:limit]

        n = 0
        for p in philos:
            db.add(
                CloneJob(
                    user_id=None,
                    target_name=p.name_zh,
                    target_name_en=p.name_en,
                    category=p.category or "哲学家",
                    subcategory=p.subcategory or p.school,
                    target_philosopher_id=p.id,
                    status="pending",
                )
            )
            n += 1
        db.commit()
        return n
    finally:
        db.close()


# ============ HTTP 接口 ============
class RebuildAllPayload(BaseModel):
    limit: Optional[int] = None


@router.post("/rebuild-all")
def rebuild_all(
    payload: RebuildAllPayload,
    _admin: User = Depends(require_admin),
):
    n = _enqueue_all_unbuilt(payload.limit)
    return {"enqueued": n, "limit": payload.limit}


@router.post("/rebuild-one/{philo_id}")
def rebuild_one(
    philo_id: int,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    p = db.query(Philosopher).filter(Philosopher.id == philo_id).first()
    if not p:
        raise HTTPException(404, "哲学家不存在")

    # 检查是否有进行中任务
    in_prog = (
        db.query(CloneJob)
        .filter(
            CloneJob.target_philosopher_id == philo_id,
            CloneJob.status.in_(["pending", "running", "paused"]),
        )
        .first()
    )
    if in_prog:
        return {
            "job_id": in_prog.id,
            "status": in_prog.status,
            "message": "已有进行中任务",
        }

    job = CloneJob(
        user_id=None,
        target_name=p.name_zh,
        target_name_en=p.name_en,
        category=p.category or "哲学家",
        subcategory=p.subcategory or p.school,
        target_philosopher_id=p.id,
        status="pending",
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return {"job_id": job.id, "status": "queued", "philosopher": p.name_zh}


@router.get("/rebuild-status")
def rebuild_status(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    total_preset = db.query(Philosopher).filter(Philosopher.is_preset == True).count()
    ready = (
        db.query(Philosopher)
        .filter(
            Philosopher.is_preset == True,
            Philosopher.skill_version != None,  # noqa
            Philosopher.skill_version > 0,
        )
        .count()
    )

    # 系统任务的状态分布
    counts = dict(
        db.query(CloneJob.status, func.count(CloneJob.id))
        .filter(CloneJob.user_id == None)  # noqa
        .group_by(CloneJob.status)
        .all()
    )

    recent = (
        db.query(CloneJob)
        .filter(CloneJob.user_id == None)  # noqa
        .order_by(desc(CloneJob.updated_at))
        .limit(20)
        .all()
    )

    return {
        "total_preset": total_preset,
        "ready": ready,
        "queued": counts.get("pending", 0),
        "running": counts.get("running", 0),
        "paused": counts.get("paused", 0),
        "done": counts.get("done", 0),
        "failed": counts.get("failed", 0),
        "recent_jobs": [
            {
                "id": j.id,
                "target_name": j.target_name,
                "target_philosopher_id": j.target_philosopher_id,
                "status": j.status,
                "current_phase": j.current_phase or 0,
                "progress_pct": j.progress_pct or 0,
                "error": j.error,
                "updated_at": j.updated_at.isoformat() if j.updated_at else None,
            }
            for j in recent
        ],
    }


@router.post("/rebuild-pause")
def rebuild_pause(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    n = (
        db.query(CloneJob)
        .filter(CloneJob.user_id == None, CloneJob.status == "pending")  # noqa
        .update({"status": "paused"})
    )
    db.commit()
    return {"paused": n}


@router.post("/rebuild-resume")
def rebuild_resume(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    n = (
        db.query(CloneJob)
        .filter(CloneJob.user_id == None, CloneJob.status == "paused")  # noqa
        .update({"status": "pending"})
    )
    db.commit()
    return {"resumed": n}


@router.post("/rebuild-reset-failed")
def rebuild_reset_failed(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    n = (
        db.query(CloneJob)
        .filter(CloneJob.user_id == None, CloneJob.status == "failed")  # noqa
        .update(
            {"status": "pending", "error": None, "current_phase": 0, "progress_pct": 0}
        )
    )
    db.commit()
    return {"reset": n}
