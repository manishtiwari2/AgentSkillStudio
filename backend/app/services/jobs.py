"""Small in-process job dispatcher for local single-user deployments.

Jobs are durable only once their experiment/run rows are committed. The future
and cooperative cancellation Event are process-local; after a restart, queued
or running records are marked failed on startup rather than silently resumed.
Use a durable Celery/Redis worker for multi-process deployments.
"""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor
from threading import Event, Lock
from sqlalchemy import select
from app.core.database import SessionLocal
from app.models import BenchmarkExperiment
from app.services.benchmark import run_benchmark
from app.core.security import redact_secrets
import datetime as dt

_executor=ThreadPoolExecutor(max_workers=2,thread_name_prefix="agentskill-studio-benchmark")
_events:dict[int,Event]={}
_lock=Lock()

def _run(experiment_id:int,task_slug:str,skill_version_id:int|None,repeats:int,provider:str,model:str,name:str):
    db=SessionLocal()
    with _lock: event=_events.get(experiment_id)
    try:
        run_benchmark(db,task_slug,skill_version_id,repeats,provider,model,name,experiment_id=experiment_id,cancel_event=event)
    except Exception as exc:
        exp=db.get(BenchmarkExperiment,experiment_id)
        if exp:
            exp.status="failed"; exp.finished_at=dt.datetime.now(dt.timezone.utc)
            exp.config={**exp.config,"error":redact_secrets(str(exc)[:2000])}; db.commit()
    finally:
        with _lock: _events.pop(experiment_id,None)
        db.close()

def submit_benchmark(experiment_id:int,task_slug:str,skill_version_id:int|None,repeats:int,provider:str,model:str,name:str)->None:
    event=Event()
    with _lock: _events[experiment_id]=event
    _executor.submit(_run,experiment_id,task_slug,skill_version_id,repeats,provider,model,name)

def cancel_benchmark(experiment_id:int)->bool:
    with _lock: event=_events.get(experiment_id)
    if event is None: return False
    event.set(); return True

def mark_interrupted_jobs(db):
    """Mark jobs orphaned by server restart; never leave them indefinitely running."""
    rows=db.scalars(select(BenchmarkExperiment).where(BenchmarkExperiment.status.in_(["queued","running"]))).all()
    for row in rows:
        row.status="failed"; row.finished_at=dt.datetime.now(dt.timezone.utc)
        row.config={**row.config,"error":"Job interrupted by application restart; submit a new experiment."}
    if rows: db.commit()
