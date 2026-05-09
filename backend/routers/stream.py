"""SSE 流式生成辩论内容

支持：
- 知乎模式 / 群聊模式
- 软停止（status=paused 时不开启下一位）
- @ 某人追问（用户消息插入，被 @ 者优先作答）
- 断点续跑（从 pause_at_index 恢复）
"""

import asyncio
import json
import random
import traceback
from typing import AsyncIterator

from fastapi import APIRouter, HTTPException, Request
from sse_starlette.sse import EventSourceResponse

from ..ai_client import stream_chat
from ..database import SessionLocal
from ..models import (
    Debate,
    DebateParticipant,
    Message,
    Philosopher,
    UserMessage,
)
from ..prompt_builder import build_system_prompt, build_user_prompt

router = APIRouter()


def _philo_row_to_dict(p: Philosopher) -> dict:
    return {
        "id": p.id,
        "name_zh": p.name_zh,
        "name_en": p.name_en,
        "era": p.era,
        "school": p.school,
        "bio": p.bio,
        "style_tone": p.style_tone,
        "core_ideas": list(p.core_ideas or []),
        "famous_quotes": list(p.famous_quotes or []),
        "skill_json": dict(p.skill_json) if p.skill_json else None,
    }


def _sse(event: str, data: dict) -> dict:
    return {"event": event, "data": json.dumps(data, ensure_ascii=False)}


# ============ DB helpers ============
def _prepare_debate(debate_id: int):
    db = SessionLocal()
    try:
        debate = db.query(Debate).filter(Debate.id == debate_id).first()
        if not debate:
            raise HTTPException(404, "debate not found")

        participants = (
            db.query(DebateParticipant)
            .filter(DebateParticipant.debate_id == debate_id)
            .order_by(DebateParticipant.seat_index)
            .all()
        )
        participants_ids = [p.philosopher_id for p in participants]

        philos = (
            db.query(Philosopher).filter(Philosopher.id.in_(participants_ids)).all()
        )
        philo_map = {p.id: _philo_row_to_dict(p) for p in philos}
        ordered = [philo_map[i] for i in participants_ids if i in philo_map]

        messages = (
            db.query(Message)
            .filter(Message.debate_id == debate_id)
            .order_by(Message.order_index)
            .all()
        )
        msgs_plain = [
            {
                "philosopher_id": m.philosopher_id,
                "content": m.content,
                "order_index": m.order_index,
                "reply_to_user_message_id": m.reply_to_user_message_id,
            }
            for m in messages
        ]

        user_messages = (
            db.query(UserMessage)
            .filter(UserMessage.debate_id == debate_id)
            .order_by(UserMessage.order_index)
            .all()
        )
        umsgs_plain = [
            {
                "id": u.id,
                "user_id": u.user_id,
                "content": u.content,
                "mentions": list(u.mentions or []),
                "order_index": u.order_index,
            }
            for u in user_messages
        ]

        return {
            "id": debate.id,
            "mode": debate.mode,
            "debate_style": debate.debate_style or "sibian",
            "proposition": debate.proposition,
            "status": debate.status,
            "pause_at_index": debate.pause_at_index or 0,
            "ordered": ordered,
            "philo_map": philo_map,
            "messages": msgs_plain,
            "user_messages": umsgs_plain,
        }
    finally:
        db.close()


def _set_status(debate_id: int, status: str, **extra):
    db = SessionLocal()
    try:
        d = db.query(Debate).filter(Debate.id == debate_id).first()
        if d:
            d.status = status
            for k, v in extra.items():
                setattr(d, k, v)
            db.commit()
    finally:
        db.close()


def _save_message(
    debate_id: int,
    philosopher_id: int,
    content: str,
    order_index: int,
    reply_to_um: int = None,
):
    db = SessionLocal()
    try:
        db.add(
            Message(
                debate_id=debate_id,
                philosopher_id=philosopher_id,
                content=content,
                order_index=order_index,
                reply_to_user_message_id=reply_to_um,
            )
        )
        db.commit()
    finally:
        db.close()


