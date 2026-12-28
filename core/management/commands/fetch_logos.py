"""Backfill entity logos from favicon providers (DuckDuckGo → Google).

Only touches entities that have an accepted `website` assertion — providers
are contacted once per entity and the bytes are stored on the row; pages
never call out.

Usage:
    python manage.py fetch_logos               # entities with a website but no logo
    python manage.py fetch_logos --all         # re-fetch everything with a website
    python manage.py fetch_logos --type company
"""
from django.core.management.base import BaseCommand

from core.models import Assertion, Entity
from ingest.logos import resolve_entity_logo


class Command(BaseCommand):
    help = 'Download + store logos for entities that have a website assertion.'

    def add_arguments(self, parser):
        parser.add_argument('--all', action='store_true',
                            help='Re-fetch even entities that already have a stored logo.')
        parser.add_argument('--type', action='append', dest='types',
                            help='Restrict to entity type(s); repeatable.')

    def handle(self, *args, **options):
        refetch = options['all']
        types = options.get('types') or None

        qs = (
            Entity.objects
            .filter(
                status__in=('active', 'dormant'),
                assertions__attribute_id='website',
                assertions__status='accepted',
                assertions__superseded_at__isnull=True,
            )
            .distinct()
        )
        if types:
            qs = qs.filter(entity_type__in=types)
        if not refetch:
            qs = qs.filter(logo__isnull=True)

        total = qs.count()
        self.stdout.write(f'{total} entity(ies) to process{" (re-fetch)" if refetch else ""}.')
        fetched = missed = skipped = 0
        for entity in qs.iterator():
            if refetch:
                entity.logo = None
                entity.logo_content_type = None
                entity.logo_source = None
            source = resolve_entity_logo(entity)
            if source:
                fetched += 1
                self.stdout.write(f'  [OK] {entity.canonical_name} ({source})')
            elif website := Assertion.objects.filter(
                entity=entity, attribute_id='website',
                status='accepted', superseded_at__isnull=True,
            ).values_list('value_text', flat=True).first():
                missed += 1
                self.stdout.write(f'  [--] {entity.canonical_name} — no logo for {website}')
            else:
                skipped += 1

        self.stdout.write(self.style.SUCCESS(
            f'done: {fetched} stored, {missed} without a logo, {skipped} without a website.'))
