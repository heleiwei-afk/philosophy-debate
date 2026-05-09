"""女娲批量重造哲学家 CLI

用法：
  python -m scripts.nuwa_rebuild --all                # 排队全部 skill_version=0 的预置哲学家
  python -m scripts.nuwa_rebuild --all --limit 5      # 仅排前 5 位（试跑）
  python -m scripts.nuwa_rebuild --slug laozi         # 重造单个
  python -m scripts.nuwa_rebuild --status             # 查看进度
  python -m scripts.nuwa_rebuild --reset-failed       # 把 failed 重置为 pending
  python -m scripts.nuwa_rebuild --pause              # 把 pending 改为 paused
  python -m scripts.nuwa_rebuild --resume             # 把 paused 改为 pending

注意：
  - 此脚本仅"排队"任务，真正执行需要 FastAPI 服务（worker）在运行
  - 因此使用流程：先 ./run.sh 启动服务 → 再跑此脚本
"""

import argparse
import sys
from datetime import datetime

from sqlalchemy import desc, func

# 允许 python -m scripts.nuwa_rebuild 调用
from backend.database import SessionLocal
from backend.models import CloneJob, Philosopher
from backend.routers.admin import _enqueue_all_unbuilt


def cmd_all(limit=None):
    n = _enqueue_all_unbuilt(limit)
    print(f"✓ 已排队 {n} 个任务{'（限 ' + str(limit) + ' 位）' if limit else ''}")
    if n:
        print("  请确保 FastAPI 服务（uvicorn）正在运行，worker 会自动消化任务")
        print("  查看进度：python -m scripts.nuwa_rebuild --status")


def cmd_slug(slug):
    db = SessionLocal()
    try:
        p = db.query(Philosopher).filter(Philosopher.slug == slug).first()
        if not p:
            print(f"✗ 找不到 slug={slug} 的哲学家")
            sys.exit(1)

        # 检查是否有进行中任务
        in_prog = (
            db.query(CloneJob)
            .filter(
                CloneJob.target_philosopher_id == p.id,
                CloneJob.status.in_(["pending", "running", "paused"]),
            )
            .first()
        )
        if in_prog:
            print(
                f"⚠ {p.name_zh} 已有进行中任务（id={in_prog.id}, status={in_prog.status}）"
            )
            return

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
        print(f"✓ 已排队：{p.name_zh}（job_id={job.id}）")
    finally:
        db.close()


def cmd_status():
    db = SessionLocal()
    try:
        total_preset = (
            db.query(Philosopher).filter(Philosopher.is_preset == True).count()
        )
        ready = (
            db.query(Philosopher)
            .filter(
                Philosopher.is_preset == True,
                Philosopher.skill_version != None,  # noqa
                Philosopher.skill_version > 0,
            )
            .count()
        )

        counts = dict(
            db.query(CloneJob.status, func.count(CloneJob.id))
            .filter(CloneJob.user_id == None)  # noqa
            .group_by(CloneJob.status)
            .all()
        )

        print(f"\n=== 重造进度 ===")
        print(f"  预置哲学家总数：{total_preset}")
        print(f"  已有 Skill：    {ready} / {total_preset}")
        print(f"")
        print(f"=== 系统任务队列 ===")
        print(f"  pending  : {counts.get('pending', 0)}")
        print(f"  running  : {counts.get('running', 0)}")
        print(f"  paused   : {counts.get('paused', 0)}")
        print(f"  done     : {counts.get('done', 0)}")
        print(f"  failed   : {counts.get('failed', 0)}")

        # 最近 10 个任务
        recent = (
            db.query(CloneJob)
            .filter(CloneJob.user_id == None)  # noqa
            .order_by(desc(CloneJob.updated_at))
            .limit(10)
            .all()
        )
        if recent:
            print(f"\n=== 最近 10 个任务 ===")
            for j in recent:
                ts = j.updated_at.strftime("%m-%d %H:%M") if j.updated_at else ""
                err = f" [{j.error[:50]}...]" if j.error else ""
                print(
                    f"  [{ts}] {j.target_name:<10} {j.status:<8} ph{j.current_phase or 0}/{j.progress_pct or 0}%{err}"
                )

        # 当前 running 的详情
        running = (
            db.query(CloneJob)
            .filter(
                CloneJob.user_id == None,  # noqa
                CloneJob.status == "running",
            )
            .first()
        )
        if running:
            print(f"\n=== 正在进行 ===")
            print(
                f"  {running.target_name} - Phase {running.current_phase}/{running.progress_pct}%"
            )
            if running.log:
                print(f"  最新日志：")
                for line in running.log.split("\n")[-3:]:
                    if line.strip():
                        print(f"    {line}")
    finally:
        db.close()


def cmd_reset_failed():
    db = SessionLocal()
    try:
        n = (
            db.query(CloneJob)
            .filter(CloneJob.user_id == None, CloneJob.status == "failed")  # noqa
            .update(
                {
                    "status": "pending",
                    "error": None,
                    "current_phase": 0,
                    "progress_pct": 0,
                    "updated_at": datetime.utcnow(),
                }
            )
        )
        db.commit()
        print(f"✓ 已把 {n} 个 failed 任务重置为 pending")
    finally:
        db.close()


def cmd_pause():
    db = SessionLocal()
    try:
        n = (
            db.query(CloneJob)
            .filter(CloneJob.user_id == None, CloneJob.status == "pending")  # noqa
            .update({"status": "paused"})
        )
        db.commit()
        print(f"✓ 已暂停 {n} 个待执行任务（已经在 running 的会跑完当前任务）")
    finally:
        db.close()


def cmd_resume():
    db = SessionLocal()
    try:
        n = (
            db.query(CloneJob)
            .filter(CloneJob.user_id == None, CloneJob.status == "paused")  # noqa
            .update({"status": "pending"})
        )
        db.commit()
        print(f"✓ 已恢复 {n} 个任务为 pending")
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser(description="女娲批量重造哲学家")
    g = parser.add_mutually_exclusive_group(required=True)
    g.add_argument("--all", action="store_true", help="排队所有未克隆的预置哲学家")
    g.add_argument("--slug", metavar="SLUG", help="重造单个（按 slug，如 laozi）")
    g.add_argument("--status", action="store_true", help="查看重造进度")
    g.add_argument(
        "--reset-failed", action="store_true", help="把 failed 任务重置为 pending"
    )
    g.add_argument("--pause", action="store_true", help="暂停未执行任务")
    g.add_argument("--resume", action="store_true", help="恢复 paused 任务")
    parser.add_argument(
        "--limit", type=int, default=None, help="（与 --all 配合）限制排队数"
    )

    args = parser.parse_args()

    if args.all:
        cmd_all(args.limit)
    elif args.slug:
        cmd_slug(args.slug)
    elif args.status:
        cmd_status()
    elif args.reset_failed:
        cmd_reset_failed()
    elif args.pause:
        cmd_pause()
    elif args.resume:
        cmd_resume()


if __name__ == "__main__":
    main()
