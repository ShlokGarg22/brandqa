"""Run from repository root: python -m tests.run_claim_review_benchmark (or python tests/run_claim_review_benchmark.py)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from dotenv import load_dotenv
from PIL import Image
from brandqa.azure import azure_client
from brandqa.verification import verify_claims
import os


def main():
    load_dotenv(ROOT / '.env')
    fixture = json.loads((ROOT / 'tests/fixtures/claim_review_cases.json').read_text(encoding='utf-8'))
    images = [(key, Image.open(ROOT / path).convert('RGB')) for key, path in fixture['images'].items()]
    claims = [{k: v for k, v in claim.items() if k != 'expected'} for claim in fixture['claims']]
    results = verify_claims(azure_client(), os.getenv('AZURE_OPENAI_DEPLOYMENT', ''), images, claims)
    rows = []
    for claim in fixture['claims']:
        result = results.get(claim['claim_id'], {'verdict': 'unavailable', 'reason': 'Missing review'})
        rows.append({'claim_id': claim['claim_id'], 'expected': claim['expected'], **result,
                     'correct': result['verdict'] == claim['expected']})
    output = {'description': fixture['description'], 'correct': sum(row['correct'] for row in rows), 'total': len(rows), 'results': rows}
    output_path = ROOT / 'data/brand-samples/claim-review-benchmark.json'
    output_path.write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(output, indent=2, ensure_ascii=False))
    return 0 if all(row['correct'] for row in rows) else 1


if __name__ == '__main__':
    raise SystemExit(main())
