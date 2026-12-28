"""Application settings, loaded from environment variables.

Every value has a safe development default, so the app boots with zero setup.
In production the same names are overridden via real environment variables.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="VOLATONE_",
        env_file=(".env", "../.env"),
        env_ignore_empty=True,
        extra="ignore",
    )

    environment: str = "development"
    source: Literal["mock", "binance"] = "mock"
    mock_seed: int | None = None
    capture_dir: Path | None = None
    binance_ws_url: str = "wss://stream.binance.com:9443/stream"
    binance_symbol: str = "btcusdt"
    binance_stale_timeout_s: float = 10.0
    database_url: str = "postgresql://volatone:volatone@localhost:5432/volatone"
    cors_origins: list[str] = ["http://localhost:5173"]


@lru_cache
def get_settings() -> Settings:
    """Build Settings once and reuse it (cached)."""
    return Settings()
