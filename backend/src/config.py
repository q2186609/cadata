from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    project_root: Path = Path(__file__).parent.parent  # /app in Docker, backend/ on host
    data_dir: Path = project_root / "data"
    stocks_dir: Path = data_dir / "stocks"
    duckdb_path: Path = data_dir / "metadata.duckdb"

    redis_host: str = "redis"
    redis_port: int = 6379

    akshare_rate_limit: float = 3.0
    baostock_rate_limit: float = 1.0
    sina_rate_limit: float = 30.0
    tencent_rate_limit: float = 30.0
    realtime_poll_interval: int = 30
    sector_poll_interval: int = 3600
    minute_poll_interval: int = 300  # 5 minutes
    watch_codes: str = "000001,600519,600000,601328,601398,000002"

    log_level: str = "INFO"

    # News search
    tavily_api_key: str = ""
    searxng_url: str = "http://searxng:8080"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="allow",  # docker-compose auto-injects all .env vars
    )


settings = Settings()


def ensure_dirs() -> None:
    """确保所有必需目录存在，应在应用启动时显式调用。"""
    settings.stocks_dir.mkdir(parents=True, exist_ok=True)
