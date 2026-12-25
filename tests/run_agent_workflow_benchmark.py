"""Run labeled evidence-review benchmark; uses saved sample images and Azure credentials."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv
from PIL import Image
from brandqa.agent_workflow import review_evidence, coordinate
from brandqa.regions import Region


def main():
    load_dotenv(ROOT / '.env')
    fixture = json.loads((ROOT / 'tests/fixtures/agent_workflow_cases.json').read_text(encoding='utf-8'))
    old = json.loads((ROOT / 'data/brand-samples/design-principles-retest.json').read_text(encoding='utf-8'))
    regions_by_name = {x['name']: [Region(**r) for r in x['regions']] for x in old['images']}
    results = []
    for case in fixture['cases']:
        checks = [{k:v for k,v in c.items() if k != 'expected'} for c in case['brand']]
        findings = [{k:v for k,v in f.items() if k != 'expected'} for f in case['audience']]
        brand = {'checks':checks, 'passed':len(checks), 'assessed':len(checks), 'score':None}
        audience = {'input':case['audience_input'], 'findings':findings}
        image = Image.open(ROOT / 'data/brand-samples/analysis-copies' / case['image']).convert('RGB')
        reviews, status = review_evidence(image, regions_by_name[case['image']], brand, audience)
        coordinated = coordinate(brand, audience, reviews, status)
        for i, c in enumerate(case['brand']):
            key = 'brand:' + c['area']; verdict = reviews.get(key, {'verdict':'unavailable','reason':'No review'})
            results.append({'image':case['image'], 'claim':key, 'expected':c['expected'], 'review':verdict['verdict'],
                            'reason':verdict['reason'], 'flagged':key in coordinated['flagged']})
        for i, f in enumerate(case['audience']):
            key = f'audience:{i}'; verdict = reviews.get(key, {'verdict':'unavailable','reason':'No review'})
            results.append({'image':case['image'], 'claim':key, 'expected':f['expected'], 'review':verdict['verdict'],
                            'reason':verdict['reason'], 'flagged':key in coordinated['flagged']})
    bad = [x for x in results if x['expected'] != 'supported']
    good = [x for x in results if x['expected'] == 'supported']
    report = {'description':fixture['description'], 'baseline_bad_claims_accepted':len(bad),
              'agent_bad_claims_flagged':sum(x['flagged'] for x in bad), 'bad_claims_total':len(bad),
              'supported_claims_flagged':sum(x['flagged'] for x in good), 'supported_claims_total':len(good), 'results':results}
    (ROOT / 'data/brand-samples/agent-workflow-benchmark.json').write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(report, indent=2, ensure_ascii=False), flush=True)


if __name__ == '__main__': main()
