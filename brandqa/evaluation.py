"""Evidence inventory and deterministic, versioned creative evaluation rubric."""
import re
from .brand import AREAS
from .recommendations import displayed_recommendation

RUBRIC_VERSION = 1
WEIGHTS = {'brand': 20, 'messaging': 15, 'audience': 20, 'trends': 10,
           'creative': 15, 'historical': 10, 'campaign': 10}
FINDING_CRITERIA = {
    'messaging': [('Message clarity', 'Messaging: clarity'), ('Value proposition', 'Messaging: value proposition')],
    'creative': [('Typography', 'Creative: typography'), ('Hierarchy and hook', 'Creative: hierarchy'),
                 ('Contrast', 'Creative: contrast'), ('Composition', 'Creative: composition'),
                 ('Concept and storytelling', 'Creative: concept')],
    'campaign': [('Objective fit', 'Campaign alignment: objective'), ('Placement fit', 'Campaign alignment: channel'),
                 ('Key message fit', 'Campaign alignment: key message'), ('Desired action fit', 'Campaign alignment: desired action')],
    'audience': [('Fit to stated audience needs', 'Audience alignment')],
}


def criterion(label, candidates=(), reason='No verified assessment for this criterion.', critical=False):
    """Combine directional evidence once per criterion; disagreement stays partial."""
    candidates = list(candidates)
    states = {c['points'] for c in candidates}
    points = (next(iter(states)) if len(states) == 1 else .5) if states else None
    status = {1: 'pass', .5: 'partial', 0: 'fail', None: 'unassessed'}[points]
    return {'label': label, 'status': status, 'points': points,
            'severity': 'critical' if critical and points == 0 else 'major' if points == 0 else 'review' if points in (.5, None) else 'none',
            'confidence': 'unavailable' if points is None else 'limited' if points == .5 else 'evidence_linked',
            'explanation': (' '.join(dict.fromkeys(c['observation'] for c in candidates)) if candidates else reason),
            'evidence_ids': list(dict.fromkeys(ref for c in candidates for ref in c['evidence_ids']))}


def rubric_findings(findings, category):
    return [{'points': 1 if f['status'] == 'strength' else 0, 'observation': ' '.join(filter(None, (f['observation'], f.get('interpretation', '')))), 'evidence_ids': f['evidence_ids']}
            for f in findings if f.get('category', '').strip().casefold() == category.casefold()
            and f.get('status') in ('strength', 'needs_attention') and f.get('observation') and f.get('evidence_ids')
            and usable(f) and (f.get('verification') or {}).get('verdict') == 'supported']


