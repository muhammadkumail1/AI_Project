from __future__ import annotations

from app.config import settings
from app.stores.history_store import HistoryStore
from app.stores.job_store import JobStore

job_store = JobStore()
history_store = HistoryStore(data_file=settings.data_file, max_history_items=settings.max_history_items)
