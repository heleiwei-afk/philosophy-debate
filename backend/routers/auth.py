"""认证路由：注册 / 登录 / 登出 / 我"""

import random

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from ..auth.deps import get_current_user
from ..auth.security import create_access_token, hash_password, verify_password
from ..config import settings
from ..database import get_db
from ..models import User
from ..schemas import UserLogin, UserOut, UserRegister

router = APIRouter()


_AVATAR_EMOJIS = [
    "\U0001f3b2",  # 🎲
    "\U0001f3ad",  # 🎭
    "\U0001f3a8",  # 🎨
    "\U0001f3b9",  # 🎹
    "\U0001f4da",  # 📚
    "\U0001f9ed",  # 🧭
    "\U0001f4ac",  # 💬
    "\U0001f4dc",  # 📜
    "\U0001f984",  # 🦄
    "\u2728",  # ✨
    "\u2615",  # ☕
    "\U0001f30c",  # 🌌
]
_AVATAR_COLORS = [
    "#4a5d8a",
    "#7d6608",
    "#6b4e71",
    "#34495e",
    "#9b2226",
    "#1f3a5f",
    "#6a9955",
    "#5b2c6f",
    "#4a1c1c",
    "#1e8449",
]


def _set_auth_cookie(resp: Response, token: str):
    resp.set_cookie(
        key=settings.jwt_cookie_name,
        value=token,
        max_age=settings.jwt_expire_hours * 3600,
        httponly=True,
        samesite="lax",
        secure=False,  # 本地开发 http；上生产改 True
        path="/",
    )


def _clear_auth_cookie(resp: Response):
    resp.delete_cookie(settings.jwt_cookie_name, path="/")


@router.post("/register", response_model=UserOut)
def register(payload: UserRegister, response: Response, db: Session = Depends(get_db)):
    username = payload.username.strip().lower()
    if db.query(User).filter(User.username == username).first():
        raise HTTPException(400, "用户名已被占用")

    user = User(
        username=username,
        password_hash=hash_password(payload.password),
        display_name=(payload.display_name or username)[:64],
        avatar_emoji=random.choice(_AVATAR_EMOJIS),
        avatar_color=random.choice(_AVATAR_COLORS),
        is_admin=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, user.username)
    _set_auth_cookie(response, token)
    return user


@router.post("/login", response_model=UserOut)
def login(payload: UserLogin, response: Response, db: Session = Depends(get_db)):
    username = payload.username.strip().lower()
    user = db.query(User).filter(User.username == username).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, "用户名或密码错误")

    token = create_access_token(user.id, user.username)
    _set_auth_cookie(response, token)
    return user


@router.post("/logout")
def logout(response: Response):
    _clear_auth_cookie(response)
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user