def _get_status(debate_id: int) -> str:
    db = SessionLocal()
    try:
        d = db.query(Debate).filter(Debate.id == debate_id).first()
        return d.status if d else "unknown"
    finally:
        db.close()


def _load_user_messages_after(debate_id: int, after_order: int):
    """读取 order_index > after_order 的用户消息（检查是否有新 @）"""
    db = SessionLocal()
    try:
        rows = (
            db.query(UserMessage)
            .filter(
                UserMessage.debate_id == debate_id,
                UserMessage.order_index > after_order,
            )
            .order_by(UserMessage.order_index)
            .all()
        )
        return [
            {
                "id": u.id,
                "content": u.content,
                "mentions": list(u.mentions or []),
                "order_index": u.order_index,
            }
            for u in rows
        ]
    finally:
        db.close()


# ============ 合并渲染上下文 ============
def _merge_prior(info: dict) -> list:
    """把 messages 和 user_messages 按 order_index 合并，返回用于上下文的 dict list"""
    items = []
    philo_map = info["philo_map"]
    for m in info["messages"]:
        p = philo_map.get(m["philosopher_id"], {})
        items.append(
            {
                "kind": "philo",
                "order_index": m["order_index"],
                "name": p.get("name_zh", "某哲人"),
                "content": m["content"],
            }
        )
    for u in info["user_messages"]:
        items.append(
            {
                "kind": "user",
                "order_index": u["order_index"],
                "name": "读者",
                "content": u["content"],
            }
        )
    items.sort(key=lambda x: x["order_index"])
    return items


