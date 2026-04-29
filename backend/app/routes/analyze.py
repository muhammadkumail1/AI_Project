from __future__ import annotations

import asyncio

from fastapi import APIRouter, HTTPException

from app.models import AnalyzeAcceptedResponse, AnalyzeRequest
from app.services.analysis_service import run_analysis_job
from app.state import history_store, job_store

router = APIRouter()


@router.post("", response_model=AnalyzeAcceptedResponse, status_code=202)
async def analyze_email(payload: AnalyzeRequest) -> AnalyzeAcceptedResponse:
    source = payload.source or "unknown"
    job = await job_store.create_job(source=source)

    async def worker() -> None:
        try:
            await run_analysis_job(job_id=job["jobId"], text=payload.text, source=source, job_store=job_store, history_store=history_store)
        except Exception:
            await job_store.update_job(job["jobId"], {"status": "failed"})
            await job_store.emit_event(job["jobId"], "failed", {"message": "Analysis job failed unexpectedly."})

    try:
        asyncio.create_task(worker())
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail="Unable to start analysis job.") from exc

    return AnalyzeAcceptedResponse(
        jobId=job["jobId"],
        status=job["status"],
        streamUrl=f"/api/jobs/stream/{job['jobId']}",
        statusUrl=f"/api/jobs/{job['jobId']}",
    )
