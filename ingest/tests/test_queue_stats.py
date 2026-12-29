"""queue_stats pure functions + /queue view rendering (broker mocked)."""
import base64
import json
import uuid
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse

from curation.queue_stats import decode_message, snapshot


def _client_logged_in():
    User = get_user_model()
    user, _ = User.objects.get_or_create(
        username=f'queue-test-{uuid.uuid4().hex[:6]}',
        defaults={'is_staff': True, 'is_superuser': True},
    )
    client = Client()
    client.force_login(user)
    return client


def _envelope(task, args):
    return json.dumps({
        'headers': {'task': task, 'id': str(uuid.uuid4())},
        'body': base64.b64encode(json.dumps([args, {}, {'callbacks': None,
                                                         'errbacks': None,
                                                         'chain': None}]).encode()).decode(),
    })


class TestDecodeMessage:
    def test_roundtrip(self):
        got = decode_message(_envelope('ingest.tasks.classify.classify_entity',
                                       ['6f0a35a0-2f2c-4a3f-9d0a-8f6d1c2b3a4b', None]))
        assert got is not None
        name, args = got
        assert name == 'ingest.tasks.classify.classify_entity'
        assert args[0] == '6f0a35a0-2f2c-4a3f-9d0a-8f6d1c2b3a4b'

    def test_garbage_is_none(self):
        assert decode_message('not json') is None
        assert decode_message(json.dumps({'headers': {}})) is None


@pytest.mark.django_db
class TestSnapshot:
    def test_broker_down_degrades(self):
        # no local redis in tests → snapshot must not raise, broker_ok False
        snap = snapshot(force=True)
        assert snap['broker_ok'] is False
        assert snap['total'] == 0
        assert snap['paid_total'] == 0
        assert 'candidate_assertions' in snap['humans']


class TestDependency:
    def test_known_tasks(self):
        from curation.queue_stats import dependency
        assert dependency('ingest.tasks.research.research_topic') == 'llm+exa'
        assert dependency('ingest.tasks.classify.classify_entity') == 'llm'
        assert dependency('ingest.tasks.research.geocode_all_offices') == 'external'
        assert dependency('ingest.tasks.parse.parse_document') == 'local'

    def test_by_short_name(self):
        from curation.queue_stats import dependency
        assert dependency('geocode offices') == 'external'
        assert dependency('research topic') == 'llm+exa'
        assert dependency('some unknown task') == '?'


@pytest.mark.django_db
class TestQueueView:
    def test_renders_with_synthetic_snapshot(self):
        fake = {
            'broker_ok': True, 'total': 12345, 'paid_total': 9000, 'in_flight': [
                {'worker': 'forespace-worker', 'task': 'extract claims',
                 'dep': 'llm', 'subject': 'abc…', 'running_for': 42}],
            'humans': {'candidate_assertions': 7, 'needs_review_nodes': 1},
            'memory': {'used': 10_000_000, 'max': 26_214_400, 'used_mb': 10.0,
                       'max_mb': 26.2, 'pct': 38, 'policy': 'noeviction'},
            'queues': [
                {'name': 'extract', 'description': 'expensive LLM work', 'count': 9000,
                 'paid': 9000,
                 'composition': [{'task': 'extract claims', 'count': 6000, 'share': 66.7,
                                  'dep': 'llm', 'bar_px': 100},
                                 {'task': 'classify entity', 'count': 3000, 'share': 33.3,
                                  'dep': 'llm', 'bar_px': 50}],
                 'samples': ['extract claims: 1a2b3c4d…'], 'sampled': 200, 'pct': 100,
                 'color': '#f59e0b'},
                {'name': 'research', 'description': 'user-triggered', 'count': 0,
                 'paid': 0, 'composition': [], 'samples': [], 'sampled': 0, 'pct': 0,
                 'color': '#8b5cf6'},
            ],
            'generated_at': 0,
        }
        with patch('curation.queue_stats.snapshot', return_value=fake):
            resp = _client_logged_in().get(reverse('curation:queue_view'))
        assert resp.status_code == 200
        body = resp.content.decode()
        assert '9,000' in body and '12,345' in body
        assert 'extract claims' in body
        assert 'candidate assertion' in body
        assert 'Running now' in body
        assert 'paid services' in body

    def test_renders_broker_down(self):
        fake = {'broker_ok': False, 'total': 0, 'paid_total': 0, 'in_flight': [], 'humans': {},
                'queues': [{'name': q, 'description': d, 'count': 0, 'paid': 0, 'composition': [],
                            'samples': [], 'sampled': 0, 'pct': 0, 'color': '#000'}
                           for q, d in [('research', 'x'), ('extract', 'y')]],
                'generated_at': 0}
        with patch('curation.queue_stats.snapshot', return_value=fake):
            resp = _client_logged_in().get(reverse('curation:queue_view'))
        assert resp.status_code == 200
        assert 'Broker unreachable' in resp.content.decode()
