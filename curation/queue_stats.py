"""Broker introspection for the /queue dashboard.

Reads the Celery/Redis broker directly: per-queue pending counts, decoded
message samples (task name + resolved subject names), in-flight tasks from
the workers, and DB-side work waiting on humans.

Everything here is read-only and failure-tolerant: a dead broker or DB
degrades to an empty/None snapshot, never a 500. A module-level 10s TTL
cache keeps hammering refresh cheap.
"""
from __future__ import annotations

import base64
import json
import re
import time
import uuid as _uuid
from collections import Counter, defaultdict

from django.conf import settings

# Pipeline order — the funnel on the page follows this.
QUEUE_ORDER = [
    ('research',    'User-triggered research — consumed first'),
    ('crawl',       'Fetch documents & feeds (I/O, no LLM)'),
    ('parse',       'HTML/PDF → text'),
    ('triage',      'LLM relevance gate'),
    ('extract',     'Claims, relations, classification, summaries (LLM)'),
    ('adjudicate',  'Conflict synthesis & confidence'),
    ('resolve',     'Entity linking'),
    ('project',     'Materialised view refresh'),
    ('analysis',    'On-demand plan/retrieve/synthesize'),
    ('analytics',   'Batch jobs'),
    ('default',     'Misc'),
]

# task module-qualified name → (short label, what the first arg refers to)
_TASKS = {
    'ingest.tasks.research.research_topic':              ('research topic', 'topic'),
    'ingest.tasks.research.extract_supply_chain':        ('supply-chain extract', 'entity'),
    'ingest.tasks.research.geocode_all_offices':         ('geocode offices', 'none'),
    'ingest.tasks.research.classify_supply_chain':       ('supply-chain classify', 'entity'),
    'ingest.tasks.crawl.crawl_url':                      ('crawl url', 'url'),
    'ingest.tasks.rss.ingest_rss_feed':                  ('rss feed', 'source'),
    'ingest.tasks.schedule.dispatch_scheduled_sources':  ('dispatch due sources', 'none'),
    'ingest.tasks.verify.verify_assertion_quote_task':   ('quote verification', 'assertion'),
    'ingest.tasks.parse.parse_document':                 ('parse document', 'document'),
    'ingest.tasks.triage.triage_document':               ('triage document', 'document'),
    'ingest.tasks.extract.extract_document':             ('extract claims', 'document'),
    'ingest.tasks.classify.classify_entity':             ('classify entity', 'entity'),
    'ingest.tasks.classify.classify_entity.deferred':    ('classify entity', 'entity'),
    'ingest.tasks.relate.extract_relations':             ('relations (document)', 'document'),
    'ingest.tasks.relate.extract_relations_eigensearch': ('relations (eigensearch)', 'document'),
    'ingest.tasks.summarise.synthesise_entity_summary':  ('entity summary', 'entity'),
    'ingest.tasks.evolve.evolve_taxonomy':               ('taxonomy evolution', 'entities'),
    'ingest.tasks.dedup.dedup_entities':                 ('dedup entities', 'entities'),
    'ingest.tasks.dedup.dedup_sweep':                    ('dedup sweep', 'none'),
    'ingest.tasks.dedup.periodic_maintenance':           ('maintenance', 'none'),
    'ingest.tasks.adjudicate.adjudicate_assertions':     ('adjudicate assertions', 'assertions'),
    'ingest.tasks.synthesize.synthesize_conflict':       ('conflict synthesis', 'entity'),
    'ingest.tasks.resolve.resolve_mention_task':         ('resolve mention', 'entity'),
    'ingest.tasks.resolve.enrich_entity_aliases_task':   ('alias enrichment', 'entity'),
    'ingest.tasks.project.refresh_entity_current':       ('refresh current facts', 'none'),
    'ingest.tasks.project.refresh_relation_current':     ('refresh current relations', 'none'),
    'ingest.tasks.derive.derive_funding_totals':         ('derive funding totals', 'entities'),
    'ingest.tasks.analytics.build_analytics_snapshot':   ('analytics snapshot', 'none'),
    'ingest.tasks.ownership.enrich_ownership':           ('ownership enrichment', 'none'),
}

_UUID_RE = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$', re.I)
_SAMPLE_LIMIT = 200          # messages decoded per queue for composition
_NAME_RESOLVE_LIMIT = 12     # uuids resolved to names per (queue, task)
_CACHE_TTL = 10.0

_cache: dict = {'ts': 0.0, 'data': None}


def short_task(name: str) -> str:
    if name in _TASKS:
        return _TASKS[name][0]
    return (name or '?').rsplit('.', 1)[-1]


def subject_kind(name: str) -> str:
    return _TASKS.get(name, ('?', 'none'))[1]


def decode_message(raw) -> tuple[str, list] | None:
    """Celery/Redis list entry → (task name, args). None if undecodable."""
    try:
        env = json.loads(raw)
        task = env['headers']['task']
        body = json.loads(base64.b64decode(env['body']))
        args = body[0] if isinstance(body, (list, tuple)) and len(body) >= 1 else []
        return task, args
    except Exception:
        return None


