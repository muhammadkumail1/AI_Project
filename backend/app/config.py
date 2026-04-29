from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    port: int
    client_origin: str
    data_file: Path
    max_history_items: int
    rate_limit_window_ms: int
    rate_limit_max: int


def load_settings() -> Settings:
    root_dir = Path(__file__).resolve().parents[1]
    data_file = root_dir / "data" / "history.json"

    return Settings(
        port=int(os.getenv("PORT", "5000")),
        client_origin=os.getenv("CLIENT_ORIGIN", "http://localhost:3000"),
        data_file=data_file,
        max_history_items=int(os.getenv("MAX_HISTORY_ITEMS", "250")),
        rate_limit_window_ms=int(os.getenv("RATE_LIMIT_WINDOW_MS", "60000")),
        rate_limit_max=int(os.getenv("RATE_LIMIT_MAX", "120")),
    )


settings = load_settings()
