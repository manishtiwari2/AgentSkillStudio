"""Optional Celery app for deployment environments with a Redis broker."""
from celery import Celery
from app.core.config import get_settings
s=get_settings()
celery_app=Celery("agentskill-studio",broker=s.celery_broker_url,backend=s.celery_result_backend,include=["app.workers.tasks"])
celery_app.conf.update(task_serializer="json",result_serializer="json",accept_content=["json"],task_track_started=True,task_time_limit=s.max_execution_seconds,worker_prefetch_multiplier=1)
