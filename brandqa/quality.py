"""Versioned, locally stored benchmark results for the evidence workflow."""
import json
import os
import uuid
import hashlib
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image
from .agent_workflow import run_workflow
from .regions import Region

ROOT = Path(__file__).resolve().parent.parent
RUNS = ROOT / 'data' / 'quality-runs'
FIXTURE = ROOT / 'tests' / 'fixtures' / 'agent_workflow_cases.json'


def metrics(results):
    bad = [r for r in results if r['expected'] != 'supported']
    good = [r for r in results if r['expected'] == 'supported']
    available = lambda r: r['review'] != 'unavailable'
    return {'total':len(results), 'incorrect_total':len(bad),
            'incorrect_flagged':sum(r['flagged'] and available(r) for r in bad),
            'incorrect_missed':sum(not r['flagged'] and available(r) for r in bad),
            'supported_total':len(good), 'supported_flagged':sum(r['flagged'] and available(r) for r in good),
            'unavailable':sum(not available(r) for r in results)}


def run_benchmark(repeats=1):
    if not 1 <= repeats <= 3:
        raise ValueError('Choose one to three repetitions.')
    fixture_bytes = FIXTURE.read_bytes()
    fixture = json.loads(fixture_bytes.decode('utf-8'))
    prior_path = ROOT / 'data' / 'brand-samples' / 'design-principles-retest.json'
    if not prior_path.exists():
        raise ValueError('Saved sample OCR is missing; restore the brand-samples data first.')
    prior = json.loads(prior_path.read_text(encoding='utf-8'))
    ocr = {x['name']: [Region(**r) for r in x['regions']] for x in prior['images']}
    runs = []
    for repeat in range(repeats):
        results = []
        for case in fixture['cases']:
            if case['image'] not in ocr:
                raise ValueError('Sample OCR missing for ' + case['image'])
            image_path = ROOT / 'data' / 'brand-samples' / 'analysis-copies' / case['image']
            if not image_path.exists():
                raise ValueError('Sample image missing: ' + case['image'])
            image = Image.open(image_path).convert('RGB')
            checks = [{k:v for k,v in c.items() if k != 'expected'} for c in case['brand']]
            findings = [{k:v for k,v in f.items() if k != 'expected'} for f in case['audience']]
            brand = {'checks':checks, 'passed':sum(c['status']=='pass' for c in checks), 'assessed':len(checks), 'score':None}
            audience = {'input':case['audience_input'], 'findings':findings}
            output = run_workflow(image, ocr[case['image']], brand, audience)
            revised_checks = output['brand']['checks']
            for i, c in enumerate(case['brand']):
                key = 'brand:' + c['area']; reviewed = revised_checks[i]; ev = reviewed.get('evidence_review', {})
                focused = reviewed.get('face_evidence_review') or reviewed.get('text_evidence_review') or reviewed.get('color_evidence_review')
                review = ev.get('verdict','unavailable')
                if focused and focused['status'] == 'unavailable': review = 'unavailable'
                results.append({'image':case['image'], 'claim':key, 'expected':c['expected'], 'review':review,
                                'reason':focused['reason'] if focused and reviewed['status'] == 'needs_review' else ev.get('reason','No review'),
                                'flagged':key in output['flagged']})
            for i, f in enumerate(case['audience']):
                key = f'audience:{i}'; reviewed = output['audience']['findings'][i]; ev = reviewed.get('evidence_review', {})
                results.append({'image':case['image'], 'claim':key, 'expected':f['expected'], 'review':ev.get('verdict','unavailable'),
                                'reason':ev.get('reason','No review'), 'flagged':key in output['flagged']})
        runs.append({'iteration':repeat+1, 'metrics':metrics(results), 'results':results})
    run = {'id':str(uuid.uuid4()), 'created_at':datetime.now(timezone.utc).isoformat(), 'model_deployment':os.getenv('AZURE_OPENAI_DEPLOYMENT',''),
           'fixture_sha256':hashlib.sha256(fixture_bytes).hexdigest(),
           'description':fixture['description'], 'test_cases':fixture['cases'], 'repetitions':runs,
           'notice':'Seeded test cases with human labels and synthetic rules; not a production accuracy estimate. Unavailable reviews are counted separately.'}
    RUNS.mkdir(parents=True, exist_ok=True)
    temp = RUNS / (run['id'] + '.tmp')
    temp.write_text(json.dumps(run, ensure_ascii=False, indent=2), encoding='utf-8')
    temp.replace(RUNS / (run['id'] + '.json'))
    return run


def list_runs():
    if not RUNS.exists(): return []
    records = []
    for path in sorted(RUNS.glob('*.json'), key=lambda p:p.stat().st_mtime, reverse=True)[:30]:
        try:
            item = json.loads(path.read_text(encoding='utf-8'))
            records.append({'id':item['id'], 'created_at':item['created_at'], 'repetitions':len(item['repetitions'])})
        except (OSError, ValueError, KeyError):
            continue
    return records


def get_run(run_id):
    try:
        uuid.UUID(run_id)
        return json.loads((RUNS / (run_id + '.json')).read_text(encoding='utf-8'))
    except (ValueError, OSError) as exc:
        raise KeyError('Quality run not found') from exc
