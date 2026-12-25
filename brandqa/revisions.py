"""Plan a change from a saved recommendation and show evidence on the revised asset."""
from collections import Counter
from datetime import datetime, timezone
import re


def planned_change(image, index):
    conclusion = (image.get('analysis') or {}).get('conclusion') or image.get('local_conclusion') or {}
    options = conclusion.get('next_steps') or []
    if not 0 <= index < len(options):
        raise ValueError('Choose an action from the saved report.')
    step = options[index]
    if not step.get('change') or not step.get('evidence_ids'):
        raise ValueError('Choose an action with supporting evidence.')
    return {'step_index':index, 'change':step['change'], 'category':step.get('category',''),
            'reason':step.get('reason',''), 'validation':step.get('validation',''), 'evidence_ids':step['evidence_ids'],
            'saved_at':datetime.now(timezone.utc).isoformat()}


def compare_revision_text(original, revision):
    if any(image.get('ocr_error') for image in (original,revision)):
        return {'status':'unavailable', 'added':[], 'removed':[]}

    def lines(image):
        return Counter(' '.join(re.findall(r'[^\W_]+', region['text'].casefold()))
                       for region in image.get('regions',[]) if region.get('text') and region.get('confidence',0) >= .8)

    before, after = lines(original), lines(revision)
    if not before or not after:
        return {'status':'unavailable', 'added':[], 'removed':[]}
    return {'status':'available', 'added':[item for item in (after-before) if item][:12],
            'removed':[item for item in (before-after) if item][:12]}
