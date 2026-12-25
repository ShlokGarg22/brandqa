import tempfile
import unittest
from pathlib import Path

from brandqa.store import ReportStore
from brandqa.website_competitors import (BenchmarkDraft, brand_owns_domain, company_offer_pages,
                                         source_candidates, verified_benchmark)


class WebsiteCompetitorTests(unittest.TestCase):
    def test_discovery_excludes_editorial_and_offsite_matches(self):
        hits = [
            {'url':'https://example.com/blog/protein', 'content':'Competitor product guide'},
            {'url':'https://own.example/products/protein', 'content':'Our product'},
            {'url':'https://rival.example/products/protein', 'content':'Rival protein product'},
        ]
        candidates = source_candidates(hits, 'own.example')
        self.assertEqual([item['website'] for item in candidates], ['https://rival.example'])
        self.assertTrue(brand_owns_domain('Rival', candidates[0]['url']))
        self.assertFalse(brand_owns_domain('Different Brand', candidates[0]['url']))

    def test_own_page_ranking_prefers_the_requested_product(self):
        hits = [
            {'url':'https://own.example/products/pea-protein','title':'Pea Protein'},
            {'url':'https://own.example/collections/yeast-protein','title':'Yeast Protein'},
            {'url':'https://own.example/products/fermented-yeast-protein','title':'Fermented Yeast Protein'},
        ]
        pages = company_offer_pages(hits, None, 'https://own.example', 'Fermented yeast protein')
        self.assertEqual(pages[0]['url'], hits[2]['url'])
        self.assertNotIn(hits[0]['url'], [p['url'] for p in pages])

    def test_recommendations_require_both_sites_and_real_excerpts(self):
        own = {'id':'P1-1', 'quote':'Our serving facts are in the product details.'}
        rival = {'id':'P2-1', 'quote':'Serving facts are beside the product name.'}
        pages = [{'id':ref['id'].split('-')[0],'brand_id':brand,'url':f'https://{brand}.example','passages':[ref]}
                 for brand,ref in [('own',own),('C1',rival)]]
        draft = BenchmarkDraft.model_validate({'findings':[
            {'brand_id':'own','dimension':'clarity','observation':'Visible label details', 'passage_id':own['id']},
            {'brand_id':'own','dimension':'proof','observation':'Wrong site', 'passage_id':rival['id']},
        ],'recommendations':[
            {'title':'Move serving facts','change':'Place beside name','validation':'Compare comprehension', 'passage_ids':[own['id'],rival['id']]},
            {'title':'Missing own evidence','change':'Change page','validation':'Test', 'passage_ids':[rival['id']]},
            {'title':'Invented quote','change':'Change page','validation':'Test', 'passage_ids':[own['id'],'not-visible']},
        ]})
        findings,recommendations = verified_benchmark(draft,pages)
        self.assertEqual([item['dimension'] for item in findings], ['clarity'])
        self.assertEqual([item['title'] for item in recommendations], ['Move serving facts'])

    def test_research_and_benchmark_stay_in_same_workspace(self):
        with tempfile.TemporaryDirectory() as directory:
            store = ReportStore(Path(directory) / 'websites.db')
            own = store.save_brand({'name':'Own'})['id']
            other = store.save_brand({'name':'Other'})['id']
            current = store.save_website_research(own,{'candidates':[]})
            self.assertIsNone(store.get_website_research(other))
            with self.assertRaises(KeyError):
                store.save_website_benchmark(other,current['id'],{'findings':[]})
            store.save_website_benchmark(own,current['id'],{'findings':[]})
            self.assertEqual(store.get_website_research(own)['benchmark'], {'findings':[]})

    def test_official_regional_link_and_unrelated_handle(self):
        from unittest.mock import patch
        from brandqa.website_competitors import official_instagram
        with patch.dict('os.environ',FIRECRAWL_API_KEY='test'), patch('brandqa.website_competitors.httpx.post') as post:
            candidate = dict(name='Sample',website='https://sample.example')
            post.return_value.json.return_value={'data':{'links':['https://www.instagram.com/other/','https://www.instagram.com/sample.india/']}}
            self.assertEqual(official_instagram(candidate,'India'),'sample.india')
            self.assertIsNone(official_instagram(candidate,'Canada'))

    def test_automatic_watchlist_is_idempotent(self):
        from unittest.mock import patch
        from brandqa.website_competitors import connect_instagram
        with tempfile.TemporaryDirectory() as directory, patch('brandqa.website_competitors.official_instagram',return_value='rival'), patch('brandqa.trend_social.track_profiles',return_value={'accounts':[]}):
            store=ReportStore(Path(directory)/'test.db')
            brand=store.save_brand({'name':'Own'})
            research=dict(candidates=[{'name':'Rival'}],market_code='IN',scope={'market':'India'},issues=[])
            for _ in range(2):
                connect_instagram(store,brand['id'],brand,research)
            self.assertEqual([item['instagram_handles'] for item in store.list_competitors(brand['id'])],[['rival']])
