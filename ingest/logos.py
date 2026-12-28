"""Logo resolution — download once, store the bytes, never hotlink.

Provider chain (live-tested 2026-12): DuckDuckGo → Google. Clearbit is dead
(logo.clearbit.com no longer resolves after the HubSpot acquisition). Both
remaining providers are favicon services — modest resolution (~64–128 px),
fine for list rows and profile chips.

Both providers serve a GENERIC FALLBACK IMAGE for unknown domains instead of
failing cleanly, so every response is fingerprinted: a placeholder saved as a
logo is worse than no logo (the initials chip is the graceful fallback).

Contact model: providers are only ever hit by fetch_logos (backfill) and the
classify hook — never at page-render time. Pages serve Entity.logo bytes from
our own endpoint.
"""
from __future__ import annotations

import hashlib
import logging
from urllib.parse import urlparse

import requests

logger = logging.getLogger(__name__)

# Fingerprinted placeholder bodies (logo test 2026-12-28):
_GOOGLE_GLOBE_MD5 = 'b8a0bf372c762e966cc99ede8682bc71'   # 726 B globe PNG, served w/ HTTP 404
_DDG_MISS_MD5 = 'ab1fb25b83d4b333ea661a84bd298b2e'       # 1.5 KB miss PNG, served w/ HTTP 404

_UA = 'Mozilla/5.0 (EigenGraph logo resolver)'
_TIMEOUT = 8
_MIN_BYTES = 100

PROVIDERS = (
    # (source, url template, placeholder md5)
    ('duckduckgo', 'https://icons.duckduckgo.com/ip3/{domain}.ico', _DDG_MISS_MD5),
    ('google', 'https://www.google.com/s2/favicons?domain={domain}&sz=128', _GOOGLE_GLOBE_MD5),
)


def normalise_domain(raw: str | None) -> str | None:
    """Website-assertion text → bare hostname for provider lookups.

    'https://www.airbus.com/en/our-worldwide...' → 'airbus.com'
    'sateliot.space'                             → 'sateliot.space'
    """
    raw = (raw or '').strip()
    if not raw:
        return None
    if '://' not in raw:
        raw = 'https://' + raw
    host = (urlparse(raw).netloc or raw.split('/')[0]).strip()
    host = host.split('@')[-1].split(':')[0].rstrip('.').lower()
    if host.startswith('www.'):
        host = host[4:]
    # sanity: a usable domain has no spaces and at least one dot
    if ' ' in host or '.' not in host:
        return None
    return host or None


def _accept(resp: requests.Response, placeholder_md5: str) -> tuple[bytes, str] | None:
    """A response is a usable logo only if 200 + image/* + not a known placeholder."""
    ctype = (resp.headers.get('content-type') or '').split(';')[0].strip().lower()
    if resp.status_code != 200 or not ctype.startswith('image/'):
        return None
    body = resp.content
    if len(body) < _MIN_BYTES or hashlib.md5(body).hexdigest() == placeholder_md5:
        return None
    return body, ctype


def fetch_logo(domain: str) -> tuple[bytes, str, str] | None:
    """Try the provider chain. Returns (bytes, content_type, source) or None."""
    for source, url_tpl, bad_md5 in PROVIDERS:
        url = url_tpl.format(domain=domain)
        try:
            resp = requests.get(url, timeout=_TIMEOUT, headers={'User-Agent': _UA})
            got = _accept(resp, bad_md5)
        except requests.RequestException as exc:
            logger.info('logos: %s lookup for %s failed: %s', source, domain, exc)
            got = None
        if got:
            return got[0], got[1], source
    return None


def resolve_entity_logo(entity) -> str | None:
    """Fetch + store a logo for `entity` from its accepted website assertion.

    Returns the provider source name on success, None when there is no usable
    domain or no provider had a real logo. Never raises on network trouble.
    """
    from core.models import Assertion

    if entity.logo:
        return entity.logo_source
    website = (
        Assertion.objects
        .filter(entity=entity, attribute_id='website',
                status='accepted', superseded_at__isnull=True)
        .order_by('-confidence')
        .values_list('value_text', flat=True)
        .first()
    )
    domain = normalise_domain(website)
    if not domain:
        return None
    got = fetch_logo(domain)
    if not got:
        logger.info('logos: no logo found for %s (%s)', entity.canonical_name, domain)
        return None
    body, ctype, source = got
    entity.logo = body
    entity.logo_content_type = ctype
    entity.logo_source = source
    entity.save(update_fields=['logo', 'logo_content_type', 'logo_source'])
    logger.info('logos: stored %s logo for %s (%s, %d B)', source, entity.canonical_name, domain, len(body))
    return source
