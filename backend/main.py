"""FastAPI 入口：挂载路由 + 静态前端 + 后台 worker"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from .config import settings
from .database import init_db
from .nuwa import worker as nuwa_worker
from .routers import admin as admin_router
from .routers import auth as auth_router
from .routers import clone as clone_router
from .routers import comments as comments_router
from .routers import debates, philosophers, stream
from .routers import me as me_router
from .routers import topics as topics_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    nuwa_worker.start_worker()

    # 自动重造（默认关闭）
    if settings.nuwa_auto_rebuild_on_boot:
        try:
            from .routers.admin import _enqueue_all_unbuilt

            n = _enqueue_all_unbuilt()
            print(f"[nuwa.boot] 自动排队 {n} 个系统重造任务")
        except Exception as e:
            print(f"[nuwa.boot] 自动重造排队失败: {e}")

    try:
        yield
    finally:
        await nuwa_worker.stop_worker()


app = FastAPI(title="哲学辩论 zxbl", lifespan=lifespan)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API 路由
app.include_router(auth_router.router, prefix="/api/auth", tags=["auth"])
app.include_router(
    philosophers.router, prefix="/api/philosophers", tags=["philosophers"]
)
app.include_router(debates.router, prefix="/api/debates", tags=["debates"])
app.include_router(stream.router, prefix="/api/stream", tags=["stream"])
app.include_router(clone_router.router, prefix="/api/clone", tags=["clone"])
app.include_router(topics_router.router, prefix="/api/topics", tags=["topics"])
app.include_router(comments_router.router, prefix="/api/comments", tags=["comments"])
app.include_router(me_router.router, prefix="/api/me", tags=["me"])
app.include_router(admin_router.router, prefix="/api/admin", tags=["admin"])


# 前端静态
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

app.mount("/css", StaticFiles(directory=FRONTEND_DIR / "css"), name="css")
app.mount("/js", StaticFiles(directory=FRONTEND_DIR / "js"), name="js")


@app.get("/")
async def index():
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/health")
async def health():
    return {"status": "ok"}
