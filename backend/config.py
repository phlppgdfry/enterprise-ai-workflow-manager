import os
import logging
from typing import Optional
from pydantic import BaseModel, Field

logger = logging.getLogger("enterprise-workflow.config")


class AppConfig(BaseModel):
    app_name: str = "Enterprise AI Workflow Manager"
    version: str = "2.0.0"
    environment: str = Field(default_factory=lambda: os.getenv("APP_ENV", "production"))
    database_url: Optional[str] = Field(default_factory=lambda: os.getenv("DATABASE_URL"))
    sqlite_path: str = Field(default_factory=lambda: os.getenv("SQLITE_PATH", "enterprise_workflows.db"))
    api_secret_key: str = Field(default_factory=lambda: os.getenv("SECRET_KEY", "dev-secret-configure-in-replit-secrets"))
    api_key: Optional[str] = Field(default_factory=lambda: os.getenv("API_KEY"))
    openai_api_key: Optional[str] = Field(default_factory=lambda: os.getenv("OPENAI_API_KEY"))
    anthropic_api_key: Optional[str] = Field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY"))
    enable_live_llm: bool = Field(default_factory=lambda: os.getenv("ENABLE_LIVE_LLM", "false").lower() == "true")
    rate_limit_rpm: int = Field(default_factory=lambda: int(os.getenv("RATE_LIMIT_RPM", "120")))
    strict_four_eyes: bool = Field(default_factory=lambda: os.getenv("STRICT_FOUR_EYES", "false").lower() == "true")

    def is_postgres(self) -> bool:
        return bool(self.database_url and self.database_url.startswith(("postgres://", "postgresql://")))

    def effective_database_url(self) -> str:
        if self.is_postgres() and self.database_url:
            if self.database_url.startswith("postgres://"):
                return self.database_url.replace("postgres://", "postgresql+psycopg2://", 1)
            if self.database_url.startswith("postgresql://"):
                return self.database_url.replace("postgresql://", "postgresql+psycopg2://", 1)
            return self.database_url
        if self.sqlite_path == ":memory:":
            return "sqlite:///:memory:"
        return f"sqlite:///{self.sqlite_path}"

    def active_llm_provider(self) -> str:
        if self.enable_live_llm and self.openai_api_key:
            return "openai"
        if self.enable_live_llm and self.anthropic_api_key:
            return "anthropic"
        return "deterministic-policy-engine"


config = AppConfig()
