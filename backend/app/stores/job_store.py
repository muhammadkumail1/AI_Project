from __future__ import annotations

import asyncio
from collections import defaultdict
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4


class JobStore:
    MAX_JOB_AGE = timedelta(minutes=30)

    def __init__(self) -> None:
        self._jobs: dict[str, dict[str, Any]] = {}
        self._subscribers: dict[str, list[asyncio.Queue[dict[str, Any]]]] = defaultdict(list)
        self._lock = asyncio.Lock()

    @staticmethod
    def _now_iso() -> str:
        return datetime.now(timezone.utc).isoformat()

    async def _prune_expired_jobs(self) -> None:
        now = datetime.now(timezone.utc)
        stale_job_ids: list[str] = []

        for job_id, job in self._jobs.items():
            updated_at = datetime.fromisoformat(job["updatedAt"])
            if now - updated_at > self.MAX_JOB_AGE:
                stale_job_ids.append(job_id)

        for job_id in stale_job_ids:
            self._jobs.pop(job_id, None)
            self._subscribers.pop(job_id, None)

    async def create_job(self, source: str) -> dict[str, Any]:
        async with self._lock:
            await self._prune_expired_jobs()
            timestamp = self._now_iso()
            job_id = str(uuid4())
            job = {
                "jobId": job_id,
                "status": "queued",
                "source": source or "unknown",
                "createdAt": timestamp,
                "updatedAt": timestamp,
                "timeline": [],
                "result": None,
            }
            self._jobs[job_id] = job
            return deepcopy(job)

    async def get_job(self, job_id: str) -> dict[str, Any] | None:
        async with self._lock:
            await self._prune_expired_jobs()
            job = self._jobs.get(job_id)
            return deepcopy(job) if job else None

    async def update_job(self, job_id: str, patch: dict[str, Any]) -> dict[str, Any] | None:
        async with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return None

            job.update(patch)
            job["updatedAt"] = self._now_iso()
            return deepcopy(job)

    async def emit_event(self, job_id: str, event: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        packet = {
            "event": event,
            "jobId": job_id,
            "timestamp": self._now_iso(),
            **(payload or {}),
        }

        async with self._lock:
            job = self._jobs.get(job_id)
            if job:
                timeline = job.setdefault("timeline", [])
                timeline.append(packet)
                if len(timeline) > 100:
                    job["timeline"] = timeline[-100:]
                job["updatedAt"] = packet["timestamp"]

            subscribers = list(self._subscribers.get(job_id, []))

        for queue in subscribers:
            await queue.put(packet)

        return packet

    async def subscribe(self, job_id: str) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        async with self._lock:
            self._subscribers[job_id].append(queue)
        return queue

    async def unsubscribe(self, job_id: str, queue: asyncio.Queue[dict[str, Any]]) -> None:
        async with self._lock:
            listeners = self._subscribers.get(job_id)
            if not listeners:
                return
            if queue in listeners:
                listeners.remove(queue)
            if not listeners:
                self._subscribers.pop(job_id, None)
