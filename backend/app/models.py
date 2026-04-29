from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class AnalyzeRequest(BaseModel):
    text: str = Field(min_length=5)
    source: str = "unknown"


class AnalyzeAcceptedResponse(BaseModel):
    jobId: str
    status: Literal["queued", "running", "complete", "failed"]
    streamUrl: str
    statusUrl: str


class Pagination(BaseModel):
    page: int
    limit: int
    total: int
    totalPages: int


class HistoryResponse(BaseModel):
    items: list[dict[str, Any]]
    pagination: Pagination
