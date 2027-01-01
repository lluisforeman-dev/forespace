"""Self-healing broker trim — run before the Celery worker starts.

Render's managed Key Value (25MB free tier) forces maxmemory-policy
noeviction: when the broker fills, Redis rejects kombu's binding scripts and
the worker dies at boot with OutOfMemoryError. A dead worker never drains,
so the only exit used to be a manual flush — which never happened in
practice (crashes 2026-12-29, 2027-01-01).

This command makes boot self-healing: if memory is over the high watermark,
discard the OLDEST queued messages, least-important queues first, until
usage drops below the target. Only touches the broker — the durable record
of done work lives in Postgres (ExtractionRun rows, content_sha256 document
dedup, the 7-day research guard), and every task here is regenerable.

Trimming keeps the NEWEST messages: kombu LPUSHes (left = newest) and RPOPs
(right = oldest consumed first), so LTRIM 0 N-1 keeps what was queued last —
the newest user requests — and discards the stale backlog head.

Start Command wiring (Procfile / render.yaml):
    python manage.py trim_broker --settings=config.settings.prod && celery ...
"""
from django.conf import settings
from django.core.management.base import BaseCommand

# Least important first. research is user-triggered — trimmed last, kept longest.
_TRIM_ORDER = [
    ('analytics', 500), ('default', 500), ('project', 500),
    ('resolve', 500), ('adjudicate', 500),
    ('extract', 500), ('parse', 1000), ('triage', 1000), ('crawl', 1000),
    ('research', 2000),
]
_HIGH = 0.90   # act at/above this fill fraction
_LOW = 0.70    # trim until at/below this fill fraction


class Command(BaseCommand):
    help = 'Trim Redis broker memory so the worker can boot (noeviction safety).'

    def handle(self, *args, **options):
        import redis as _redis

        r = _redis.from_url(settings.CELERY_BROKER_URL, socket_timeout=10)
        info = r.info('memory')
        used = int(info.get('used_memory', 0))
        mx = int(info.get('maxmemory', 0))
        policy = info.get('maxmemory_policy', '?')

        if not mx:
            self.stdout.write('broker has no maxmemory limit — nothing to do.')
            return

        def pct():
            nonlocal used
            used = int(r.info('memory').get('used_memory', 0))
            return used / mx

        self.stdout.write(
            f'broker: {used/1e6:.1f} / {mx/1e6:.1f} MB ({100*used/mx:.0f}%), policy={policy}')

        # Legacy celery-task-meta-* keys (pre ignore_result era) — pure waste now.
        meta_keys = list(r.scan_iter(match='celery-task-meta-*', count=500))
        if meta_keys:
            r.delete(*meta_keys)
            self.stdout.write(f'deleted {len(meta_keys)} stale celery-task-meta-* key(s)')

        if used / mx < _HIGH:
            self.stdout.write('broker within watermark — worker may start.')
            return

        self.stdout.write(f'OVER {_HIGH:.0%} — trimming oldest messages, least-important queues first:')
        for queue, keep in _TRIM_ORDER:
            if pct() <= _LOW:
                break
            llen = r.llen(queue)
            if not llen:
                continue
            if llen > keep:
                r.ltrim(queue, 0, keep - 1)  # keep NEWEST `keep` (left end)
                self.stdout.write(f'  {queue}: {llen} → {min(llen, keep)} (kept newest)')

        if pct() > _HIGH:
            self.stdout.write(self.style.WARNING(
                'still over watermark after trims — flushing broker entirely.'))
            r.flushdb()

        self.stdout.write(self.style.SUCCESS(
            f'done: {used/1e6:.1f} → {int(r.info("memory").get("used_memory", 0))/1e6:.1f} MB '
            f'({100*pct():.0f}%). Worker may start.'))
