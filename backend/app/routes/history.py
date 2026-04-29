from __future__ import annotations

from fastapi import APIRouter, Query

from app.models import HistoryResponse
from app.state import history_store

router = APIRouter()


@router.get("", response_model=HistoryResponse)
async def get_history(page: int = Query(default=1, ge=1), limit: int = Query(default=10, ge=1, le=100)) -> dict[str, object]:
    return await history_store.get_history(page=page, limit=limit)
