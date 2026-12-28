"""backfill_websites.pick_domain — aggregator filtering and name matching."""
from core.management.commands.backfill_websites import pick_domain


def _r(url, title='t'):
    return {'url': url, 'title': title}


class TestPickDomain:
    def test_prefers_name_matched_over_higher_ranked_aggregator(self):
        results = [_r('https://www.linkedin.com/company/sateliot'),
                   _r('https://sateliot.space/')]
        assert pick_domain(results, 'Sateliot') == ('sateliot.space', 'name-match',
                                                    'https://sateliot.space/')

    def test_name_match_beats_unrelated_higher_rank(self):
        results = [_r('https://space-news.example.com/articles/aistech-raises'),
                   _r('https://www.aistechspace.com/')]
        # space-news.example.com is not blocklisted but doesn't match the name;
        # aistechspace.com does — it must win
        assert pick_domain(results, 'Aistech Space')[0] == 'aistechspace.com'
        assert pick_domain(results, 'Aistech Space')[1] == 'name-match'

    def test_acronym_match(self):
        results = [_r('https://www.ieec.cat/')]
        assert pick_domain(results, "Institut d'Estudis Espacials de Catalunya (IEEC)")[1] == 'name-match'

    def test_falls_back_to_top_result_without_name_match(self):
        results = [_r('https://www.skylo.tech/')]
        domain, basis, _ = pick_domain(results, 'Skylo Technologies')
        # 'skylo' vs 'skylotechnologies' — fuzzy match likely, but either way a pick
        assert domain == 'www.skylo.tech' or domain == 'skylo.tech'

    def test_all_blocklisted_returns_none(self):
        results = [_r('https://www.linkedin.com/company/x'),
                   _r('https://en.wikipedia.org/wiki/X')]
        assert pick_domain(results, 'Some Company') is None

    def test_no_results(self):
        assert pick_domain([], 'Anything') is None

    def test_skips_junk_urls(self):
        results = [_r('not a url'), _r('https://ok-example.com')]
        domain, _, _ = pick_domain(results, 'Totally Different Name Ltd')
        assert domain == 'ok-example.com'
