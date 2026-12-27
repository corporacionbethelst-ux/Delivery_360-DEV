"""Testing-only real Celery consumer; records timings without task arguments."""

import json
import os
import re
import time
from uuid import UUID

from celery.signals import task_prerun, task_postrun
from redis import Redis
from app.core.config import settings
from app.workers.celery_app import celery_app

INSTANCE = os.environ.get("LOCAL_TEST_ID", "")
if settings.ENVIRONMENT != "testing" or not re.fullmatch(r"[a-f0-9]{16}", INSTANCE):
    raise RuntimeError("Marked testing worker required")

TASK = "app.workers.alert_worker.generate_operational_alert"
RUN_ID = os.environ.get("CAPACITY_RUN_ID", "")
if str(UUID(RUN_ID)) != RUN_ID:
    raise RuntimeError("Canonical workload identity required")
QUEUE = "capacity302-" + INSTANCE + "-" + RUN_ID


def key(task_id):
    identifier = UUID(str(task_id))
    if str(identifier) != task_id:
        raise ValueError("Canonical task identity required")
    return "capacity302:" + INSTANCE + ":" + task_id


def connection():
    return Redis.from_url(settings.CELERY_RESULT_BACKEND, socket_timeout=5)


@task_prerun.connect(weak=False)
def started(sender=None, task_id=None, **_):
    if sender.name != TASK:
        return
    request = sender.request
    if request.is_eager or request.delivery_info.get("routing_key") != QUEUE:
        raise RuntimeError("Isolated broker delivery required")
    record = dict(
        task=TASK,
        queue=QUEUE,
        eager=False,
        pid=os.getpid(),
        started_at=time.time(),
        completed_at=None,
        state="STARTED",
    )
    with connection() as redis:
        redis.set(key(task_id), json.dumps(record), ex=3600, nx=True)


@task_postrun.connect(weak=False)
def completed(sender=None, task_id=None, state=None, **_):
    if sender.name != TASK:
        return
    with connection() as redis:
        raw = redis.get(key(task_id))
        if raw is None:
            return
        record = json.loads(raw)
        record.update(completed_at=time.time(), state=state)
        redis.set(key(task_id), json.dumps(record), ex=3600)
