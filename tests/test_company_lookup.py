import unittest
from types import SimpleNamespace
import httpx
from fastapi.testclient import TestClient
from unittest.mock import patch
from brandqa.api import app
from brandqa.company_lookup import search_companies, company_summary
from brandqa.brand import BrandProfile, validate_profile


class Response:
    def __init__(self, data): self.data=data
    def raise_for_status(self): pass
    def json(self): return self.data


class CompanyLookupTests(unittest.TestCase):
    def test_search_and_excerpt_are_from_fixed_public_source(self):
        class Client:
            def get(self, url, **kwargs):
                self.url=url
                if kwargs['params'].get('list')=='search':
                    return Response({'query':{'search':[{'pageid':7,'title':'Sample, Inc.'}]}})
                return Response({'query':{'pages':[{'title':'Sample, Inc.','extract':' '.join(['word']*40)}]}})
        client=Client()
        with patch.dict('os.environ', {'TAVILY_API_KEY': ''}):
            result=search_companies('Sample',client)
        self.assertEqual(result[0]['page_id'],7)
        self.assertEqual(client.url,'https://en.wikipedia.org/w/api.php')
        detail=company_summary(7,client)
        self.assertEqual(len(detail['excerpt'].split()),24)
        self.assertTrue(detail['url'].startswith('https://en.wikipedia.org/wiki/'))

    def test_invalid_or_unavailable_search_is_explicit(self):
        with self.assertRaises(ValueError):search_companies('x')
        class Broken:
            def get(self,*a,**k): raise OSError('offline')
        with patch.dict('os.environ', {'TAVILY_API_KEY': ''}):
            with self.assertRaises(RuntimeError):search_companies('Example',Broken())
        with self.assertRaises(ValueError):company_summary(-1)

    def test_blocked_wikipedia_falls_back_to_reviewable_public_results(self):
        def respond(request):
            if request.url.host == 'en.wikipedia.org':
                return httpx.Response(403)
            self.assertEqual(request.url.host, 'api.tavily.com')
            return httpx.Response(200, json={'results': [
                {'url':'https://retailer.example/sample', 'title':'Sample protein deal', 'content':'Retail listing'},
                {'url':'https://sample.example/', 'title':'Sample home', 'content':'Company source excerpt'},
                {'url':'https://sample.example/about', 'title':'Sample about', 'content':'Company information'},
                {'url':'javascript:alert(1)', 'title':'Sample', 'content':'Invalid link'},
            ]})
        with patch.dict('os.environ', {'TAVILY_API_KEY': 'test'}), httpx.Client(transport=httpx.MockTransport(respond)) as client:
            hits = search_companies('Sample', client)
        self.assertEqual(hits[0]['website'], 'https://sample.example/')
        self.assertEqual(hits[0]['excerpt'], 'Company source excerpt')
        self.assertEqual(len(hits), 2)

    def test_company_profile_defaults_and_validation(self):
        profile=validate_profile(BrandProfile(name='Example',rules={},company={'description':'A company','audience':'Runners'}))
        self.assertEqual(profile['company']['audience'],'Runners')
        self.assertEqual(profile['company']['description'],'A company')
        self.assertEqual(validate_profile(BrandProfile(name='Old',rules={}))['company']['audience'],'')

    def test_lookup_endpoint_uses_mocked_results(self):
        client=TestClient(app)
        with patch('brandqa.api.search_companies',return_value=[{'page_id':7,'title':'Sample','url':'https://en.wikipedia.org/wiki/Sample'}]):
            self.assertEqual(client.get('/api/company/search?q=Sample').json()[0]['page_id'],7)
        with patch('brandqa.api.company_summary',return_value={'page_id':7,'title':'Sample','excerpt':'Example','url':'https://en.wikipedia.org/wiki/Sample'}):
            self.assertEqual(client.get('/api/company/search/7').json()['excerpt'],'Example')