def scorecard(areas, image, brief, profile, brand, findings):
    criteria = {}
    rules = (profile or {}).get('rules', {})
    configured = [key for key in AREAS if str(rules.get(key, '')).strip()]
    checks = brand.get('checks', [])
    claim_review = image.get('claim_review')
    criteria['brand'] = []
    for key in configured:
        matches = [c for c in checks if c.get('area') == key]
        candidates = [{'points': int(c['status'] == 'pass'), 'observation': ' '.join(filter(None, (c['observation'], c.get('reason', '')))), 'evidence_ids': c['evidence_ids']}
                      for c in matches if len(matches) == 1 and c.get('status') in ('pass', 'fail') and c.get('observation') and c.get('evidence_ids')]
        rule = str(rules.get(key, ''))
        if key == 'required_wording' and claim_review and claim_review['status'] != 'verified' and re.search(r'\b(?:numeric|nutrition|quantity|serving|units?)\b', rule, re.I):
            candidates = [c for c in candidates if c['points'] == 0]
        criteria['brand'].append(criterion(key.replace('_', ' ').title(), candidates, 'Configured rule requires evidence review.',
                                          critical=key in ('logo', 'required_wording', 'prohibited_wording')))
    if not configured:
        criteria['brand'].append(criterion('Approved brand rules', reason='Supply and approve brand guidelines.'))
    if claim_review:
        claims = claim_review['claims']
        failures = [c for c in claims if c['status'] == 'mismatch']
        validated = failures if failures else claims if claim_review['status'] == 'verified' else []
        candidates = [{'points': int(c['status'] == 'verified'), 'observation': c['reason'],
                       'evidence_ids': c['evidence_ids']} for c in validated]
        criteria['brand'].append(criterion('Product claim verification', candidates,
                                          claim_review.get('reason') or 'Review uncertain nutrition claims before approval.',
                                          critical=True))

    for dimension in ('messaging', 'creative', 'campaign', 'audience'):
        entries = []
        for label, category in FINDING_CRITERIA[dimension]:
            if dimension == 'campaign':
                field = category.split(': ')[1].replace(' ', '_')
                if field in ('key_message', 'desired_action') and not brief.get(field):
                    continue
                if not brief.get(field):
                    entries.append(criterion(label, reason='Supply the corresponding campaign brief field.'))
                    continue
            if dimension == 'audience' and not (brief.get('audience') and brief.get('audience_source') and (brief.get('audience_needs') or brief.get('audience_interests'))):
                entries.append(criterion(label, reason='Supply an audience, needs or interests, and their source.'))
                continue
            entries.append(criterion(label, rubric_findings(findings, category)))
        criteria[dimension] = entries

    trends = image.get('trends') or {}
    trend_ids = {t['id'] for t in trends.get('trends', [])}
    aligned = [{'points': 1 if a['status'] == 'present' else .5,
                'observation': a['observation'], 'evidence_ids': [*a['evidence_ids'], *a['source_ids']]}
               for a in trends.get('assessments', []) if a.get('trend_id') in trend_ids and a.get('status') in ('present', 'related')
               and a.get('observation') and a.get('evidence_ids') and a.get('source_ids') and usable(a)
               and (a.get('verification') or {}).get('verdict') == 'supported']
    # Relevant current alignment is sufficient; optional future trends are not mandatory defects.
    best_points = max((a['points'] for a in aligned), default=None)
    best = [a for a in aligned if a['points'] == best_points]
    criteria['trends'] = [criterion('Alignment with a verified current trend', best, 'No verified present or related trend. Future opportunities require separate review.')]

    history = image.get('historical') or {}
    cohort = history.get('cohort') or {}
    historical = []
    if cohort and not cohort.get('sample_data', True):
        eligible_ids = {c['id'] for c in history.get('evidence', []) if c.get('eligible')}
        for pattern in history.get('patterns', []):
            groups = pattern.get('groups', [])
            refs = [ref for g in groups for ref in g.get('evidence_ids', [])]
            if len(groups) != 2 or any(g.get('count', 0) < 2 for g in groups) or not refs or not set(refs) <= eligible_ids:
                continue
            if pattern.get('current') not in {g['value'] for g in groups}:
                continue
            historical.append({'points': int(pattern['current'] == pattern['better']), 'observation': f"Current {pattern['label']} matches the {'stronger' if pattern['current'] == pattern['better'] else 'weaker'} observed historical group.", 'evidence_ids': refs})
    for lesson in history.get('learned', []):
        if not lesson.get('sample_data', True) and lesson.get('evidence_ids') and lesson.get('current_group') and lesson.get('better_group'):
            historical.append({'points': int(lesson['current_group'] == lesson['better_group']),
                               'observation': lesson['observation'], 'evidence_ids': lesson['evidence_ids']})
    criteria['historical'] = [criterion('Fit to comparable historical performance patterns', historical, 'No relevant measured pattern from real, comparable campaign data.')]

    earned = assessed_weight = 0.0
    critical = []
    for area in areas:
        key = area['id']; weight = WEIGHTS[key]; entries = criteria[key]
        assessed = [c for c in entries if c['points'] is not None]
        contribution = weight * sum(c['points'] for c in assessed) / len(entries)
        assessed_share = weight * len(assessed) / len(entries)
        earned += contribution
        assessed_weight += assessed_share
        critical.extend(c['label'] for c in entries if c['severity'] == 'critical')
        area.update(weight=weight, criteria=entries, assessed_criteria=len(assessed), total_criteria=len(entries),
                    score=round(100 * sum(c['points'] for c in assessed) / len(assessed), 1) if assessed else None,
                    weighted_points=round(contribution, 2), assessed_weight=round(assessed_share, 2))
    complete = all(a['assessed_criteria'] == a['total_criteria'] for a in areas)
    return {'rubric_version': RUBRIC_VERSION, 'score': round(earned, 1) if complete else None,
            'provisional_score': round(100 * earned / assessed_weight, 1) if assessed_weight else None,
            'earned_points': round(earned, 2), 'assessed_weight': round(assessed_weight, 2),
            'critical_violations': critical, 'decision': 'critical_review' if critical else 'complete' if complete else 'incomplete'}