def _resolve_names(kind: str, ids: list) -> dict:
    """Batch-resolve UUIDs to human names. Capped — this is for samples."""
    from core.models import Document, Entity

    out: dict = {}
    todo = [i for i in ids if isinstance(i, str) and _UUID_RE.match(i)][: _NAME_RESOLVE_LIMIT]
    if not todo or kind not in ('entity', 'document'):
        return out
    model = Entity if kind == 'entity' else Document
    try:
        for pk, name in model.objects.filter(pk__in=todo).values_list('pk', 'canonical_name'):
            out[str(pk)] = name
    except Exception:
        pass
    return out


def _describe(queue: str, messages: list) -> dict:
    """Composition (grouped by task) + a readable sample for one queue."""
    by_task: Counter = Counter()
    samples: dict[str, list] = defaultdict(list)
    subject_ids: dict[str, list] = defaultdict(list)
    for raw in messages:
        decoded = decode_message(raw)
        if not decoded:
            by_task['(undecodable)'] += 1
            continue
        task, args = decoded
        short = short_task(task)
        by_task[short] += 1
        if len(samples[short]) < _NAME_RESOLVE_LIMIT:
            samples[short].append(args)
            if args:
                first = args[0]
                if isinstance(first, str) and _UUID_RE.match(first):
                    subject_ids[short].append(first)

    resolved: dict[str, dict] = {}
    for short in list(samples):
        kind = 'topic'
        # pick the subject kind from any matching known task name
        for full, (_, k) in _TASKS.items():
            if short_task(full) == short and _TASKS[full][0] == short:
                kind = k
                break
        resolved[short] = _resolve_names(kind, subject_ids[short])

    def _label(short: str, args: list) -> str:
        if not args:
            return short
        first = args[0]
        names = resolved.get(short, {})
        if isinstance(first, str) and _UUID_RE.match(first):
            return f"{short}: {names.get(first, str(first)[:8] + '…')}"
        if isinstance(first, str):
            return f"{short}: {first[:60]}"
        if isinstance(first, int):
            return f"{short}: #{first}"
        if isinstance(first, list):
            return f"{short}: {len(first)} item(s)"
        return short

    composition = [
        {'task': t, 'count': c, 'share': None}
        for t, c in by_task.most_common()
    ]
    total = sum(by_task.values()) or 1
    for row in composition:
        row['share'] = round(100.0 * row['count'] / total, 1)

    sample_rows = []
    for short, args_list in samples.items():
        for args in args_list:
            sample_rows.append(_label(short, args))

    return {
        'composition': composition,
        'samples': sample_rows[:12],
        'sampled': len(messages),
    }


def _pending_per_queue() -> tuple[dict[str, list], dict[str, int]]:
    """Return ({queue: [raw messages (capped)]}, {queue: full count})."""
    import redis
    r = redis.from_url(settings.CELERY_BROKER_URL, socket_timeout=5)
    raw_counts, samples = {}, {}
    pipe_counts = r.pipeline()
    for q, _ in QUEUE_ORDER:
        pipe_counts.llen(q)
    counts = pipe_counts.execute()
    for (q, _), count in zip(QUEUE_ORDER, counts):
        raw_counts[q] = int(count)
        if count:
            samples[q] = r.lrange(q, 0, _SAMPLE_LIMIT - 1)
    return samples, raw_counts


def _in_flight() -> list[dict]:
    try:
        from config.celery import app as celery_app
        active = celery_app.control.inspect(timeout=2).active() or {}
        rows = []
        for worker, tasks in active.items():
            for t in tasks:
                args = t.get('args') or []
                short = short_task(t.get('name', ''))
                first = args[0] if args else None
                if isinstance(first, str) and _UUID_RE.match(first):
                    names = _resolve_names('entity', [first]) or _resolve_names('document', [first])
                    first = names.get(first, str(first)[:8] + '…')
                started = t.get('time_start')
                running_for = None
                if started:
                    try:
                        running_for = max(0, int(time.time() - float(started)))
                    except (TypeError, ValueError):
                        pass
                rows.append({
                    'worker': worker.split('@')[0] if worker else worker,
                    'task': short,
                    'subject': str(first) if first is not None else '',
                    'running_for': running_for,
                })
        return rows
    except Exception:
        return []


def _waiting_on_humans() -> dict:
    from core.models import Assertion, TaxonomyNode
    out = {}
    try:
        out['candidate_assertions'] = Assertion.objects.filter(status='candidate').count()
    except Exception:
        out['candidate_assertions'] = None
    try:
        out['needs_review_nodes'] = TaxonomyNode.objects.filter(status='proposed').count()
    except Exception:
        out['needs_review_nodes'] = None
    return out


def snapshot(force: bool = False) -> dict:
    """Everything the /queue page needs. Cached 10s."""
    if not force and _cache['data'] is not None and time.monotonic() - _cache['ts'] < _CACHE_TTL:
        return _cache['data']

    data = {'broker_ok': False, 'queues': [], 'total': 0, 'in_flight': [],
            'humans': {}, 'generated_at': time.time()}
    try:
        samples, counts = _pending_per_queue()
        data['broker_ok'] = True
        for q, description in QUEUE_ORDER:
            count = counts.get(q, 0)
            detail = _describe(q, samples.get(q, [])) if count else {'composition': [], 'samples': [], 'sampled': 0}
            data['queues'].append({
                'name': q, 'description': description, 'count': count, **detail,
            })
            data['total'] += count
    except Exception:
        data['broker_ok'] = False

    data['in_flight'] = _in_flight()
    data['humans'] = _waiting_on_humans()

    _cache['ts'] = time.monotonic()
    _cache['data'] = data
    return data
