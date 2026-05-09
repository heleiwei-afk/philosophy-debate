"""配置：从 .env 读取"""

from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # AI
    openai_api_key: str = "sk-your-key-here"
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"

    # 女娲克隆模型
    nuwa_model: str = ""  # 空则 fallback 到 openai_model

    # 搜索
    search_provider: str = "tavily"
    tavily_api_key: str = ""

    # 数据库
    database_url: str = "mysql+pymysql://root@127.0.0.1:3306/zxbl?charset=utf8mb4"

    # 认证
    jwt_secret: str = "change-me"
    jwt_expire_hours: int = 168
    jwt_cookie_name: str = "zxbl_token"

    # 女娲任务
    nuwa_concurrency: int = 1
    nuwa_auto_rebuild_on_boot: bool = False

    # 服务
    port: int = 8000
    allowed_origins: str = "http://localhost:8000,http://127.0.0.1:8000"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins(self) -> List[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def effective_nuwa_model(self) -> str:
        return self.nuwa_model or self.openai_model


settings = Settings()
