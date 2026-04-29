from __future__ import annotations

import time
from datetime import datetime, timezone

from fastapi import APIRouter

from app.state import history_store

router = APIRouter()
started_at = time.monotonic()


@router.get("")
async def get_health() -> dict[str, object]:
    history_count = await history_store.get_history_count()

    return {
        "status": "ok",
        "service": "spamshield-api",
        "uptimeSeconds": round(time.monotonic() - started_at),
        "historyCount": history_count,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
