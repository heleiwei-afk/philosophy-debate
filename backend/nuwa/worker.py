"""女娲后台任务 worker

设计：
- 启动时把 status='running' 的任务重置为 'pending'（防止上次崩溃残留）
- 主循环按 NUWA_CONCURRENCY 取 pending 任务执行
- 任务进度通过 _job_subscribers 广播给 SSE 订阅者
- 任务完成后写入 philosophers 表（is_preset=False, created_by_user_id=...）
"""

import asyncio
import json
import traceback
from datetime import datetime
from typing import Any, Dict, Optional, Set

from sqlalchemy.orm import Session

from ..config import settings
from ..database import SessionLocal
from ..models import CloneJob, Philosopher
from .engine import clone_person, skill_to_markdown


# ============ 内存订阅 ============
# job_id -> set of asyncio.Queue
_subscribers: Dict[int, Set[asyncio.Queue]] = {}


def subscribe(job_id: int) -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue(maxsize=200)
    _subscribers.setdefault(job_id, set()).add(q)
    return q


def unsubscribe(job_id: int, q: asyncio.Queue):
    if job_id in _subscribers and q in _subscribers[job_id]:
        _subscribers[job_id].discard(q)
        if not _subscribers[job_id]:
            del _subscribers[job_id]


async def _broadcast(job_id: int, evt: Dict[str, Any]):
    if job_id not in _subscribers:
        return
    dead = []
    for q in list(_subscribers[job_id]):
        try:
            q.put_nowait(evt)
        except asyncio.QueueFull:
            dead.append(q)
    for q in dead:
        unsubscribe(job_id, q)


# ============ DB helpers ============
def _update_job(job_id: int, **fields):
    db = SessionLocal()
    try:
        job = db.query(CloneJob).filter(CloneJob.id == job_id).first()
        if not job:
            return
        for k, v in fields.items():
            setattr(job, k, v)
        job.updated_at = datetime.utcnow()
        db.commit()
    finally:
        db.close()


def _append_log(job_id: int, line: str):
    db = SessionLocal()
    try:
        job = db.query(CloneJob).filter(CloneJob.id == job_id).first()
        if not job:
            return
        prefix = job.log or ""
        ts = datetime.utcnow().strftime("%H:%M:%S")
        job.log = (prefix + f"[{ts}] {line}\n")[-50000:]
        job.updated_at = datetime.utcnow()
        db.commit()
    finally:
        db.close()


