import unittest
from types import SimpleNamespace

from brandqa.competitor import comparable_creatives
from brandqa.creative_review import creative_review, validate_roles
from brandqa.trends import finalize_trend_review, reusable_snapshot, today


class CreativeReviewTests(unittest.TestCase):
    image = {'image':{'width':1000,'height':1200}, 'regions':[
        {'id':'T1','text':'Shop now','confidence':.96,'box':[100,310,230,332]},
        {'id':'T2','text':'Protein for your routine','confidence':.95,'box':[100,100,420,170]},
        {'id':'T3','text':'Vertical logo','confidence':.95,'box':[0,100,20,300]},
    ]}

    def test_mobile_measurement_and_cta_keep_original_region_ids(self):
        result = creative_review(self.image)
        self.assertEqual(result['roles']['cta']['evidence_ids'], ['T1'])
        self.assertEqual(result['largest_text']['evidence_ids'], ['T2'])
        self.assertEqual(result['readability']['evidence_ids'], ['T1'])
        self.assertIn('7 px', result['readability']['reason'])
        roles = [SimpleNamespace(role='cta',text='Buy now',evidence_ids=['T1'])]
        regions = [SimpleNamespace(**r) for r in self.image['regions']]
        self.assertEqual(validate_roles(roles, regions), [])

    def test_rank_with_two_relevant_and_one_unrelated_ad(self):
        def record(id, category, channel):
            return {'id':id,'category':category,'market':'IN','platforms':[channel],'has_image':True,
                    'asset':{'width':600,'height':900},'url':'https://www.facebook.com/post','cta':'Learn more'}
        ads = [record('unrelated','footwear','instagram'),record('adjacent','sports nutrition','facebook'),
               record('closest','sports nutrition','instagram')]
        result = comparable_creatives(self.image,{'category':'sports nutrition','market':'India','channel':'Instagram feed'},
                                      [({'id':'brand','name':'Public advertiser'},ads)])
        self.assertEqual([m['id'] for m in result['matches']], ['closest','adjacent'])
        self.assertIn('Channel',result['matches'][0]['matches'])
        self.assertIn('Channel',result['matches'][1]['different'])
        self.assertIn('action wording',result['matches'][0]['test_idea'])

    def test_trend_signal_requires_sources_and_creative_evidence(self):
        evidence = [{'source_id':'S1','excerpt':'New buyers rely on simple labels for choosing a nutrition product.'}]
        sources = [{'id':'S1','domain':'example.org','access':'verified','freshness':'fresh'}]
        snapshot = {'id':'sample','scope':{},'searched_date':'2026-01-01','notice':'sample','sources':sources,
                    'trends':[{'id':'TR1','name':'Nutrition label education','evidence':evidence}]}
        finding = {'trend_id':'TR1','status':'opportunity','observation':'The product label is visible.',
                   'evidence_ids':['T2'],'reference_status':'valid_references','verification':{'verdict':'supported'},
                   'recommendation':'Add a short serving-size explanation beside the label.'}
        self.assertEqual(finalize_trend_review(snapshot,[dict(finding)],'')['relevance']['TR1'],'worth_testing')
        sources.append(dict(sources[0],id='S2',domain='another.org'))
        evidence.append({'source_id':'S2','excerpt':'Clear explanations of product quantity are valued by shoppers.'})
        self.assertEqual(finalize_trend_review(snapshot,[dict(finding)],'')['relevance']['TR1'],'relevant')
        self.assertEqual(finalize_trend_review(snapshot,[dict(finding, status='not_applicable')],'')['relevance']['TR1'],'skip')
        origin = finalize_trend_review(snapshot,[dict(finding, recommendation='Add a made in India badge.')],'')
        self.assertEqual(origin['relevance']['TR1'],'skip')
        self.assertEqual(origin['recommendations'][0]['recommendation_review']['status'],'needs_review')

    def test_trend_cache_reuses_only_same_current_scope(self):
        scope = {'market':'India','category':'sports nutrition'}
        snapshot = {'status':'ready','trends':[{}],'expires_date':today().isoformat(),
                    'company_context':{'industry':'nutrition','products':'whey'},'scope':scope}
        company = {'industry':'Nutrition','products':'Whey'}
        self.assertIs(reusable_snapshot([snapshot],scope,company),snapshot)
        self.assertIsNone(reusable_snapshot([snapshot],{**scope,'category':'footwear'},company))
