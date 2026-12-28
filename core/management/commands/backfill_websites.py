"""Backfill official-website domains for high-relevance orgs via Exa.

One-off batch (rerunnable — skips entities that already have a website
assertion). For each entity without an accepted `website` assertion it runs
one Exa search, picks the most credible official domain, and writes a
`website` assertion (method='manual', provenance quote = the Exa result).

Domain picking is deliberately conservative:
  - social/aggregator/news domains are blocklisted (a LinkedIn hit is not a
    website)
  - a domain whose label matches the entity name (token, substring, fuzzy or
    acronym) wins immediately
  - otherwise the top surviving result is taken at lower confidence
  - nothing found → skipped and reported, never guessed

Usage:
    python manage.py backfill_websites --dry-run
    python manage.py backfill_websites --dry-run --report report.json
    python manage.py backfill_websites                 # writes assertions
"""
import json
import re
import time
from difflib import SequenceMatcher

from django.core.management.base import BaseCommand

from core.models import Assertion, Entity

# ── Domain picking (pure functions — unit-tested) ────────────────────────────

# Social, aggregator, data-broker and news domains: a hit here is never the
# organisation's own website.
_BLOCKLISTED = (
    'linkedin.com', 'facebook.com', 'twitter.com', 'x.com', 'instagram.com',
    'youtube.com', 'tiktok.com', 'pinterest.com', 'reddit.com', 'quora.com',
    'medium.com', 'substack.com', 'github.com', 'gitlab.com',
    'wikipedia.org', 'wikidata.org', 'wikimedia.org', 'fandom.com',
    'crunchbase.com', 'pitchbook.com', 'glassdoor.com', 'indeed.com',
    'ziprecruiter.com', 'zoominfo.com', 'dnb.com', 'opencorporates.com',
    'bloomberg.com', 'reuters.com', 'techcrunch.com', 'theverge.com',
    'wired.com', 'forbes.com', 'ft.com', 'economist.com', 'nytimes.com',
    'bbc.com', 'bbc.co.uk', 'cnn.com', 'theguardian.com', 'apnews.com',
    'elpais.com', 'elmundo.es', 'europapress.es', 'expansion.com',
    'ara.cat', 'elperiodico.com', 'lavanguardia.com', 'elpais.es',
)


def _norm(text: str) -> str:
    return re.sub(r'[^a-z0-9]', '', (text or '').lower())


def _sld(domain: str) -> str:
    """airbus.com → airbus; www.ieec.cat → ieec; skylo.tech → skylo."""
    labels = domain.split('.')
    # drop leading www and the TLD; keep the last meaningful label
    labels = [l for l in labels if l != 'www']
    return labels[-2] if len(labels) >= 2 else (labels[0] if labels else '')


def _name_matches(name_norm: str, sld: str, acronyms: set[str]) -> bool:
    if not sld:
        return False
    if sld == name_norm:
        return True
    if sld in name_norm and len(sld) >= 4:          # sateliot → sateliot.space
        return True
    if name_norm in sld and len(name_norm) >= 4:
        return True
    for acr in acronyms:                             # IEEC → ieeec.cat
        if len(acr) >= 2 and acr in sld:
            return True
    return SequenceMatcher(None, name_norm, sld).ratio() >= 0.6


def pick_domain(results: list[dict], canonical_name: str) -> tuple[str, str, str] | None:
    """Choose (domain, basis, evidence_url) from Exa results, or None.

    `results` is a list of {'url': ..., 'title': ...} dicts in Exa rank order.
    """
    from ingest.logos import normalise_domain

    name_norm = _norm(canonical_name)
    acronyms = {t.strip('()').lower() for t in canonical_name.split()
                if len(t.strip('()')) >= 2 and t.strip('()').isupper() and t.strip('()').isalpha()}

    fallback = None  # first non-blocklisted result, lower confidence
    for res in results:
        url = res.get('url') or ''
        domain = normalise_domain(url)
        if not domain or ' ' in domain or '.' not in domain:
            continue
        if any(domain == b or domain.endswith('.' + b) for b in _BLOCKLISTED):
            continue
        sld = _sld(domain)
        if _name_matches(name_norm, sld, acronyms):
            return domain, 'name-match', url
        if fallback is None:
            fallback = (domain, 'top-result', url)
    return fallback