# ============ SSE run ============
@router.get("/debates/{debate_id}/run")
async def run_debate(debate_id: int, request: Request):
    """从 pause_at_index 起开始跑未发言的参与者"""
    info = _prepare_debate(debate_id)

    # 已完成 → 回放
    if info["status"] == "done" and info["messages"]:
        return EventSourceResponse(_replay(debate_id, info))

    # paused → 不自动续；但如果前端调 /run 就认为是继续
    if info["status"] == "paused":
        _set_status(debate_id, "running")

    mode = info["mode"]
    debate_style = info["debate_style"]
    proposition = info["proposition"]
    ordered = info["ordered"]

    # 群聊模式下，如果还没开始（pause_at_index=0 且 messages 空），打乱
    if mode == "chat" and info["pause_at_index"] == 0 and not info["messages"]:
        random.shuffle(ordered)
        # 把打乱后的顺序写回 DebateParticipant.seat_index
        db = SessionLocal()
        try:
            parts = (
                db.query(DebateParticipant)
                .filter(DebateParticipant.debate_id == debate_id)
                .all()
            )
            by_id = {p.philosopher_id: p for p in parts}
            for idx, p_dict in enumerate(ordered):
                if p_dict["id"] in by_id:
                    by_id[p_dict["id"]].seat_index = idx
            db.commit()
        finally:
            db.close()

    _set_status(debate_id, "running")

    async def event_gen() -> AsyncIterator[dict]:
        yield _sse(
            "start",
            {
                "debate_id": debate_id,
                "total": len(ordered),
                "resume_from": info["pause_at_index"],
            },
        )

        try:
            # 已发言的哲学家不再发（根据 messages 的数量 & pause_at_index）
            start_idx = info["pause_at_index"] or len(info["messages"])
            current_idx = start_idx

            # 把已有 messages/user_messages 做为上下文
            prior = _merge_prior(info)

            while current_idx < len(ordered):
                if await request.is_disconnected():
                    break

                # 1) 检查是否有新的 @ 追问需要优先处理
                max_known_order = max([i["order_index"] for i in prior] + [-1])
                new_um = _load_user_messages_after(debate_id, max_known_order)
                if new_um:
                    # 先把这些 user_message 作为事件推给前端（前端可能已经在显示了）
                    for u in new_um:
                        yield _sse(
                            "user_message",
                            {
                                "id": u["id"],
                                "content": u["content"],
                                "mentions": u["mentions"],
                                "order_index": u["order_index"],
                            },
                        )
                        prior.append(
                            {
                                "kind": "user",
                                "order_index": u["order_index"],
                                "name": "读者",
                                "content": u["content"],
                            }
                        )
                        # 对每个 @ 目标，优先回应
                        for mid in u["mentions"]:
                            if await request.is_disconnected():
                                break
                            philo = info["philo_map"].get(mid)
                            if not philo:
                                continue
                            # 生成"被@的回应"消息（不占用 ordered 队列）
                            async for evt in _speak(
                                debate_id=debate_id,
                                philo=philo,
                                mode=mode,
                                debate_style=debate_style,
                                proposition=proposition,
                                prior=prior,
                                order_index=max(prior, key=lambda x: x["order_index"])[
                                    "order_index"
                                ]
                                + 1
                                if prior
                                else 0,
                                reply_to_um=u["id"],
                                mention_prompt=u["content"],
                            ):
                                yield evt
                            # 更新 prior
                            # _speak 内部已把消息落库，刷新 prior
                            info_new = _prepare_debate(debate_id)
                            prior = _merge_prior(info_new)

                # 2) 暂停检查
                st = _get_status(debate_id)
                if st == "paused":
                    _set_status(debate_id, "paused", pause_at_index=current_idx)
                    yield _sse("paused", {"debate_id": debate_id, "at": current_idx})
                    return

                # 3) 让下一位正常发言
                p = ordered[current_idx]
                # 跳过已经发过言的（幂等）
                already_spoken = any(
                    i["kind"] == "philo"
                    and info["philo_map"].get(i.get("philosopher_id"), {}).get("id")
                    == p["id"]
                    for i in prior
                    if i.get("kind") == "philo"
                )
                # 更简单地：根据 messages 数判断
                already_by_id = {m["philosopher_id"] for m in info["messages"]}
                if p["id"] in already_by_id:
                    current_idx += 1
                    continue

                async for evt in _speak(
                    debate_id=debate_id,
                    philo=p,
                    mode=mode,
                    debate_style=debate_style,
                    proposition=proposition,
                    prior=prior,
                    order_index=(
                        max(prior, key=lambda x: x["order_index"])["order_index"] + 1
                    )
                    if prior
                    else current_idx,
                ):
                    yield evt

                # 刷新 prior
                info_new = _prepare_debate(debate_id)
                prior = _merge_prior(info_new)
                info["messages"] = info_new["messages"]  # 同步以便 already_by_id 工作
                current_idx += 1

                if mode == "chat":
                    await asyncio.sleep(0.2)

            _set_status(debate_id, "done", pause_at_index=current_idx)
            yield _sse("done", {"debate_id": debate_id})
        except Exception as e:
            traceback.print_exc()
            _set_status(debate_id, "failed")
            yield _sse("error", {"message": f"{type(e).__name__}: {e}"})

    return EventSourceResponse(event_gen())


async def _replay(debate_id: int, info: dict):
    async def gen():
        yield _sse("start", {"debate_id": debate_id, "replay": True})
        # 按 order_index 合并 user/philo 消息
        items = _merge_prior(info)
        for it in items:
            if it["kind"] == "user":
                # 找到对应 um
                um = next(
                    (
                        u
                        for u in info["user_messages"]
                        if u["order_index"] == it["order_index"]
                    ),
                    None,
                )
                if um:
                    yield _sse(
                        "user_message",
                        {
                            "id": um["id"],
                            "content": um["content"],
                            "mentions": um["mentions"],
                            "order_index": um["order_index"],
                        },
                    )
            else:
                m = next(
                    (
                        x
                        for x in info["messages"]
                        if x["order_index"] == it["order_index"]
                    ),
                    None,
                )
                if m:
                    yield _sse(
                        "message_start",
                        {
                            "philosopher_id": m["philosopher_id"],
                            "order_index": m["order_index"],
                        },
                    )
                    yield _sse(
                        "message_delta",
                        {
                            "philosopher_id": m["philosopher_id"],
                            "delta": m["content"],
                        },
                    )
                    yield _sse(
                        "message_end",
                        {
                            "philosopher_id": m["philosopher_id"],
                            "content": m["content"],
                            "order_index": m["order_index"],
                        },
                    )
        yield _sse("done", {"debate_id": debate_id})

    return gen()


