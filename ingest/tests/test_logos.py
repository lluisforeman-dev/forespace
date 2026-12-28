"""Logo resolver — domain normalisation, placeholder fingerprinting, storage."""
import uuid
from unittest.mock import MagicMock, patch

import pytest

from core.models import Assertion, Entity
from ingest.logos import _accept, normalise_domain, resolve_entity_logo


def _entity(name):
    return Entity.objects.create(
        entity_type='company', canonical_name=name,
        slug=f'{name.lower().replace(" ", "-")}-{uuid.uuid4().hex[:8]}',
        status='active',
    )


@pytest.mark.django_db
class TestNormaliseDomain:
    def test_url_with_path(self):
        assert normalise_domain('https://www.airbus.com/en/our-worldwide-presence/x') == 'airbus.com'

    def test_bare_domain(self):
        assert normalise_domain('sateliot.space') == 'sateliot.space'

    def test_www_stripped(self):
        assert normalise_domain('www.ieec.cat') == 'ieec.cat'

    def test_port_and_case(self):
        assert normalise_domain('HTTP://Example.com:8080/a') == 'example.com'

    def test_empty(self):
        assert normalise_domain('') is None
        assert normalise_domain(None) is None

    def test_not_a_domain(self):
        # plain prose without dots fails gracefully (still returns *something*
        # parseable only if it looks host-like; prose with spaces → None)
        assert normalise_domain('not a domain') is None


def _resp(status=200, ctype='image/png', body=b'x' * 2000):
    r = MagicMock()
    r.status_code = status
    r.headers = {'content-type': ctype}
    r.content = body
    return r


class TestAccept:
    def test_ok(self):
        assert _accept(_resp(), 'deadbeef') == (b'x' * 2000, 'image/png')

    def test_rejects_404_even_with_image_body(self):
        # Google serves the globe placeholder with HTTP 404 — never accept it
        assert _accept(_resp(status=404), 'deadbeef') is None

    def test_rejects_placeholder_md5(self):
        body = b'g' * 726
        assert _accept(_resp(body=body), body_md5_placeholder(body)) is None

    def test_rejects_non_image(self):
        assert _accept(_resp(ctype='application/json'), 'deadbeef') is None

    def test_rejects_tiny_body(self):
        assert _accept(_resp(body=b'x' * 10), 'deadbeef') is None


def body_md5_placeholder(body):
    import hashlib
    return hashlib.md5(body).hexdigest()


@pytest.mark.django_db
class TestResolveEntityLogo:
    def test_stores_bytes(self):
        e = _entity('Logo Test Co')
        Assertion.objects.create(
            entity=e, attribute_id='website',
            value_text='https://www.example-space.co', status='accepted',
            confidence=80,
        )
        payload = (b'\x89PNG' + b'x' * 1500, 'image/png', 'duckduckgo')
        with patch('ingest.logos.fetch_logo', return_value=payload):
            assert resolve_entity_logo(e) == 'duckduckgo'
        e.refresh_from_db()
        assert bytes(e.logo).startswith(b'\x89PNG')
        assert e.logo_content_type == 'image/png'
        assert e.logo_source == 'duckduckgo'

    def test_no_website_noop(self):
        e = _entity('No Website Co')
        assert resolve_entity_logo(e) is None
        e.refresh_from_db()
        assert e.logo is None

    def test_provider_miss_noop(self):
        e = _entity('Unloggable Co')
        Assertion.objects.create(
            entity=e, attribute_id='website',
            value_text='https://dead.example', status='accepted',
            confidence=80,
        )
        with patch('ingest.logos.fetch_logo', return_value=None):
            assert resolve_entity_logo(e) is None
        e.refresh_from_db()
        assert e.logo is None

    def test_existing_logo_not_refetched(self):
        e = _entity('Already Has Co')
        e.logo = b'\x89PNGexisting'
        e.logo_content_type = 'image/png'
        e.logo_source = 'google'
        e.save()
        with patch('ingest.logos.fetch_logo') as mock_fetch:
            assert resolve_entity_logo(e) == 'google'
            mock_fetch.assert_not_called()