# ── Command ──────────────────────────────────────────────────────────────────

class Command(BaseCommand):
    help = 'Backfill website assertions for high-relevance orgs via Exa.'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true',
                            help='Search and report, but write nothing.')
        parser.add_argument('--min-relevance', type=int, default=100)
        parser.add_argument('--limit', type=int, default=None,
                            help='Cap the number of entities processed.')
        parser.add_argument('--report', type=str, default=None,
                            help='Write full results to this JSON path.')

    def handle(self, *args, **options):
        import os
        import requests

        api_key = os.environ.get('EXA_KEY')
        if not api_key:
            self.stderr.write('EXA_KEY not set — aborting.')
            return

        dry = options['dry_run']
        org_types = ('company', 'investor', 'entity', 'university')
        has_website = Assertion.objects.filter(
            attribute_id='website', status='accepted', superseded_at__isnull=True,
            entity__space_relevance__gte=options['min_relevance'],
            entity__entity_type__in=org_types,
        ).values('entity')

        qs = (
            Entity.objects
            .filter(space_relevance__gte=options['min_relevance'],
                    entity_type__in=org_types,
                    status__in=('active', 'dormant'))
            .exclude(id__in=has_website)
            .order_by('canonical_name')
        )
        if options['limit']:
            qs = qs[:options['limit']]

        entities = list(qs)
        self.stdout.write(f'{len(entities)} entity(ies) to look up'
                          f'{" (DRY RUN)" if dry else ""}.')

        session = requests.Session()
        report = []
        found = matched = missed = errors = 0

        for i, entity in enumerate(entities, 1):
            query = f'{entity.canonical_name} official website'
            entry = {'name': entity.canonical_name, 'type': entity.entity_type}
            pick = None
            try:
                resp = session.post(
                    'https://api.exa.ai/search',
                    json={'query': query, 'numResults': 5, 'type': 'auto'},
                    headers={'x-api-key': api_key}, timeout=30,
                )
                resp.raise_for_status()
                results = [
                    {'url': r.get('url'), 'title': r.get('title')}
                    for r in resp.json().get('results', [])
                ]
                pick = pick_domain(results, entity.canonical_name)
                if pick:
                    domain, basis, evidence = pick
                    entry.update(domain=domain, basis=basis, evidence=evidence)
                    found += 1
                    matched += basis == 'name-match'
                else:
                    entry['domain'] = None
                    missed += 1
            except Exception as exc:
                entry['error'] = str(exc)[:200]
                errors += 1
            report.append(entry)

            if i % 50 == 0:
                self.stdout.write(f'  … {i}/{len(entities)} '
                                  f'(found {found}, name-matched {matched}, missed {missed}, errors {errors})')
            if not dry and pick:
                try:
                    Assertion.objects.create(
                        entity=entity, attribute_id='website',
                        value_text=f'https://{entry["domain"]}/',
                        method='manual', status='accepted',
                        confidence=75 if entry['basis'] == 'name-match' else 55,
                        quote=f'Exa search result: {entry["evidence"]}',
                    )
                except Exception as exc:
                    self.stderr.write(f'  !! write failed for {entity.canonical_name}: {exc}')
            time.sleep(0.15)  # be polite to the API

        if options['report']:
            with open(options['report'], 'w', encoding='utf-8') as fh:
                json.dump(report, fh, indent=2, ensure_ascii=False)
            self.stdout.write(f'report written -> {options["report"]}')

        self.stdout.write(self.style.SUCCESS(
            f'done: {len(entities)} processed, {found} found '
            f'({matched} name-matched, {found - matched} top-result), '
            f'{missed} missed, {errors} errors.'))