async def _speak(
    debate_id: int,
    philo: dict,
    mode: str,
    debate_style: str,
    proposition: str,
    prior: list,
    order_index: int,
    reply_to_um: int = None,
    mention_prompt: str = None,
):
    """让一位哲学家流式发言，边推事件边持久化。"""
    sys_prompt = build_system_prompt(philo, mode, debate_style=debate_style)

    # 构造 user prompt
    if mention_prompt:
        ctx_lines = []
        for it in prior[-6:]:
            ctx_lines.append(f"【{it['name']}】：{it['content']}")
        user_prompt = (
            f"本场辩论的命题是：\n「{proposition}」\n\n"
            + ("最近的群聊：\n" + "\n".join(ctx_lines) + "\n\n" if ctx_lines else "")
            + f"读者在群里 @ 了你，问你：\n「{mention_prompt}」\n\n"
            + "请用你一贯的语气，直接回应他的问题。要求与群聊发言一致：30-90 字。"
        )
    else:
        previous = []
        for it in prior[-6:] if mode == "chat" else prior[-3:]:
            previous.append({"name": it["name"], "content": it["content"]})
        # 知乎模式：不让他看别人的（独立作答），但如果有 user 追问就例外
        if mode == "zhihu" and not any(it["kind"] == "user" for it in prior):
            previous = []
        user_prompt = build_user_prompt(proposition, mode, previous)

    yield _sse(
        "message_start",
        {
            "philosopher_id": philo["id"],
            "order_index": order_index,
        },
    )

    buffer = []
    try:
        async for token in stream_chat(sys_prompt, user_prompt, temperature=0.85):
            buffer.append(token)
            yield _sse(
                "message_delta",
                {
                    "philosopher_id": philo["id"],
                    "delta": token,
                },
            )
    except Exception as e:
        err = f"\n\n[AI 调用失败：{type(e).__name__}: {str(e)[:150]}]"
        buffer.append(err)
        yield _sse("message_delta", {"philosopher_id": philo["id"], "delta": err})

    content = "".join(buffer).strip()
    _save_message(debate_id, philo["id"], content, order_index, reply_to_um=reply_to_um)

    yield _sse(
        "message_end",
        {
            "philosopher_id": philo["id"],
            "content": content,
            "order_index": order_index,
        },
    )


# ============ 暂停 / 继续 / @ 追问（控制 API）============
@router.post("/debates/{debate_id}/pause")
async def pause_debate(debate_id: int):
    db = SessionLocal()
    try:
        d = db.query(Debate).filter(Debate.id == debate_id).first()
        if not d:
            raise HTTPException(404, "debate not found")
        if d.status == "running":
            d.status = "paused"
            db.commit()
        return {"status": d.status, "pause_at_index": d.pause_at_index or 0}
    finally:
        db.close()


@router.post("/debates/{debate_id}/resume")
async def resume_debate(debate_id: int):
    db = SessionLocal()
    try:
        d = db.query(Debate).filter(Debate.id == debate_id).first()
        if not d:
            raise HTTPException(404, "debate not found")
        if d.status == "paused":
            d.status = "pending"  # 让 SSE /run 把它改成 running
            db.commit()
        return {"status": d.status}
    finally:
        db.close()
