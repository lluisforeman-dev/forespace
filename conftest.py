"""Pytest configuration — point at dev settings so Django is set up for tests."""
import django
from django.conf import settings


def _local_postgres_up(host: str = '127.0.0.1', port: int = 5432, timeout: float = 0.5) -> bool:
    import socket
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def pytest_configure():
    import os
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings.dev')
    # Tests prefer the local docker Postgres (docker compose up -d db).
    # pytest used to run against the live Neon database — every run crossed
    # the internet twice (schema setup + fixtures + queries) and burned
    # Neon's 5 GB/month free transfer quota until prod connections were
    # blocked outright. Only an explicit DATABASE_URL in the environment
    # overrides the local default; the project .env cannot (read_env never
    # overwrites existing os.environ keys).
    if not os.environ.get('DATABASE_URL') and _local_postgres_up():
        os.environ['DATABASE_URL'] = 'postgresql://eigengraph:eigengraph@localhost:5432/eigengraph'
    django.setup()
    # Fallback path (no local Postgres): tests create/drop a scratch database
    # (test_neondb). Neon's PgBouncer pooler holds server sessions and
    # intermittently blocks CREATE/DROP DATABASE ("being accessed by other
    # users"). Point the test run at the direct (non-pooler) endpoint.
    db = settings.DATABASES['default']
    host = db.get('HOST') or ''
    if '-pooler.' in host:
        db['HOST'] = host.replace('-pooler.', '.')
    print(f"\n[pytest] test database host: {host or '(socket/local)'}\n")
