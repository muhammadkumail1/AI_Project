from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any


class HistoryStore:
    def __init__(self, data_file: Path, max_history_items: int) -> None:
        self._data_file = data_file
        self._max_history_items = max_history_items
        self._cache: list[dict[str, Any]] | None = None
        self._lock = asyncio.Lock()

    async def _ensure_loaded(self) -> list[dict[str, Any]]:
        if self._cache is not None:
            return self._cache

        async with self._lock:
            if self._cache is not None:
                return self._cache

            self._data_file.parent.mkdir(parents=True, exist_ok=True)

            if not self._data_file.exists():
                await asyncio.to_thread(self._data_file.write_text, "[]\n", "utf-8")
                self._cache = []
                return self._cache

            raw = await asyncio.to_thread(self._data_file.read_text, "utf-8")
            parsed = json.loads(raw or "[]")
            self._cache = parsed if isinstance(parsed, list) else []
            return self._cache

    async def _persist(self, history: list[dict[str, Any]]) -> None:
        serialized = json.dumps(history, indent=2) + "\n"
        await asyncio.to_thread(self._data_file.write_text, serialized, "utf-8")

    async def add_history(self, entry: dict[str, Any]) -> dict[str, Any]:
        # Load the cache BEFORE acquiring the write lock.
        # _ensure_loaded acquires the lock internally, so calling it here
        # avoids a deadlock (asyncio.Lock is not reentrant).
        await self._ensure_loaded()

        async with self._lock:
            history = list(self._cache or [])
            next_history = [entry, *history][: self._max_history_items]
            self._cache = next_history
            await self._persist(next_history)
        return entry

    async def get_history(self, page: int = 1, limit: int = 10) -> dict[str, Any]:
        history = await self._ensure_loaded()
        safe_page = max(1, int(page or 1))
        safe_limit = max(1, min(100, int(limit or 10)))

        start = (safe_page - 1) * safe_limit
        items = history[start : start + safe_limit]

        total = len(history)
        total_pages = max(1, (total + safe_limit - 1) // safe_limit)

        return {
            "items": items,
            "pagination": {
                "page": safe_page,
                "limit": safe_limit,
                "total": total,
                "totalPages": total_pages,
            },
        }

    async def get_history_count(self) -> int:
        history = await self._ensure_loaded()
        return len(history)
