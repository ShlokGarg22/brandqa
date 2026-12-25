import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import httpx
from fastapi.testclient import TestClient
from PIL import Image
from brandqa.api import app
from brandqa.competitor import CompetitorProfile, PublicCapture, profile_handle, source_identity, register_capture, discover_public, comparison, copy_signals, guard_transcriptions, reliable_regions, brand_account_match, directory_accounts
from brandqa.regions import TesseractOCR, find_text_phrase
from brandqa.store import ReportStore


class SearchClient:
    class Responses:
        def create(self, **kwargs):
            domain=kwargs['tools'][0]['filters']['allowed_domains'][0]
            urls=['https://www.facebook.com/demo/posts/123456789/','https://www.facebook.com/other/posts/456789123/','https://www.facebook.com/demo/','https://www.facebook.com/demous/posts/789123456/'] if domain=='facebook.com' else ['https://www.instagram.com/p/AbCdEf123/','https://www.instagram.com/demo/','https://www.instagram.com/Cqap1K-OraC/']
            return {'output':[{'type':'web_search_call','action':{'query':'test'}},{'type':'message','content':[{'annotations':[{'type':'url_citation','url':u,'title':'Public source'} for u in urls]}]}]}
    responses=Responses()


class CompetitorTests(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory(); self.addCleanup(root.cleanup);self.path=Path(root.name)/'test.db';self.store=ReportStore(self.path)
        self.brand=self.store.save_brand({'name':'Workspace'})['id'];self.other=self.store.save_brand({'name':'Other'})['id']
        self.profile=CompetitorProfile(name='Demo',facebook_handles=['Demo'],instagram_handles=['demo'],market='IN')
        self.id=self.store.save_competitor(self.brand,self.profile.identity(),self.profile.model_dump())['id']
        self.capture={'source_url':'https://www.facebook.com/ads/library/?id=123456','advertiser_url':'https://www.facebook.com/demo/','advertiser_name':'Demo','platforms':['facebook','instagram'],'caption':'Free delivery and comfort.','cta':'Shop now','ad_status':'active','observed':True}

    def test_discovery_only_accepts_direct_candidate_links(self):
        result=discover_public(self.profile.model_dump(),SearchClient())
        self.assertEqual([len(x['candidates']) for x in result['platforms']],[1,1])
        self.assertEqual(result['platforms'][0]['candidates'][0]['identity_status'],'profile_url_match')
        self.assertEqual(result['platforms'][1]['candidates'][0]['identity_status'],'verify_author')
        self.assertEqual(len(result['platforms'][0]['rejected']),3)
        self.assertRaises(ValueError,source_identity,'https://www.facebook.com/ads/library/?q=Demo')
        self.assertRaises(ValueError,source_identity,'https://facebook.com.evil.org/demo/posts/123')

    def test_name_only_discovery_returns_unapproved_accounts_and_posts(self):
        profile=CompetitorProfile(name='Demo',market='US').model_dump()
        result=discover_public(profile,SearchClient(),account_lookup=lambda _: {})
        facebook,instagram=result['platforms']
        self.assertEqual([x['handle'] for x in facebook['profile_candidates']],['demo','demous'])
        self.assertEqual(facebook['profile_candidates'][0]['source_kind'],'profile')
        self.assertEqual(facebook['profile_candidates'][1]['source_kind'],'post')
        self.assertEqual(instagram['profile_candidates'][0]['handle'],'demo')
        self.assertEqual(len(instagram['profile_candidates']),1)
        self.assertEqual(len(facebook['candidates']),2)
        self.assertEqual(len(facebook['rejected']),1)
        self.assertEqual(len(instagram['rejected']),1)
        self.assertTrue(all(c['identity_status']=='verify_author' for p in result['platforms'] for c in p['candidates']))
        self.assertEqual(profile['facebook_handles'],[])
        self.assertEqual(profile['instagram_handles'],[])
        self.assertEqual(profile_handle('https://www.facebook.com/profile.php?id=123456')[1],'123456')
        self.assertEqual(source_identity('https://www.facebook.com/permalink.php?story_fbid=789123&id=123456')['handle'],'123456')
        self.assertRaises(ValueError,profile_handle,'https://www.facebook.com/watch/')
        self.assertRaises(ValueError,profile_handle,'https://www.instagram.com/Cqap1K-OraC/')

    def test_name_only_profile_fallback_with_no_post_author(self):
        class FallbackClient:
            class Responses:
                def create(self, **kwargs):
                    domain=kwargs['tools'][0].get('filters',{}).get('allowed_domains',[])
                    if domain==['facebook.com']:
                        urls=['https://www.facebook.com/unrelated/posts/123456/']
                    elif domain==['instagram.com']:
                        urls=['https://www.instagram.com/p/AbCdEf123/']
                    else:
                        urls=['https://www.facebook.com/demo/','https://www.instagram.com/demo/']
                    return {'output':[{'type':'web_search_call','action':{'query':'test'}},{'type':'message','content':[{'annotations':[{'type':'url_citation','url':u,'title':'Public source'} for u in urls]}]}]}
            responses=Responses()
        result=discover_public(CompetitorProfile(name='Demo').model_dump(),FallbackClient(),account_lookup=lambda _: {})
        self.assertEqual([batch['profile_candidates'][0]['handle'] for batch in result['platforms']],['demo','demo'])
        self.assertEqual(len(result['platforms'][0]['candidates']),0)
        self.assertEqual(result['platforms'][1]['candidates'][0]['identity_status'],'verify_author')

    def test_account_matching_excludes_unrelated_pages_with_brand_mentions(self):
        self.assertFalse(brand_account_match('Demo','worked-in-demo-and-other-123','Worked in Demo and Other',True))
        self.assertFalse(brand_account_match('Demo','democrusade','Instagram',True))
        self.assertTrue(brand_account_match('Demo','demo','Instagram',True))
        self.assertTrue(brand_account_match('Demo','demous','Public profile',True,'US'))
        self.assertTrue(brand_account_match('Demo','demochannel','A new event | By Demo Channel',False))
        self.assertTrue(brand_account_match('The North Face','thenorthface','Instagram',True))
        self.assertTrue(brand_account_match('Demo','customalias','Demo | Official Instagram',True))

    def test_directory_account_lookup_excludes_unrelated_entities_and_deprecated_handles(self):
        def claim(handle,rank='normal'):
            return {'rank':rank,'mainsnak':{'datavalue':{'value':handle}}}
        def request_handler(request):
            if request.url.params['action']=='wbsearchentities':
                return httpx.Response(200,json={'search':[
                    {'id':'Q1','label':'Demo','description':'city'},
                    {'id':'Q4','label':'Demo','description':'person or agency in antiquity'},
                    {'id':'Q2','label':'Demo Inc.','description':'clothing company'},
                    {'id':'Q3','label':'Other Company','description':'retailer'}]})
            self.assertEqual(request.url.params['ids'],'Q2')
            return httpx.Response(200,json={'entities':{'Q2':{'claims':{
                'P2013':[claim('Demo')],
                'P2003':[claim('anothername'),claim('oldname','deprecated'),claim('invalid-handle')]}}}})
        with httpx.Client(transport=httpx.MockTransport(request_handler)) as client:
            accounts=directory_accounts('Demo',client)
        self.assertEqual([x['handle'] for x in accounts['facebook']],['demo'])
        self.assertEqual([x['handle'] for x in accounts['instagram']],['anothername'])
        self.assertEqual(accounts['instagram'][0]['source_url'],'https://www.wikidata.org/wiki/Q2')
        result=discover_public(CompetitorProfile(name='Demo',market='US').model_dump(),SearchClient(),account_lookup=lambda _:accounts)
        self.assertEqual(result['platforms'][0]['profile_candidates'][0]['source_kind'],'directory')
        self.assertEqual(result['platforms'][1]['profile_candidates'][0]['handle'],'anothername')

    def test_identity_scope_validation_and_duplicate_capture(self):
        record=register_capture(self.store,self.brand,self.id,PublicCapture(**self.capture))
        repeated=register_capture(self.store,self.brand,self.id,PublicCapture(**(self.capture|{'platforms':['instagram','facebook']})))
        self.assertEqual(record['id'],repeated['id'])
        self.assertEqual(len(self.store.list_competitor_creatives(self.brand,self.id)),1)
        self.assertEqual([x['name'] for x in record['copy_signals']],['Convenience','Comfort'])
        for change in ({'advertiser_url':'https://www.facebook.com/other/'},{'observed':False},{'likes':11},{'source_url':'https://www.instagram.com/p/AbCdEf123/','platforms':['instagram']}):
            with self.subTest(change=change),self.assertRaises(ValueError):register_capture(self.store,self.brand,self.id,PublicCapture(**(self.capture|change)))
        with self.assertRaises(KeyError):self.store.get_competitor_creative(self.other,self.id,record['id'])

    def test_api_capture_image_and_scope(self):
        with patch('brandqa.api.ReportStore',side_effect=lambda:ReportStore(self.path)):
            client=TestClient(app); base=f'/api/brands/{self.brand}/competitors'; other=f'/api/brands/{self.other}/competitors'
            self.assertEqual(client.get(base).status_code,200);self.assertEqual(client.get(other+'/'+self.id).status_code,404)
            image=io.BytesIO();Image.new('RGB',(90,90),'#abcdef').save(image,format='PNG')
            import json
            endpoint=base+'/'+self.id+'/captures';r=client.post(endpoint,data={'metadata':json.dumps(self.capture)},files={'file':('preview.png',image.getvalue(),'image/png')})
            self.assertEqual(r.status_code,200,r.text);record=r.json();self.assertTrue(record['has_image']); url=endpoint+'/'+record['id']+'/image'
            self.assertEqual(client.get(url).content,image.getvalue());self.assertEqual(client.get(other+'/'+self.id+'/captures/'+record['id']+'/image').status_code,404)
            result=client.get(base+'/comparison').json(); self.assertEqual(result['brands'][0]['records'],1);self.assertEqual(result['brands'][0]['platforms'],{'facebook':1,'instagram':1})
            self.assertEqual(client.get(base+'/'+self.id).json()['captures'][0]['id'],record['id'])
            self.assertEqual(client.post(endpoint,data={'metadata':json.dumps(self.capture|{'observed':False})}).status_code,400)

    def test_exact_text_claim_requires_cited_ocr_evidence(self):
        from types import SimpleNamespace
        region=SimpleNamespace(id='T1',confidence=.95,text='HYPERBOOST EUPHORIA')
        def claim(text,refs):
            return {'observation':text,'evidence_ids':refs,'verification':{'verdict':'supported'}}
        claims=[claim("The headline reads 'HYPERBOOST EUPHORIA'.",['T1']),claim("The decorative graphic spells 'NIKE'.",['IMAGE']),claim('The graphic has a large green form.',['IMAGE'])]
        guard_transcriptions({'findings':claims},[region])
        self.assertEqual([c['verification']['verdict'] for c in claims],['supported','uncertain','supported'])

    def test_white_text_headline_on_public_copilot_creative(self):
        fixture = Path(__file__).resolve().parents[1] / 'test-materials' / 'competitor-samples' / 'microsoft-copilot-2462971647566064.jpg'
        executable = shutil.which('tesseract')
        if not executable and os.name == 'nt':
            candidate = Path(os.environ.get('ProgramFiles', r'C:\Program Files')) / 'Tesseract-OCR' / 'tesseract.exe'
            if candidate.is_file():
                executable = str(candidate)
        if not fixture.is_file() or not executable:
            self.skipTest('Public creative fixture or Tesseract unavailable')
        with Image.open(fixture) as image:
            regions, _ = reliable_regions(image.convert('RGB'), TesseractOCR(executable))
        self.assertTrue(find_text_phrase('Beat the deadline your past self confidently agreed to.', regions))


if __name__=='__main__':unittest.main()
