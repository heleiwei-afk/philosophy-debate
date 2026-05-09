"""Pydantic 请求/响应模型"""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class PhilosopherOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    slug: str
    name_zh: str
    name_en: Optional[str] = None
    era: Optional[str] = None
    era_year: Optional[int] = None
    category: Optional[str] = None
    subcategory: Optional[str] = None
    school: Optional[str] = None
    region: Optional[str] = None
    avatar_emoji: Optional[str] = None
    avatar_text: Optional[str] = None
    color: Optional[str] = None
    bio: Optional[str] = None
    core_ideas: Optional[List[str]] = None
    famous_quotes: Optional[List[str]] = None
    is_preset: bool = True
    skill_version: int = 0


class PresetTopicOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    proposition: str
    category: Optional[str] = None


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    philosopher_id: int
    content: str
    reply_to_user_message_id: Optional[int] = None
    order_index: int
    created_at: datetime


class DebateCreate(BaseModel):
    title: str
    proposition: str
    mode: str  # zhihu | chat
    participant_ids: List[int]
    topic_id: Optional[int] = None
    debate_style: str = "sibian"


class DebateBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    proposition: str
    mode: str
    debate_style: Optional[str] = "sibian"
    topic_id: Optional[int] = None
    status: str
    created_at: datetime
    view_count: int = 0
    like_count: int = 0
    # 为了前端兼容，暴露 participant_ids
    participant_ids: List[int] = []


class DebateDetail(DebateBrief):
    messages: List[MessageOut] = []


# ============ 认证相关 ============
class UserRegister(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=6, max_length=64)
    display_name: Optional[str] = None


class UserLogin(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    display_name: Optional[str] = None
    avatar_emoji: Optional[str] = None
    avatar_color: Optional[str] = None
    is_admin: bool = False
    created_at: datetime
