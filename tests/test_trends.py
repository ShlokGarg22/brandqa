import json
import tempfile
import time
import unittest
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from brandqa.api import app
from brandqa.store import ReportStore
from brandqa.trend_monitor import refresh_monitor, utcnow
from brandqa.trends import (SourceEvidence, TrendAction, TrendDraft, TrendScope, balanced_candidates, diverse_signals, domain_for, extract_page, finalize_trend_review,
                            research_trends, search_sources, select_snapshot, source_passages, tavily_sources, today, validate_drafts)


SCOPE = {'objective':'Introduce a product','audience':'Broadcast teams','channel':'Product flyer','market':'Global','focus':'Mobility'}
BRIEF = {key:SCOPE[key] for key in ('objective','audience','channel')}
QUOTE = 'Production teams use mobile communication equipment during live broadcasts.'


def source(source_id='S1',domain='tvtechnology.com',freshness='fresh'):
    return {'id':source_id,'domain':domain,'access':'verified','freshness':freshness,'url':f'https://{domain}/article','title':'Article','published_date':today().isoformat()}


def draft(refs):
    return TrendDraft(name='Mobile workflows',observation='Mobile communication is used in live production.',
                      applicability='Demonstrate professional production mobility.',signal_type='industry_development',evidence=refs)


def snapshot(market='Global',expiry=None):
    return {'id':market,'status':'ready','scope':{**SCOPE,'market':market},'searched_date':today().isoformat(),
            'expires_date':(expiry or today()+timedelta(days=30)).isoformat(),'sources':[source()],
            'trends':[{'id':'TR1','name':'Mobile workflows','evidence':[{'source_id':'S1','excerpt':QUOTE}]}], 'notice':'Test'}


