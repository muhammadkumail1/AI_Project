from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from app.state import job_store

router = APIRouter()


def sse_event(event_name: str, payload: dict[str, object]) -> str:
    return f"event: {event_name}\ndata: {json.dumps(payload)}\n\n"


@router.get("/stream/{job_id}")
async def stream_job(job_id: str, request: Request) -> StreamingResponse:
    job = await job_store.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    async def event_generator() -> object:
        yield sse_event("connected", {"jobId": job_id, "status": job["status"]})

        for entry in job.get("timeline", []):
            yield sse_event(entry["event"], entry)

        if job.get("status") == "complete" and job.get("result"):
            yield sse_event("complete", job["result"])
            return

        queue = await job_store.subscribe(job_id)
        try:
            while True:
                if await request.is_disconnected():
                    break

                try:
                    packet = await asyncio.wait_for(queue.get(), timeout=2.0)
                except asyncio.TimeoutError:
                    continue

                if packet["event"] == "complete":
                    current_job = await job_store.get_job(job_id)
                    payload = (current_job or {}).get("result") or packet
                    yield sse_event("complete", payload)
                    break

                yield sse_event(packet["event"], packet)

                if packet["event"] == "failed":
                    break
        finally:
            await job_store.unsubscribe(job_id, queue)

    headers = {
        "Cache-Control": "no-cache, no-transform",
        "Connection": "keep-alive",
        "X-Accel-Buffering": "no",
    }

    return StreamingResponse(event_generator(), media_type="text/event-stream", headers=headers)


@router.get("/{job_id}")
async def get_job(job_id: str) -> dict[str, object]:
    job = await job_store.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job
