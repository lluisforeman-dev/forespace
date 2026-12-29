import os
import logging
from celery import Celery

logger = logging.getLogger(__name__)

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.prod')

# Log broker memory posture at boot and try to set a sane eviction policy.
# NOTE: on Render's managed Key Value (free tier, 25MB) CONFIG SET is usually
# REJECTED — the policy stays 'noeviction', so when memory fills, Redis
# rejects writes AND kombu's Lua binding scripts and the worker DIES with
# OutOfMemoryError (2026-12-29 midnight crash). The /queue dashboard shows
# used/max memory so this is visible before it fatal-fails.
try:
    import redis as _redis
    _r = _redis.from_url(os.environ.get('REDIS_URL', 'redis://localhost:6379/0'))
    _info = _r.info('memory')
    _used = _info.get('used_memory', 0) / 1e6
    _max = _info.get('maxmemory', 0) / 1e6
    _policy = _info.get('maxmemory_policy', '?')
    try:
        _r.config_set('maxmemory-policy', 'allkeys-lru')
        _policy = 'allkeys-lru (set at boot)'
    except Exception as _exc:
        logger.warning(
            'Redis eviction policy NOT settable (%s) — current policy %r. With '
            'noeviction the worker dies when the broker fills; watch /queue.',
            _exc, _policy,
        )
    logger.info('Redis broker: %.1f MB used, max %.1f MB, policy %s',
                _used, _max, _policy)
except Exception as _exc:
    logger.warning('Could not set Redis maxmemory-policy: %s', _exc)

app = Celery('eigengraph')
app.config_from_object('django.conf:settings', namespace='CELERY')
app.autodiscover_tasks()

# Pipeline queues — each independently scalable (see blueprint §15).
# (task_queues_from_string is not a real Celery setting — it was silently
# ignored and only worked because queues get auto-created on demand.)
from kombu import Queue

app.conf.task_queues = [
    Queue(name) for name in (
        'research',     # user-triggered research (dashboard) — consumed FIRST so
                        # interactive questions preempt the batch backlog
        'crawl',        # I/O-bound, domain rate-limited, no LLM
        'parse',        # CPU-bound: HTML/PDF → text
        'triage',       # cheap LLM relevance check
        'extract',      # expensive LLM schema-constrained extraction
        'resolve',      # entity linking, occasional LLM adjudication
        'adjudicate',   # conflict detection + confidence scoring, pure compute
        'project',      # REFRESH MATERIALIZED VIEW, batched per run
        'analytics',    # nightly batch jobs
        'analysis',     # on-demand user-triggered plan/retrieve/synthesize
        'default',      # classify_supply_chain and misc
    )
]
app.conf.task_default_queue = 'extract'

# NOTE: no automated schedules. The former nightly maintenance chain (RSS
# scheduling, stale-fact refresh, anchoring, dedup, healing, analytics) was
# removed at the owner's request — nothing fires on a timer. Tasks run only
# when queued: user-triggered research, per-run follow-ups, and whatever is
# manually dispatched (e.g. the dashboard's dedup / batch buttons).
