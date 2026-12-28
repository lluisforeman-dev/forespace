"""EigenSearch web-search wiring — direct Exa path + OpenRouter server-tool fallback."""
from ingest.tasks.research import _eigensearch_web_tools, _exa_queries, _exa_sources_block


def test_online_suffix_needs_no_tools():
    assert _eigensearch_web_tools('openai/gpt-6-luna:online') is None


def test_plain_model_gets_web_search_tool():
    tools = _eigensearch_web_tools('openai/gpt-6-luna')
    assert tools == [{'type': 'openrouter:web_search'}]


def test_free_model_gets_web_search_tool():
    tools = _eigensearch_web_tools('deepseek/deepseek-chat-v3.1:free')
    assert tools == [{'type': 'openrouter:web_search'}]


# ── _exa_queries ─────────────────────────────────────────────────────────────

def test_exa_queries_topic_and_type_flavour():
    qs = _exa_queries('Open Cosmos', 'company', None)
    assert qs == ['Open Cosmos', 'Open Cosmos space company']


def test_exa_queries_search_angle_replaces_flavour_when_cap_hit():
    qs = _exa_queries('Open Cosmos', 'company', 'Open Cosmos contract wins ESA')
    assert qs[0] == 'Open Cosmos'
    assert 'Open Cosmos contract wins ESA' in qs
    assert len(qs) == 3  # topic + angle + flavour, capped


def test_exa_queries_funding_frame():
    qs = _exa_queries('Isar Aerospace', 'funding', None)
    assert qs[1] == 'Isar Aerospace funding round investment valuation'


def test_exa_queries_dedupes_and_caps_at_three():
    qs = _exa_queries('X', 'news', 'X')
    assert qs.count('X') == 1
    assert len(qs) <= 3


def test_exa_queries_no_flavour_for_plain_types():
    assert _exa_queries('Starship', 'asset', None) == ['Starship']


# ── _exa_sources_block ───────────────────────────────────────────────────────

def _results(*urls):
    return [{'url': u, 'title': f'T {u}', 'published_date': '2026-12-01', 'text': f'body {u}'} for u in urls]


def test_sources_block_lists_urls_and_instructs_citation():
    block = _exa_sources_block(_results('https://a.com/x', 'https://b.com/y'), set())
    assert '[1] https://a.com/x' in block
    assert '[2] https://b.com/y' in block
    assert 'MUST cite one' in block
    assert 'published 2026-12-01' in block


def test_sources_block_filters_seen_urls():
    block = _exa_sources_block(_results('https://a.com/x', 'https://b.com/y'), {'https://a.com/x'})
    assert 'https://a.com/x' not in block
    assert 'https://b.com/y' in block


def test_sources_block_dedupes_within_batch():
    block = _exa_sources_block(_results('https://a.com/x', 'https://a.com/x'), set())
    assert '[1] https://a.com/x' in block
    assert '[2]' not in block  # one entry, not two


def test_sources_block_empty_when_all_seen():
    assert _exa_sources_block(_results('https://a.com/x'), {'https://a.com/x'}) == ''


def test_sources_block_skips_blank_urls():
    block = _exa_sources_block([{'url': '', 'title': 'x', 'published_date': '', 'text': 'x'}], set())
    assert block == ''
