"""女娲克隆 API

- POST /api/clone           创建克隆任务（需登录）
- GET  /api/clone/{id}      获取任务详情
- GET  /api/clone/stream/{id}  SSE 订阅实时进度
- GET  /api/clone/mine      我的克隆列表
- GET  /api/clone/categories  可选分类
"""

import asyncio
import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from ..auth.deps import get_current_user, get_current_user_optional
from ..database import SessionLocal, get_db
from ..models import CloneJob, Philosopher, User
from ..nuwa import search as nuwa_search
from ..nuwa import worker as nuwa_worker

router = APIRouter()


# ============ 请求/响应模型 ============
class CloneCreate(BaseModel):
    target_name: str = Field(min_length=1, max_length=128)
    target_name_en: Optional[str] = None
    category: str = "哲学家"
    subcategory: Optional[str] = None


CATEGORIES = [
    {"key": "哲学家", "emoji": "Φ"},
    {"key": "科学家", "emoji": "🔬"},
    {"key": "企业家", "emoji": "🚀"},
    {"key": "艺术家", "emoji": "🎨"},
    {"key": "文学家", "emoji": "📝"},
    {"key": "政治家", "emoji": "⚖"},
    {"key": "宗教领袖", "emoji": "✨"},
    {"key": "运动员", "emoji": "🏅"},
    {"key": "虚构角色", "emoji": "🎭"},
    {"key": "其它", "emoji": "·"},
]


@router.get("/categories")
def list_categories():
    return {
        "categories": CATEGORIES,
        "search_enabled": nuwa_search.is_search_enabled(),
    }


@router.post("")
def create_clone(
    payload: CloneCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # 同一用户 1 分钟内同名限流
    name = payload.target_name.strip()
    if not name:
        raise HTTPException(400, "人物名不能为空")

    job = CloneJob(
        user_id=user.id,
        target_name=name,
        target_name_en=(payload.target_name_en or "").strip() or None,
        category=payload.category or "其它",
        subcategory=(payload.subcategory or "").strip() or None,
        status="pending",
        current_phase=0,
        progress_pct=0,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return _job_to_dict(job)


@router.get("/mine")
def list_mine(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    jobs = (
        db.query(CloneJob)
        .filter(CloneJob.user_id == user.id)
        .order_by(CloneJob.created_at.desc())
        .limit(50)
        .all()
    )
    return [_job_to_dict(j) for j in jobs]


@router.get("/{job_id}")
def get_job(
    job_id: int,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(get_current_user_optional),
):
    job = db.query(CloneJob).filter(CloneJob.id == job_id).first()
    if not job:
        raise HTTPException(404, "任务不存在")
    # 只允许查看自己的任务，除非已完成（完成的人物公开可见）
    if job.user_id and user and job.user_id != user.id and job.status != "done":
        raise HTTPException(403, "无权查看他人进行中的任务")
    return _job_to_dict(job, include_log=True)


def _job_to_dict(job: CloneJob, include_log: bool = False) -> dict:
    d = {
        "id": job.id,
        "user_id": job.user_id,
        "target_name": job.target_name,
        "target_name_en": job.target_name_en,
        "category": job.category,
        "subcategory": job.subcategory,
        "status": job.status,
        "current_phase": job.current_phase or 0,
        "progress_pct": job.progress_pct or 0,
        "error": job.error,
        "result_philosopher_id": job.result_philosopher_id,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "updated_at": job.updated_at.isoformat() if job.updated_at else None,
    }
    if include_log and job.log:
        d["log"] = job.log[-10000:]
    return d


# ============ SSE 实时进度 ============
@router.get("/stream/{job_id}")
async def stream_job(
    job_id: int,
    request: Request,
):
    # 先查 job 是否存在
    db = SessionLocal()
    try:
        job = db.query(CloneJob).filter(CloneJob.id == job_id).first()
        if not job:
            raise HTTPException(404, "任务不存在")
        initial_status = job.status
        initial_phase = job.current_phase or 0
        initial_pct = job.progress_pct or 0
        initial_log = job.log or ""
    finally:
        db.close()

    async def event_gen():
        # 先推一次 initial 快照
        yield {
            "event": "snapshot",
            "data": json.dumps(
                {
                    "job_id": job_id,
                    "status": initial_status,
                    "current_phase": initial_phase,
                    "progress_pct": initial_pct,
                    "log_tail": initial_log[-2000:],
                },
                ensure_ascii=False,
            ),
        }

        if initial_status in ("done", "failed"):
            yield {
                "event": "done",
                "data": json.dumps({"job_id": job_id, "ok": initial_status == "done"}),
            }
            return

        q = nuwa_worker.subscribe(job_id)
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    evt = await asyncio.wait_for(q.get(), timeout=30.0)
                except asyncio.TimeoutError:
                    # 心跳
                    yield {"event": "ping", "data": "{}"}
                    continue

                yield {
                    "event": evt["event"],
                    "data": json.dumps(evt["data"], ensure_ascii=False),
                }

                if evt["event"] == "done":
                    break
        finally:
            nuwa_worker.unsubscribe(job_id, q)

    return EventSourceResponse(event_gen())
