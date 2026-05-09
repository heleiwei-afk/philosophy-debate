"""数据表定义

表清单：
  users                 用户
  philosophers          哲学家/专家（带女娲 Skill JSON）
  topics                命题（取代旧 preset_topics，统一问题广场）
  debates               辩论
  debate_participants   辩论参与者关联表（取代 participant_ids JSON）
  messages              哲学家发言
  user_messages         用户在群聊中的插入消息（独立表避免多态外键）
  comments              知乎模式评论
  clone_jobs            女娲克隆任务队列

字符集：全部 utf8mb4（支持 emoji）。
ID：统一 BIGINT AUTO_INCREMENT。
"""

from datetime import datetime

from sqlalchemy import (
    Column,
    Integer,
    BigInteger,
    String,
    Text,
    DateTime,
    ForeignKey,
    JSON,
    Boolean,
    Index,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.mysql import LONGTEXT

from .database import Base


# ============ 用户 ============
class User(Base):
    __tablename__ = "users"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    username = Column(String(64), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    display_name = Column(String(64))
    avatar_emoji = Column(String(8), default="?")
    avatar_color = Column(String(16), default="#4a5d8a")
    is_admin = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = {"mysql_charset": "utf8mb4"}


# ============ 哲学家 / 专家 ============
class Philosopher(Base):
    __tablename__ = "philosophers"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    slug = Column(String(64), unique=True, index=True, nullable=False)
    name_zh = Column(String(64), nullable=False)
    name_en = Column(String(128))

    # 分类
    category = Column(String(32), index=True)  # 哲学家/科学家/企业家...
    subcategory = Column(String(64))

    # 时代与地域
    era = Column(String(64))
    era_year = Column(Integer)
    region = Column(String(32))

    # 头像（扩展字段）
    avatar_emoji = Column(String(8))  # emoji 或单字
    avatar_text = Column(String(8))  # 姓名首字 fallback
    color = Column(String(16))

    # 简介（给人看）
    bio = Column(Text)

    # 女娲 Skill（结构化 + Markdown）
    skill_json = Column(JSON)  # 完整 Skill 结构
    skill_md = Column(LONGTEXT)  # Markdown 版
    skill_version = Column(Integer, default=0)
    skill_generated_at = Column(DateTime)
    skill_confidence = Column(String(16), default="medium")  # high/medium/low

    # 旧版兼容字段（Batch 4 前仍使用）
    school = Column(String(128))
    style_tone = Column(Text)
    core_ideas = Column(JSON)
    famous_quotes = Column(JSON)

    # 元信息
    is_preset = Column(Boolean, default=True)
    created_by_user_id = Column(BigInteger, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    view_count = Column(Integer, default=0)
    use_count = Column(Integer, default=0)

    __table_args__ = (
        Index("idx_category_preset", "category", "is_preset"),
        {"mysql_charset": "utf8mb4"},
    )


# ============ 问题 / 命题 ============
class Topic(Base):
    __tablename__ = "topics"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    title = Column(String(255), nullable=False)
    proposition = Column(Text, nullable=False)
    category = Column(String(64))
    author_user_id = Column(BigInteger, ForeignKey("users.id"), nullable=True)
    is_preset = Column(Boolean, default=False)
    debate_count = Column(Integer, default=0)
    follow_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = {"mysql_charset": "utf8mb4"}


# ============ 辩论 ============
class Debate(Base):
    __tablename__ = "debates"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    topic_id = Column(BigInteger, ForeignKey("topics.id"), nullable=True, index=True)

    title = Column(String(255), nullable=False)
    proposition = Column(Text, nullable=False)
    mode = Column(String(16), nullable=False)  # zhihu | chat
    debate_style = Column(String(16), default="sibian")  # normal | sibian

    author_user_id = Column(BigInteger, ForeignKey("users.id"), nullable=True)

    status = Column(String(16), default="pending", index=True)
    # pending | running | paused | done | failed
    pause_at_index = Column(Integer, default=0)  # 暂停时已完成到第几位

    created_at = Column(DateTime, default=datetime.utcnow)
    view_count = Column(Integer, default=0)
    like_count = Column(Integer, default=0)

    messages = relationship(
        "Message",
        back_populates="debate",
        cascade="all, delete-orphan",
        order_by="Message.order_index",
    )
    user_messages = relationship(
        "UserMessage",
        back_populates="debate",
        cascade="all, delete-orphan",
        order_by="UserMessage.order_index",
    )
    participants = relationship(
        "DebateParticipant",
        back_populates="debate",
        cascade="all, delete-orphan",
        order_by="DebateParticipant.seat_index",
    )

    __table_args__ = {"mysql_charset": "utf8mb4"}


# ============ 辩论参与者关联表 ============
class DebateParticipant(Base):
    __tablename__ = "debate_participants"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    debate_id = Column(BigInteger, ForeignKey("debates.id"), nullable=False, index=True)
    philosopher_id = Column(BigInteger, ForeignKey("philosophers.id"), nullable=False)
    seat_index = Column(Integer, default=0)  # 座次（群聊随机打乱前的顺序）
    has_spoken = Column(Boolean, default=False)

    debate = relationship("Debate", back_populates="participants")
    philosopher = relationship("Philosopher")

    __table_args__ = (
        UniqueConstraint("debate_id", "philosopher_id", name="uq_debate_philo"),
        {"mysql_charset": "utf8mb4"},
    )


# ============ 哲学家发言 ============
class Message(Base):
    __tablename__ = "messages"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    debate_id = Column(BigInteger, ForeignKey("debates.id"), nullable=False, index=True)
    philosopher_id = Column(BigInteger, ForeignKey("philosophers.id"), nullable=False)
    content = Column(Text, nullable=False)
    reply_to_user_message_id = Column(BigInteger, nullable=True)  # 响应某条用户 @
    order_index = Column(Integer, default=0, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    debate = relationship("Debate", back_populates="messages")
    philosopher = relationship("Philosopher")

    __table_args__ = {"mysql_charset": "utf8mb4"}


# ============ 用户插入的群聊消息（独立表）============
class UserMessage(Base):
    __tablename__ = "user_messages"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    debate_id = Column(BigInteger, ForeignKey("debates.id"), nullable=False, index=True)
    user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False)
    content = Column(Text, nullable=False)
    mentions = Column(JSON)  # [philosopher_id, ...]
    order_index = Column(Integer, default=0, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    debate = relationship("Debate", back_populates="user_messages")
    user = relationship("User")

    __table_args__ = {"mysql_charset": "utf8mb4"}


# ============ 评论（知乎模式）============
class Comment(Base):
    __tablename__ = "comments"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    debate_id = Column(BigInteger, ForeignKey("debates.id"), nullable=False, index=True)
    message_id = Column(
        BigInteger, ForeignKey("messages.id"), nullable=False, index=True
    )
    parent_comment_id = Column(BigInteger, ForeignKey("comments.id"), nullable=True)

    sender_type = Column(String(16), nullable=False)  # user | philo
    user_id = Column(BigInteger, ForeignKey("users.id"), nullable=True)
    philosopher_id = Column(BigInteger, ForeignKey("philosophers.id"), nullable=True)

    content = Column(Text, nullable=False)
    depth = Column(Integer, default=0)  # 嵌套深度（0-2，最多 3 层）
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = {"mysql_charset": "utf8mb4"}


# ============ 女娲克隆任务队列 ============
class CloneJob(Base):
    __tablename__ = "clone_jobs"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    user_id = Column(
        BigInteger, ForeignKey("users.id"), nullable=True
    )  # null = 系统任务
    target_name = Column(String(128), nullable=False)
    target_name_en = Column(String(128))
    category = Column(String(32))
    subcategory = Column(String(64))

    # 系统重造时指向要更新的原 Philosopher（null = 用户克隆，新建）
    target_philosopher_id = Column(
        BigInteger, ForeignKey("philosophers.id"), nullable=True
    )

    status = Column(String(16), default="pending", index=True)
    # pending | running | done | failed | paused
    current_phase = Column(Integer, default=0)  # 0-4
    progress_pct = Column(Integer, default=0)
    phase_results = Column(JSON)  # 各阶段中间产物
    log = Column(LONGTEXT)

    result_philosopher_id = Column(
        BigInteger, ForeignKey("philosophers.id"), nullable=True
    )
    error = Column(Text)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = {"mysql_charset": "utf8mb4"}