def usable(finding):
    color = finding.get('color_evidence_review') or {}
    return (finding.get('reference_status') == 'valid_references'
            and color.get('status', 'consistent') == 'consistent'
            and (finding.get('verification') or {}).get('verdict','supported') == 'supported')


def item(source, observation, refs, status, recommendation=''):
    return {'source':source, 'observation':observation, 'evidence_ids':refs or [],
            'status':status, 'recommendation':recommendation}


def build_evaluation(image, brief=None, brand_profile=None):
    brief = brief or {}
    analysis = image.get('analysis') or {}
    workflow = image.get('multi_agent') or {}
    brand = workflow.get('brand') or image.get('brand_consistency') or {}
    audience = workflow.get('audience') or image.get('audience_review') or {}
    findings = analysis.get('findings') or []
    areas = []

    def add(key, label, evidence, missing, available=True):
        status = 'evidence_available' if evidence else ('needs_review' if available else 'not_available')
        areas.append({'id':key, 'label':label, 'status':status, 'evidence_present':bool(evidence),
                      'evidence':evidence[:5], 'evidence_count':len(evidence), 'missing':missing,
                      'score':None})

    checks = brand.get('checks') or []
    brand_items = [{**item('Brand rule: ' + c.get('area', ''), c.get('observation', ''), c.get('evidence_ids'), c.get('status','')),
                    'rule':c.get('rule','')}
                   for c in checks if c.get('status') in ('pass', 'fail') and c.get('observation') and c.get('evidence_ids')]
    claim_review = image.get('claim_review')
    if claim_review and claim_review['status'] != 'verified' and re.search(r'\b(?:numeric|nutrition|quantity|serving|units?)\b', str(((brand_profile or {}).get('rules') or {}).get('required_wording', '')), re.I):
        brand_items = [entry for entry in brand_items if entry['source'] != 'Brand rule: required_wording' or entry['status'] != 'pass']
    brand_missing = []
    if not brand_profile: brand_missing.append('No brand profile was selected.')
    else:
        rules = brand_profile.get('rules') or {}
        missing_rules = sum(not str(rules.get(key, '')).strip() for key in AREAS)
        if missing_rules: brand_missing.append(f'{missing_rules} brand rule areas have no supplied rule.')
        uncertain = sum(c.get('status') == 'needs_review' for c in checks)
        if uncertain: brand_missing.append(f'{uncertain} brand checks require human review.')
        if brand.get('review_status') == 'unavailable': brand_missing.append('Brand review was unavailable.')
        if not checks: brand_missing.append('No brand review is available for this image.')
    add('brand', 'Brand consistency', brand_items, brand_missing)

    def selected(pattern):
        return [f for f in findings if re.search(pattern, f.get('category',''), re.I) and usable(f)]
    messages = selected(r'\b(?:messag\w*|copy|communication|value proposition)\b')
    message_items = [item('Creative finding: ' + f.get('category',''), f.get('observation',''), f.get('evidence_ids'), f.get('status',''), displayed_recommendation(f)) for f in messages if f.get('observation')]
    message_missing = []
    if not image.get('regions'): message_missing.append('No detected text is available; visual or message-only content may need manual review.')
    if image.get('analysis_error'): message_missing.append('Creative AI analysis was unavailable.')
    if not message_items: message_missing.append('No evidence-linked messaging assessment was returned.')
    add('messaging', 'Messaging', message_items, message_missing)

    audience_items = [item('Audience hypothesis', f.get('observation',''), f.get('image_evidence_ids'), 'hypothesis', displayed_recommendation(f))
                      for f in (audience.get('findings') or []) if f.get('reference_status') == 'valid_references' and not f.get('review_required') and f.get('observation')]
    audience_missing = []
    if not brief.get('audience'): audience_missing.append('Intended audience not provided.')
    if not (brief.get('audience_needs') or brief.get('audience_interests')): audience_missing.append('Audience needs and interests not provided.')
    if not brief.get('audience_source'): audience_missing.append('Source for audience information not provided.')
    if audience.get('status') == 'unavailable': audience_missing.append('Audience review was unavailable.')
    if not audience_items: audience_missing.append('No supported audience hypothesis is available.')
    add('audience', 'Audience alignment', audience_items, audience_missing)

    design = (analysis.get('design_breakdown') or {}).get('areas') or []
    creative_items = []
    for area in design:
        for f in area.get('items') or []:
            verification = (f.get('verification') or {}).get('verdict')
            if f.get('reference_status') == 'valid_references' and f.get('principle_status') == 'valid_principles' and f.get('status') != 'not_evident' and verification not in ('contradicted','uncertain','unavailable') and f.get('observation'):
                creative_items.append(item('Design: ' + area.get('area','').replace('_',' '), f['observation'], f.get('evidence_ids'), f.get('status',''), displayed_recommendation(f)))
    creative_missing = []
    if not design: creative_missing.append('No design breakdown is available.')
    else:
        incomplete = [a.get('area','').replace('_',' ') for a in design if not a.get('items') or a.get('status') != 'reported']
        if incomplete: creative_missing.append('No assessment returned for: ' + ', '.join(incomplete) + '.')
        if not creative_items: creative_missing.append('No design finding has usable references.')
    add('creative', 'Creative effectiveness', creative_items, creative_missing)

    campaign_items = [item('Campaign finding', f.get('observation',''), f.get('evidence_ids'), f.get('status',''), displayed_recommendation(f))
                      for f in selected(r'\bcampaign\s+alignment\b') if f.get('observation')]
    campaign_missing = []
    if not brief.get('objective'): campaign_missing.append('Campaign objective not provided.')
    if not brief.get('channel'): campaign_missing.append('Placement or channel not provided.')
    if not campaign_items: campaign_missing.append('No evidence-linked campaign alignment finding was returned.')
    if not brief.get('objective'): campaign_items = []
    add('campaign', 'Campaign alignment', campaign_items, campaign_missing)

    trends = image.get('trends') or {}
    trend_by_id = {t['id']:t for t in trends.get('trends',[])}
    trend_items = [item('Trend: '+trend_by_id.get(a['trend_id'],{}).get('name',a['trend_id']),a['observation']+' '+a['reason'],
                        [*a.get('evidence_ids',[]),*a.get('source_ids',[])],a['status'],displayed_recommendation(a) if a['status']=='opportunity' else '')
                   for a in trends.get('assessments',[]) if a.get('status') in ('present','related','opportunity') and usable(a) and (a.get('verification') or {}).get('verdict')=='supported']
    add('trends','Trend relevance',trend_items,trends.get('missing') or ([] if trend_items else ['Trend research has not been connected to this evaluation.']),
        bool(trends and trends.get('status')!='not_available'))
    historical = image.get('historical') or {}
    history_items = [item('Historical performance association',r['observation'],r['evidence_ids'], r['strength'],displayed_recommendation(r))
                     for r in historical.get('recommendations', [])]
    history_items.extend(item('Approved experiment learning', r['observation'], r['evidence_ids'], 'sample_learning' if r['sample_data'] else 'controlled_test', displayed_recommendation(r))
                         for r in historical.get('learned', []))
    cohort = historical.get('cohort')
    if cohort and cohort.get('eligible_count') and not history_items:
        eligible_refs = [c['id'] for c in historical.get('evidence', []) if c.get('eligible')]
        if eligible_refs:
            history_items.append(item('Comparable historical campaign',f"{cohort['eligible_count']} eligible creatives; median {cohort['metric'].upper()} {cohort['metric_median']:.2f}." + (' Simulated sample data.' if cohort['sample_data'] else ''),eligible_refs[:5],'observed'))
    add('historical','Historical learning',history_items,historical.get('missing') or ([] if history_items else ['Comparable historical campaign evidence has not been connected to this evaluation.']),bool(historical and historical.get('status')!='no_history'))
    return {'dimensions':areas, 'dimensions_with_evidence':sum(x['evidence_present'] for x in areas),
            'total_dimensions':7, **scorecard(areas, image, brief, brand_profile, brand, findings),
            'notice':'Weighted rubric: pass = 1, partial or conflicting evidence = 0.5, fail = 0. Unassessed criteria are excluded from the provisional score. Review evidence and critical violations before approval.'}
