import unittest
from brandqa.evaluation import build_evaluation, FINDING_CRITERIA, WEIGHTS


class EvaluationTests(unittest.TestCase):
    def test_missing_inputs_are_not_scored_or_counted(self):
        report=build_evaluation({'analysis':None,'regions':[]})
        self.assertEqual(len(report['dimensions']),7)
        self.assertEqual(report['dimensions_with_evidence'],0)
        self.assertIsNone(report['score'])
        self.assertTrue(all(x['score'] is None for x in report['dimensions']))
        self.assertEqual([x['status'] for x in report['dimensions'][-2:]], ['not_available','not_available'])
        self.assertIn('No brand profile',report['dimensions'][0]['missing'][0])

    def test_five_sources_count_without_claiming_overall_quality(self):
        finding=lambda category: {'category':category,'status':'needs_attention','observation':'Observed',
                                  'evidence_ids':['T1'],'reference_status':'valid_references','recommendation':'Test'}
        brand={'checks':[{'area':'logo','status':'pass','observation':'Mark','evidence_ids':['IMAGE'],'rule':'Show mark'}]}
        audience={'findings':[{'observation':'Person shown','reference_status':'valid_references','image_evidence_ids':['IMAGE'],'recommendation':'Test'}]}
        design={'areas':[{'area':'contrast','status':'reported','items':[{'status':'observed','principle_status':'valid_principles','reference_status':'valid_references','observation':'Contrast','evidence_ids':['T1']}]}]}
        image={'analysis':{'findings':[finding('Messaging'),finding('Campaign alignment')],'design_breakdown':design},
               'brand_consistency':brand,'audience_review':audience,'regions':[{'id':'T1'}]}
        brief={'audience':'Runners','audience_needs':'Comfort','objective':'Awareness','channel':'Poster'}
        result=build_evaluation(image,brief,{'rules':{'logo':'Show mark'}})
        self.assertEqual(result['dimensions_with_evidence'],5)
        self.assertEqual(result['dimensions'][0]['evidence'][0]['rule'],'Show mark')
        self.assertIsNone(result['score'])
        self.assertIn('Source for audience',result['dimensions'][2]['missing'][0])

    def test_unsupported_conflicting_and_downgraded_findings_do_not_count(self):
        finding={'category':'Messaging','status':'needs_attention','observation':'Claim','evidence_ids':['T1'],
                 'reference_status':'valid_references','color_evidence_review':{'status':'conflict'}}
        image={'regions':[{'id':'T1'}],'analysis':{'findings':[finding]},
               'brand_consistency':{'checks':[{'area':'logo','status':'pass','observation':'Logo','evidence_ids':['IMAGE']}]},
               'multi_agent':{'brand':{'checks':[{'area':'logo','status':'needs_review','observation':'Logo','evidence_ids':['IMAGE']}]},
                              'audience':{'findings':[{'observation':'Claim','reference_status':'valid_references','review_required':True,'image_evidence_ids':['IMAGE']}]}}}
        result=build_evaluation(image,{'audience':'Runners','audience_needs':'Comfort'},{'rules':{'logo':'Logo'}})
        self.assertEqual(result['dimensions_with_evidence'],0)
        self.assertIn('require human review', ' '.join(result['dimensions'][0]['missing']))

    def test_campaign_finding_does_not_count_without_objective(self):
        finding={'category':'Campaign alignment','observation':'Claim','evidence_ids':['IMAGE'],'reference_status':'valid_references'}
        result=build_evaluation({'analysis':{'findings':[finding]}}, {'channel':'Poster'})
        self.assertFalse(result['dimensions'][4]['evidence_present'])

    def test_weighted_score_and_critical_override(self):
        findings = [dict(category=category, status='strength', observation='Supported visible detail.',
                         evidence_ids=['IMAGE'], reference_status='valid_references', verification={'verdict':'supported'})
                    for criteria in FINDING_CRITERIA.values() for _,category in criteria]
        brand = {'checks':[{'area':'logo','status':'fail','observation':'Wrong approved mark.','evidence_ids':['IMAGE']}]}
        history = {'cohort':{'sample_data':False}, 'evidence':[{'id':f'H{i}','eligible':True} for i in range(4)],
                   'patterns':[{'label':'Copy','current':'concise','better':'concise','groups':[
                       {'value':'concise','count':2,'evidence_ids':['H0','H1']},{'value':'longer','count':2,'evidence_ids':['H2','H3']}]}]}
        trends = {'trends':[{'id':'TR1','name':'Trend'}], 'assessments':[dict(trend_id='TR1',status='related',observation='Visible',reason='Related',evidence_ids=['IMAGE'],source_ids=['S1'],reference_status='valid_references',verification={'verdict':'supported'})]}
        image = {'analysis':{'findings':findings},'brand_consistency':brand,'historical':history,'trends':trends}
        brief = {'objective':'Awareness','channel':'Poster','audience':'Runners','audience_needs':'Comfort','audience_source':'Interview'}
        result = build_evaluation(image,brief,{'rules':{'logo':'Approved mark'}})
        self.assertEqual(sum(WEIGHTS.values()),100)
        self.assertEqual(result['assessed_weight'],100)
        self.assertEqual(result['score'],75)
        self.assertEqual(result['decision'],'critical_review')
        self.assertEqual(result['critical_violations'],['Logo'])
        image['historical']['cohort']['sample_data']=True
        result=build_evaluation(image,brief,{'rules':{'logo':'Approved mark'}})
        self.assertIsNone(result['score'])
        self.assertEqual(result['assessed_weight'],90)
        self.assertEqual(result['provisional_score'],72.2)

    def test_duplicate_or_unverified_finding_does_not_inflate_coverage(self):
        f={'category':'Messaging: clarity','status':'strength','observation':'Headline','evidence_ids':['IMAGE'],
           'reference_status':'valid_references','verification':{'verdict':'supported'}}
        result=build_evaluation({'analysis':{'findings':[f,f,{**f,'status':'needs_attention'}, {**f,'category':'Messaging: value proposition','verification':{'verdict':'uncertain'}}]}})
        self.assertEqual(result['assessed_weight'],7.5)
        self.assertEqual(result['provisional_score'],50)
        self.assertEqual(result['dimensions'][1]['criteria'][0]['status'],'partial')


if __name__=='__main__': unittest.main()
