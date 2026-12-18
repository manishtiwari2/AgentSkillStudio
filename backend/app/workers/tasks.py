"""Background job entry points. API currently runs short tasks inline; these
shared-service tasks can be enabled with USE_CELERY for async deployments.
"""
from app.workers.celery_app import celery_app

@celery_app.task(name="agentskill-studio.healthcheck")
def healthcheck(): return {"status":"ok"}