class TrendTests(unittest.TestCase):
    def test_briefings_query_last_month_and_drop_older_articles(self):
        old_record = {**source(), 'published_date': (today() - timedelta(days=45)).isoformat()}
        profile = {'company': {'industry': 'Sports nutrition', 'products': 'Whey protein'}}
        for mode in ('overall', 'category'):
            with (
                self.subTest(mode=mode),
                patch.dict('os.environ', {'TAVILY_API_KEY': 'test'}),
                patch('brandqa.trends.tavily_sources', return_value=[source()]) as search,
                patch('brandqa.trends.fetch_source', return_value=(dict(old_record), QUOTE)),
            ):
                scope = TrendScope(mode=mode, market='India', category='Sports nutrition' if mode=='category' else '')
                result = research_trends(profile, scope.model_dump(), client=object())
                self.assertEqual(result['status'], 'no_evidence')
                self.assertEqual(result['sources'][0]['freshness'], 'stale')
                self.assertEqual(search.call_args.kwargs['time_range'], 'month')
                self.assertIn('India', search.call_args.args[0])
                self.assertEqual('Sports nutrition' in search.call_args.args[0], mode == 'category')

    def test_tavily_uses_basic_search_and_filters_candidates(self):
        response = SimpleNamespace(raise_for_status=lambda: None, json=lambda: {'results': [
            {'url':'https://tvtechnology.com/news/one','title':'One'},
            {'url':'https://tvtechnology.com.evil.example/fake','title':'Fake'},
        ]})
        with patch('brandqa.trends.httpx.post', return_value=response) as post:
            result = tavily_sources('broadcast trends', ('tvtechnology.com',), 'test-key')
        self.assertEqual([item['title'] for item in result], ['One'])
        self.assertEqual(post.call_args.kwargs['json']['search_depth'], 'basic')

    def test_a_dominant_publisher_does_not_crowd_out_other_searches(self):
        dominant = [{**source(), 'url': f'https://tvtechnology.com/article/{index}'} for index in range(18)]
        other = source('S2', 'ibc.org')
        candidates = balanced_candidates([dominant, [other]])
        self.assertEqual(candidates[1]['domain'], 'ibc.org')
        self.assertEqual(len(candidates), 16)

    def test_monitor_claim_and_retry_preserve_last_verified_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            db = Path(directory) / 'trend.db'
            store = ReportStore(db)
            brand_id = store.save_brand({'name': 'Test'})['id']
            initial = {key: value for key, value in snapshot().items() if key != 'id'}
            old = store.save_trend_research(brand_id, initial)
            now = utcnow().isoformat()
            store.set_trend_monitor(brand_id, old['id'], now, old['created_at'])
            self.assertEqual(ReportStore(db).due_trend_monitors(now), [brand_id])
            updated = {**initial, 'sources': [source(), {**source('S2'), 'url': 'https://tvtechnology.com/new'}]}
            with patch('brandqa.trend_monitor.research_trends', return_value=updated):
                monitor = refresh_monitor(store, brand_id)
                self.assertIsNone(refresh_monitor(store, brand_id))
            self.assertEqual(monitor['status'], 'ready')
            self.assertEqual(store.get_trend_research(brand_id, monitor['latest_id'])['new_source_ids'], ['S2'])
            with patch('brandqa.trend_monitor.research_trends', return_value={'status': 'unavailable', 'missing': ['Search unavailable']}):
                retry = refresh_monitor(store, brand_id, force=True)
            self.assertEqual(retry['status'], 'needs_retry')
            self.assertEqual(retry['latest_id'], monitor['latest_id'])
            self.assertEqual(len(store.list_trend_research(brand_id)), 2)
            self.assertIsNone(refresh_monitor(store, brand_id))
            store.set_trend_monitor(brand_id, None, '', '')
            self.assertIsNone(refresh_monitor(store, brand_id, force=True))

    def test_overdue_monitor_runs_at_api_startup(self):
        with tempfile.TemporaryDirectory() as directory:
            store = ReportStore(Path(directory) / 'trend.db')
            company = store.save_brand({'name': 'Test'})
            brand_id = company['id']
            payload = {key: value for key, value in snapshot().items() if key != 'id'}
            old = store.save_trend_research(brand_id, payload)
            store.set_trend_monitor(brand_id, old['id'], (utcnow()-timedelta(hours=2)).isoformat(), old['created_at'])
            with patch('brandqa.api.ReportStore', return_value=store), patch(
                'brandqa.trend_monitor.research_trends', return_value={**payload}
            ) as research, TestClient(app) as client:
                for _ in range(50):
                    result = client.get(f'/api/brands/{brand_id}/trends/monitor').json()
                    if result['status'] == 'ready':
                        break
                    time.sleep(.02)
                self.assertEqual(result['status'], 'ready')
                self.assertNotEqual(result['latest_id'], old['id'])
                research.assert_called_once_with(company, SCOPE)

    def test_source_collection_requires_web_action_and_approved_domains(self):
        annotation={'type':'url_citation','url':'https://tvtechnology.com/article?utm_source=x','title':'Article'}
        message={'type':'message','content':[{'annotations':[annotation,{'type':'url_citation','url':'https://example.org/fake'}]}]}
        self.assertEqual(search_sources({'output':[message]},('tvtechnology.com',)),([],[]))
        action={'type':'web_search_call','action':{'queries':['remote workflows'], 'sources':[{'url':'https://tvtechnology.com/article'}]}}
        records,queries=search_sources({'output':[message,action]},('tvtechnology.com',))
        self.assertEqual(len(records),1)
        self.assertEqual(queries,['remote workflows'])
        self.assertTrue(records[0]['cited'])
        self.assertIsNone(domain_for('https://tvtechnology.com.evil.example/article',('tvtechnology.com',)))
        self.assertIsNone(domain_for('http://tvtechnology.com/article',('tvtechnology.com',)))

    def test_rfc_publication_date_and_article_text(self):
        html='<html><head><title>Example</title><meta name="pubdate" content="Tue, 01 Dec 2026 15:51 GMT"></head><body><nav>Navigation</nav><article><p>'+QUOTE+'</p></article></body></html>'
        title,text,published,method=extract_page(html,'https://tvtechnology.com/article')
        self.assertEqual(title,'Example')
        self.assertEqual(published.isoformat(),'2026-12-01')
        self.assertEqual(method,'published metadata')
        self.assertIn(QUOTE,text);self.assertNotIn('Navigation',text)

    def test_exact_excerpts_and_fresh_distinct_publishers(self):
        passages=source_passages('S1',QUOTE,SCOPE,{'products':'production equipment'})+source_passages('S2','Live production workflows increasingly depend on portable audio links.',SCOPE,{'products':'production equipment'})
        refs=[SourceEvidence(passage_id='S1-P1'),SourceEvidence(passage_id='S2-P1')]
        accepted,rejected=validate_drafts([draft(refs)],[source(),source('S2','ibc.org')],passages)
        self.assertEqual(accepted[0]['support'],'multi_source')
        self.assertFalse(rejected)
        copied = [dict(passages[0]), dict(passages[-1], excerpt=passages[0]['excerpt'])]
        repeated, _ = validate_drafts([draft(refs)],[source(),source('S2','ibc.org')],copied)
        self.assertEqual(repeated[0]['support'],'single_source')
        accepted,rejected=validate_drafts([draft(refs)],[source(),source('S2','ibc.org','stale')],passages)
        self.assertFalse(accepted);self.assertEqual(len(rejected),1)
        fabricated=SourceEvidence(passage_id='S1-P999')
        self.assertFalse(validate_drafts([draft([fabricated])],[source()],passages)[0])

    def test_different_statistics_do_not_corroborate_one_signal(self):
        passages = [
            {'passage_id':'S1-P1','source_id':'S1','excerpt':'The channel recorded 20 million views.'},
            {'passage_id':'S2-P1','source_id':'S2','excerpt':'The channel grew its subscribers by 7 percent.'},
        ]
        refs = [SourceEvidence(passage_id=passage['passage_id']) for passage in passages]
        sources = [source(), source('S2', 'ibc.org')]
        mixed = draft(refs).model_copy(update={'observation':'The channel recorded 20 million views and grew by 7%.'})
        accepted, rejected = validate_drafts([mixed], sources, passages)
        self.assertFalse(accepted)
        self.assertEqual(len(rejected), 1)
        views = mixed.model_copy(update={'observation':'The channel recorded 20 million views.'})
        accepted, _ = validate_drafts([views], sources, passages)
        self.assertEqual(accepted[0]['support'], 'single_source')
        same_article = [passages[0], {**passages[1], 'source_id':'S1', 'passage_id':'S1-P2'}]
        local_refs = [SourceEvidence(passage_id=item['passage_id']) for item in same_article]
        accepted, _ = validate_drafts([mixed.model_copy(update={'evidence':local_refs})], sources, same_article)
        self.assertEqual(accepted[0]['support'], 'single_source')
        self.assertEqual(len(accepted[0]['evidence']), 2)

    def test_ready_signal_keeps_a_specific_brand_action_with_evidence(self):
        passages = source_passages('S1',QUOTE,SCOPE,{})
        item = draft([SourceEvidence(passage_id='S1-P1')])
        item.brand_action = TrendAction(placement='Product page', change='Demonstrate the mobile setup', measure='Compare reader comprehension')
        accepted, _ = validate_drafts([item], [source()], passages)
        self.assertEqual(accepted[0]['brand_action'], item.brand_action.model_dump())
        self.assertEqual(accepted[0]['evidence'][0]['excerpt'], QUOTE)

    def test_one_article_does_not_fill_the_briefing(self):
        single = {'name':'First', 'support':'single_source', 'evidence':[{'source_id':'S1'}]}
        rejected = []
        self.assertEqual(diverse_signals([single, {**single, 'name':'Second'}], rejected), [single])
        self.assertEqual(rejected[0]['name'], 'Second')

    def test_scope_freshness_and_explicit_market(self):
        a,b=snapshot('Global'),snapshot('India')
        self.assertIsNone(select_snapshot([a,b],BRIEF)[0])
        self.assertEqual(select_snapshot([a,b],BRIEF,'India')[0]['id'],'India')
        self.assertIsNone(select_snapshot([a],{**BRIEF,'channel':'Email'})[0])
        self.assertIsNone(select_snapshot([snapshot(expiry=today()-timedelta(days=1))],BRIEF)[0])
        briefing = snapshot()
        briefing['scope']['mode'] = 'overall'
        self.assertIsNone(select_snapshot([briefing],BRIEF)[0])

    def test_trend_review_downgrades_missing_visual_support(self):
        assessment={'trend_id':'TR1','status':'opportunity','observation':'A device is visible.','reason':'Relevant','recommendation':'Test a product image','validation':'Test','reference_status':'valid_references','evidence_ids':['IMAGE'],'verification':{'verdict':'uncertain'}}
        result=finalize_trend_review(snapshot(),[assessment],'')
        self.assertEqual(result['status'],'needs_review')
        self.assertEqual(result['recommendations'][0]['recommendation_review']['status'],'needs_review')
        self.assertEqual(result['assessments'][0]['source_ids'],['S1'])
        self.assertEqual(result['relevance']['TR1'],'skip')
        self.assertFalse(finalize_trend_review(snapshot(),[{**assessment,'trend_id':'invented'}],'')['assessments'])

    def test_wireless_mobility_does_not_prove_named_technology(self):
        research=snapshot()
        research['trends'][0].update({'name':'Cellular and 5G integration','signal_type':'industry_development'})
        assessment={'trend_id':'TR1','status':'present','observation':'DECT wireless roaming is visible.','reason':'Mobility is related.','recommendation':'','validation':'','reference_status':'valid_references','evidence_ids':['T1'],'verification':{'verdict':'supported'}}
        regions=[SimpleNamespace(text='DECT wireless and seamless roaming',confidence=1.0)]
        result=finalize_trend_review(research,[assessment],'',regions)
        self.assertEqual(result['assessments'][0]['status'],'related')
        self.assertIn('5G',result['assessments'][0]['capability_review']['unverified_terms'])
        proposal={**assessment,'status':'opportunity','recommendation':'Add 5G connectivity to the headline.'}
        result=finalize_trend_review(research,[proposal],'',regions)
        self.assertEqual(result['recommendations'][0]['recommendation_review']['status'],'needs_review')

    def test_research_snapshots_are_company_scoped(self):
        with tempfile.TemporaryDirectory() as d, patch('brandqa.api.ReportStore',side_effect=lambda:ReportStore(Path(d)/'test.db')), \
             patch('brandqa.api.research_trends',return_value={**{k:v for k,v in snapshot().items() if k!='id'},
                                                           'company_context':{'industry':'','products':''}}):
            client=TestClient(app)
            a=client.post('/api/brands',json={'name':'A','rules':{}}).json()['id']
            b=client.post('/api/brands',json={'name':'B','rules':{}}).json()['id']
            research=client.post(f'/api/brands/{a}/trends/research',json=SCOPE)
            self.assertEqual(research.status_code,200,research.text)
            self.assertEqual(client.get(f'/api/brands/{a}/trends').json()[0]['id'],research.json()['id'])
            cached=client.post(f'/api/brands/{a}/trends/research',json=SCOPE)
            self.assertEqual(cached.json()['id'],research.json()['id'])
            fresh=client.post(f'/api/brands/{a}/trends/research?force=true',json=SCOPE)
            self.assertEqual(fresh.status_code,200,fresh.text)
            self.assertNotEqual(fresh.json()['id'],research.json()['id'])
            self.assertFalse(client.get(f'/api/brands/{b}/trends').json())
            self.assertEqual(client.post(f'/api/brands/{b}/trends/{research.json()["id"]}/revalidate').status_code,404)
            verified=client.post(f'/api/brands/{a}/trends/{research.json()["id"]}/revalidate')
            self.assertEqual(verified.status_code,200,verified.text)
            self.assertEqual(client.post(f'/api/brands/{a}/trends/research',json={**SCOPE,'market':''}).status_code,422)
            monitor_path = f'/api/brands/{a}/trends/monitor'
            self.assertIsNone(client.get(monitor_path).json())
            self.assertEqual(client.put(f'/api/brands/{b}/trends/monitor', json={'research_id':research.json()['id']}).status_code,404)
            enabled = client.put(monitor_path,json={'research_id':research.json()['id']})
            self.assertEqual(enabled.status_code,200,enabled.text)
            with patch('brandqa.trend_monitor.research_trends', return_value={k:v for k,v in snapshot().items() if k!='id'}):
                refreshed = client.post(monitor_path+'/refresh')
            self.assertEqual(refreshed.status_code,200,refreshed.text)
            self.assertNotEqual(refreshed.json()['latest_id'],research.json()['id'])
            self.assertIsNone(client.put(monitor_path,json={'research_id':None}).json())
