"""SQLAlchemy 数据库初始化

安全约束：zxbl 库独立，绝不操作其它库（如 nvwaskills）。
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from .config import settings

# MySQL 连接池优化
engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,  # 自动检测死连接
    pool_recycle=3600,  # 1 小时回收
    pool_size=10,
    max_overflow=20,
    echo=False,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _ensure_columns():
    """轻量迁移：确保后期新增的列存在（仅针对 zxbl 库的 clone_jobs）"""
    from sqlalchemy import text

    # MySQL 专用：information_schema 查询
    if "mysql" not in settings.database_url:
        return

    needed = {
        # table_name -> [(col_name, ddl)]
        "clone_jobs": [
            (
                "target_philosopher_id",
                "ALTER TABLE clone_jobs ADD COLUMN target_philosopher_id BIGINT NULL",
            ),
        ],
    }

    with engine.begin() as conn:
        for table, cols in needed.items():
            for col_name, ddl in cols:
                row = conn.execute(
                    text(
                        "SELECT COUNT(*) FROM information_schema.columns "
                        "WHERE table_schema = DATABASE() AND table_name = :t AND column_name = :c"
                    ),
                    {"t": table, "c": col_name},
                ).scalar()
                if not row:
                    print(f"[migrate] {table}.{col_name} 缺失，执行 ALTER")
                    conn.execute(text(ddl))


def init_db():
    """建表 + seed 数据"""
    # 导入 models 以便 Base.metadata 认识所有表
    from . import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    _ensure_columns()

    # seed
    from .philosophers import PHILOSOPHERS_SEED
    from .topics import PRESET_TOPICS_SEED
    from .models import Philosopher, Topic

    db = SessionLocal()
    try:
        if db.query(Philosopher).count() == 0:
            for raw in PHILOSOPHERS_SEED:
                p = dict(raw)
                # 字段归一化
                if "avatar" in p:
                    p["avatar_emoji"] = p.pop("avatar")
                p.setdefault("avatar_text", (p.get("name_zh") or "?")[0])
                p.setdefault("category", "哲学家")
                p.setdefault("subcategory", p.get("school", ""))
                p.setdefault("is_preset", True)
                db.add(Philosopher(**p))
        if db.query(Topic).filter(Topic.is_preset == True).count() == 0:
            for t in PRESET_TOPICS_SEED:
                db.add(Topic(**t, is_preset=True))
        db.commit()
    finally:
        db.close()