def _save_skill_as_philosopher(
    job: CloneJob,
    skill: Dict[str, Any],
    db: Session,
) -> Philosopher:
    """把 Skill 写入 philosophers 表。

    两种模式：
    1. 系统重造 (job.target_philosopher_id 非空)：最小侵入更新原行
    2. 用户克隆 (target_philosopher_id 为空)：新建一行
    """
    name_zh = skill.get("name_zh", job.target_name)
    md = skill_to_markdown(skill)

    # ============ 模式 1：系统重造（最小侵入更新）============
    if job.target_philosopher_id:
        p = (
            db.query(Philosopher)
            .filter(Philosopher.id == job.target_philosopher_id)
            .first()
        )
        if not p:
            raise ValueError(f"目标哲学家 id={job.target_philosopher_id} 不存在")

        # 必更字段（女娲核心产出）
        p.skill_json = skill
        p.skill_md = md
        p.skill_version = (p.skill_version or 0) + 1
        p.skill_generated_at = datetime.utcnow()
        p.skill_confidence = skill.get("confidence", "medium")

        # 软更字段（仅原值为空才补充，不覆盖人工 seed）
        if not p.era and skill.get("era"):
            p.era = skill["era"]
        if not p.region and skill.get("region"):
            p.region = skill["region"]
        if not p.bio and skill.get("tagline"):
            p.bio = skill["tagline"]
        if not p.subcategory and skill.get("subcategory"):
            p.subcategory = skill["subcategory"]
        if not p.name_en and skill.get("name_en"):
            p.name_en = skill["name_en"]

        # avatar_emoji / color / category / name_zh / school 一概不动

        db.commit()
        db.refresh(p)
        return p

    # ============ 模式 2：用户克隆（新建）============
    # 生成唯一 slug
    base = (skill.get("name_en") or name_zh).lower().strip()
    slug_base = "".join(c if c.isalnum() else "-" for c in base).strip("-") or "philo"
    slug = slug_base
    n = 1
    while db.query(Philosopher).filter(Philosopher.slug == slug).first():
        n += 1
        slug = f"{slug_base}-{n}"

    p = Philosopher(
        slug=slug,
        name_zh=name_zh,
        name_en=skill.get("name_en"),
        category=skill.get("category") or job.category or "其它",
        subcategory=skill.get("subcategory") or job.subcategory or "",
        era=skill.get("era") or "",
        era_year=None,
        region=skill.get("region") or "",
        avatar_emoji=(skill.get("avatar_emoji") or name_zh[0])[:8],
        avatar_text=name_zh[0],
        color=skill.get("color") or "#4a5d8a",
        bio=skill.get("tagline") or "",
        skill_json=skill,
        skill_md=md,
        skill_version=1,
        skill_generated_at=datetime.utcnow(),
        skill_confidence=skill.get("confidence", "medium"),
        is_preset=False,
        created_by_user_id=job.user_id,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


# ============ 单任务执行 ============
async def _run_one_job(job_id: int):
    db = SessionLocal()
    try:
        job = db.query(CloneJob).filter(CloneJob.id == job_id).first()
        if not job or job.status not in ("pending", "running"):
            return

        target_name = job.target_name
        target_name_en = job.target_name_en or ""
        category = job.category or "哲学家"
        subcategory = job.subcategory or ""
    finally:
        db.close()

    _update_job(job_id, status="running", current_phase=0, progress_pct=2)
    await _broadcast(
        job_id, {"event": "start", "data": {"job_id": job_id, "name": target_name}}
    )
    _append_log(job_id, f"开始克隆: {target_name}")

    async def on_event(kind: str, payload: Dict[str, Any]):
        if kind == "phase_start":
            phase = payload.get("phase", 0)
            pct = max(2, min(95, int(phase * 20 + 5)))
            _update_job(job_id, current_phase=phase, progress_pct=pct)
            _append_log(job_id, f"Phase {phase} 开始：{payload.get('title', '')}")
            await _broadcast(job_id, {"event": "phase_start", "data": payload})
        elif kind == "phase_done":
            phase = payload.get("phase", 0)
            pct = max(2, min(95, int(phase * 20 + 18)))
            _update_job(job_id, progress_pct=pct)
            _append_log(job_id, f"Phase {phase} 完成")
            await _broadcast(job_id, {"event": "phase_done", "data": payload})
        elif kind == "log":
            _append_log(job_id, payload.get("message", ""))
            await _broadcast(job_id, {"event": "log", "data": payload})
        elif kind == "done":
            await _broadcast(job_id, {"event": "skill_ready", "data": {}})

    try:
        skill = await clone_person(
            target_name,
            target_name_en,
            category,
            subcategory,
            on_event=on_event,
        )
    except Exception as e:
        traceback.print_exc()
        err = f"{type(e).__name__}: {e}"
        _update_job(job_id, status="failed", error=err, progress_pct=0)
        _append_log(job_id, f"克隆失败：{err}")
        await _broadcast(job_id, {"event": "error", "data": {"message": err}})
        await _broadcast(
            job_id, {"event": "done", "data": {"job_id": job_id, "ok": False}}
        )
        return

    # 保存到 philosophers
    db = SessionLocal()
    try:
        job_row = db.query(CloneJob).filter(CloneJob.id == job_id).first()
        try:
            philo = _save_skill_as_philosopher(job_row, skill, db)
        except Exception as e:
            traceback.print_exc()
            err = f"保存失败 {type(e).__name__}: {e}"
            _update_job(job_id, status="failed", error=err)
            _append_log(job_id, err)
            await _broadcast(job_id, {"event": "error", "data": {"message": err}})
            await _broadcast(
                job_id, {"event": "done", "data": {"job_id": job_id, "ok": False}}
            )
            return

        job_row.status = "done"
        job_row.progress_pct = 100
        job_row.current_phase = 4
        job_row.result_philosopher_id = philo.id
        job_row.phase_results = {"final_skill": skill}
        job_row.updated_at = datetime.utcnow()
        db.commit()

        _append_log(job_id, f"完成！已存入 philosophers id={philo.id}")
    finally:
        db.close()

    await _broadcast(
        job_id,
        {
            "event": "done",
            "data": {"job_id": job_id, "ok": True, "philosopher_id": philo.id},
        },
    )


# ============ Worker 主循环 ============
_worker_task: Optional[asyncio.Task] = None
_running_set: Set[int] = set()


async def _worker_loop():
    """主循环：取 pending 任务跑"""
    while True:
        try:
            db = SessionLocal()
            try:
                # 找 pending 任务
                concurrency = max(1, settings.nuwa_concurrency)
                free_slots = concurrency - len(_running_set)
                if free_slots <= 0:
                    db.close()
                    await asyncio.sleep(2)
                    continue

                pending = (
                    db.query(CloneJob)
                    .filter(CloneJob.status == "pending")
                    .order_by(CloneJob.created_at)
                    .limit(free_slots)
                    .all()
                )
                ids = [j.id for j in pending]
            finally:
                db.close()

            if not ids:
                await asyncio.sleep(3)
                continue

            for jid in ids:
                if jid in _running_set:
                    continue
                _running_set.add(jid)
                asyncio.create_task(_run_with_cleanup(jid))

        except asyncio.CancelledError:
            raise
        except Exception:
            traceback.print_exc()
            await asyncio.sleep(5)


async def _run_with_cleanup(job_id: int):
    try:
        await _run_one_job(job_id)
    finally:
        _running_set.discard(job_id)


def _reset_orphan_jobs():
    """启动时把 status=running 改为 pending（上次崩溃残留）"""
    db = SessionLocal()
    try:
        n = (
            db.query(CloneJob)
            .filter(CloneJob.status == "running")
            .update({"status": "pending", "current_phase": 0, "progress_pct": 0})
        )
        if n:
            print(f"[nuwa.worker] 重置 {n} 个孤儿任务为 pending")
        db.commit()
    finally:
        db.close()


def start_worker():
    global _worker_task
    _reset_orphan_jobs()
    if _worker_task is None or _worker_task.done():
        _worker_task = asyncio.create_task(_worker_loop())
        print("[nuwa.worker] 已启动")
    return _worker_task


async def stop_worker():
    global _worker_task
    if _worker_task and not _worker_task.done():
        _worker_task.cancel()
        try:
            await _worker_task
        except asyncio.CancelledError:
            pass
        _worker_task = None
        print("[nuwa.worker] 已停止")
