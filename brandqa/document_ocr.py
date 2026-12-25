"""Azure Document Intelligence Read adapter for the shared OCR region format."""

import io
import os
import time
from urllib.parse import urlsplit

import httpx
from PIL import Image


class DocumentOCRError(RuntimeError):
    """Azure could not return an OCR result."""


def document_ocr_config(use_foundry=False):
    endpoint = os.getenv('AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT', '').strip()
    key = os.getenv('AZURE_DOCUMENT_INTELLIGENCE_KEY', '').strip()
    if endpoint and key:
        return endpoint.rstrip('/'), key
    if use_foundry or os.getenv('AZURE_DOCUMENT_INTELLIGENCE_USE_FOUNDRY') == '1':
        foundry = urlsplit(os.getenv('AZURE_OPENAI_ENDPOINT', '').strip())
        if foundry.scheme == 'https' and foundry.hostname and foundry.hostname.endswith('.services.ai.azure.com'):
            return f'{foundry.scheme}://{foundry.netloc}', os.getenv('AZURE_OPENAI_API_KEY', '').strip()
    return '', ''


class AzureDocumentOCR:
    def __init__(self, endpoint, api_key):
        self.endpoint = endpoint
        self.api_key = api_key

    def predict(self, bgr):
        image = Image.fromarray(bgr[:, :, ::-1])
        image.thumbnail((2500, 2500))
        with io.BytesIO() as buffer:
            image.save(buffer, format='JPEG', quality=95)
            content = buffer.getvalue()
        headers = {'Ocp-Apim-Subscription-Key': self.api_key}
        try:
            origin = urlsplit(self.endpoint)
            deadline = time.monotonic() + 22
            with httpx.Client(headers=headers, timeout=8) as client:
                response = client.post(f'{self.endpoint}/documentintelligence/documentModels/prebuilt-read:analyze',
                                       params={'api-version': '2024-11-30'},
                                       headers={'Content-Type': 'application/octet-stream'}, content=content)
                response.raise_for_status()
                location = urlsplit(response.headers['Operation-Location'])
                if (location.scheme, location.netloc) != (origin.scheme, origin.netloc):
                    raise DocumentOCRError('Azure OCR returned an unexpected result URL.')
                while time.monotonic() < deadline:
                    time.sleep(.7)
                    response = client.get(location.geturl())
                    response.raise_for_status()
                    result = response.json()
                    if result['status'] == 'succeeded':
                        return [parse_regions(result['analyzeResult'], bgr.shape[1] / image.width, bgr.shape[0] / image.height)]
                    if result['status'] not in ('notStarted', 'running'):
                        break
            raise DocumentOCRError('Azure OCR did not complete within the review window.')
        except httpx.HTTPStatusError as exc:
            raise DocumentOCRError(f'Azure OCR returned HTTP {exc.response.status_code}.') from exc
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            raise DocumentOCRError('Azure OCR unavailable.') from exc


def parse_regions(result, scale_x, scale_y):
    texts, scores, polygons = [], [], []
    for page in result.get('pages', []):
        words = page.get('words', [])
        for line in page.get('lines', []):
            coordinates = line.get('polygon', [])
            if len(coordinates) < 6 or not line.get('content'):
                continue
            scores_in_line = []
            for span in line.get('spans', []):
                start = span['offset']
                end = start + span['length']
                scores_in_line.extend(w.get('confidence', 0) for w in words if start <= w['span']['offset'] < end)
            texts.append(line['content'])
            scores.append(sum(scores_in_line) / len(scores_in_line) if scores_in_line else 0)
            polygons.append([[round(x * scale_x), round(y * scale_y)] for x, y in zip(coordinates[::2], coordinates[1::2])])
    return {'rec_texts': texts, 'rec_scores': scores, 'rec_polys': polygons}
