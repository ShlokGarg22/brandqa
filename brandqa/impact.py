"""Creative-version experiments, deterministic results and scoped learning retrieval."""
from datetime import date, timedelta
from decimal import Decimal
from hashlib import sha256
import json
import math
from statistics import NormalDist
from types import SimpleNamespace
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .historical import FEATURES, describe, normalize, similarity, eligible, feature_action
from .monitoring import METRICS, Match, metrics, parse_csv
from .recommendations import recommendation_items, displayed_recommendation


class ImpactConfig(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True, allow_inf_nan=False)
    name: str = Field(min_length=1, max_length=200)
    objective: str = Field(min_length=1, max_length=1000)
    audience: str = Field(min_length=1, max_length=1000)
    channel: str = Field(min_length=1, max_length=1000)
    currency: str = Field(pattern=r'^[A-Z]{3}$')
    metric: Literal['ctr', 'cpc', 'conversion_rate', 'cpa', 'roas'] = 'ctr'
    method: Literal['ab', 'before_after'] = 'ab'
    control: Match
    variant: Match
    feature: Literal['copy_load', 'text_scale', 'text_contrast', 'other'] = 'other'
    change_description: str = Field(min_length=1, max_length=2000)
    recommendation_id: str = Field(default='', max_length=64)
    start_date: date
    end_date: date
    sample_data: bool = False
    randomized: bool = False
    same_conditions: bool = False
    independent_units: bool = False
    single_change: bool = False
    change_confirmed: bool = False
    minimum_relative_lift: float = Field(default=0, ge=0, le=1000)

    @model_validator(mode='after')
    def validate_period(self):
        if self.end_date < self.start_date or (self.end_date-self.start_date).days > 365:
            raise ValueError('Select a test window of 1–366 calendar days.')
        if self.control == self.variant:
            raise ValueError('Select two different saved creatives.')
        return self


class ImpactReview(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    status: Literal['approved', 'rejected', 'pending']
    notes: str = Field(default='', max_length=1000)


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def version_details(store, brand_id, match):
    """Use immutable original report evidence, with no new model analysis."""
    payload, assets = store.load(match.report_id)
    if (payload.get('brand_profile') or {}).get('id') != brand_id:
        raise KeyError('Creative version not found in this workspace')
    if match.image_index >= len(payload.get('images', [])) or match.image_index >= len(assets):
        raise KeyError('Creative version not found')
    image = payload['images'][match.image_index]
    local = image.get('image') or {}
    if any(key not in local for key in ('sha256', 'width', 'aspect_ratio', 'visual_fingerprint')):
        raise ValueError('This report needs local image measurements. Analyze the creative again.')
    regions = [SimpleNamespace(**r) for r in image.get('regions', [])]
    description = describe(SimpleNamespace(**local), regions, image.get('measurements') or {}, not image.get('ocr_error'))
    recommendations = {}
    for item in recommendation_items(image.get('analysis'), image.get('audience_review'), image.get('historical'), image.get('trends')):
        text = displayed_recommendation(item)
        refs = item.get('evidence_ids') or item.get('image_evidence_ids') or []
        if not text or not refs or item.get('reference_status') == 'unsupported_reference' or item.get('review_required'):
            continue
        if (item.get('brand_recommendation_review') or {}).get('status') != 'compatible':
            continue
        record = {'category': item.get('category') or item.get('area') or item.get('name') or 'Creative recommendation',
                  'recommendation': text, 'observation': item.get('observation', ''), 'evidence_ids': refs}
        recommendations[digest(record)] = record
    brand = (image.get('multi_agent') or {}).get('brand') or image.get('brand_consistency') or {}
    critical = [c['area'] for c in brand.get('checks', []) if c.get('status') == 'fail' and c.get('area') in ('logo', 'required_wording', 'prohibited_wording')]
    return {**match.model_dump(), 'name': image.get('name', assets[match.image_index][0]), 'description': description,
            'brief': payload.get('campaign_brief') or {}, 'recommendations': [{'id': k, **v} for k,v in recommendations.items()],
            'critical_violations': critical, 'width': local['width'], 'height': local.get('height'),
            'sha256': local['sha256']}


def public_version(version):
    return {k:v for k,v in version.items() if k != 'description'} | {'features': version['description']['features'],
            'measurements': version['description']['measurements'], 'text': version['description']['text']}


def register_experiment(store, brand_id, config):
    store.get_brand(brand_id)
    control = version_details(store, brand_id, config.control)
    variant = version_details(store, brand_id, config.variant)
    if control['sha256'] == variant['sha256']:
        raise ValueError('The two saved reports contain the same creative asset.')
    # A lossless pixel fingerprint can also match images with different file encodings.
    if control['description']['fingerprint'] == variant['description']['fingerprint']:
        raise ValueError('The saved creative versions appear identical. Select a visible revision.')
    recommendation = next((r for r in control['recommendations'] if r['id'] == config.recommendation_id), None)
    if config.recommendation_id and not recommendation:
        raise ValueError('Select an available approved recommendation from the original report.')
    settings = config.model_dump(mode='json')
    selection = {'feature': config.feature, 'description': config.change_description, 'recommendation': recommendation,
                 'declared_implemented': config.change_confirmed}
    return store.save_impact(brand_id, digest(settings), {'context': settings, 'control': control, 'variant': variant,
            'change': selection, 'result': None, 'review': {'status': 'pending', 'notes': ''}})


def compare_measurements(control, variant):
    a,b = control['description'],variant['description']
    output = []
    for key in a['measurements']:
        before,after = a['measurements'][key],b['measurements'].get(key)
        output.append({'metric':key, 'original':before, 'revised':after,
                       'delta':round(after-before,2) if before is not None and after is not None else None})
    return {'measurements': output, 'added_words': sorted(set(b['words'])-set(a['words'])),
            'removed_words':sorted(set(a['words'])-set(b['words'])), 'similarity':similarity(a,b)}


def experiment_view(experiment):
    return {**{k:v for k,v in experiment.items() if k not in ('control','variant')},
            'control': public_version(experiment['control']), 'variant': public_version(experiment['variant']),
            'version_comparison':compare_measurements(experiment['control'],experiment['variant'])}


def proportion_test(control, variant, metric):
    """Two-sided pooled z-test and unpooled normal 95% CI for a proportion difference."""
    numerator, denominator = ('clicks','impressions') if metric == 'ctr' else ('conversions','clicks')
    x1,n1,x2,n2 = control[numerator],control[denominator],variant[numerator],variant[denominator]
    if min(x1,x2,n1-x1,n2-x2) < 5 or not n1 or not n2:
        return None
    p1,p2 = x1/n1,x2/n2
    pooled = (x1+x2)/(n1+n2)
    se = math.sqrt(pooled*(1-pooled)*(1/n1+1/n2))
    if se <= 0:
        return None
    difference = p2-p1
    z = difference/se
    p = math.erfc(abs(z)/math.sqrt(2))
    margin = NormalDist().inv_cdf(.975)*math.sqrt(p1*(1-p1)/n1+p2*(1-p2)/n2)
    return {'method':'Two-sided two-proportion z-test', 'p_value':p,
            'confidence_level':.95, 'difference_pp':round(100*difference,6),
            'ci_low_pp':round(100*(difference-margin),6), 'ci_high_pp':round(100*(difference+margin),6),
            'control_successes':x1,'control_denominator':n1,'variant_successes':x2,'variant_denominator':n2}


def calculate_result(experiment, csv_data):
    ctx = experiment['context']
    rows = parse_csv(csv_data)
    if {r['creative'] for r in rows} != {'control','variant'}:
        raise ValueError('CSV creative values must be exactly control and variant, matching the two saved versions.')
    if any(r['date'] < ctx['start_date'] or r['date'] > ctx['end_date'] for r in rows):
        raise ValueError('All data must fall within the registered test window.')
    groups = {key: [r for r in rows if r['creative'] == key] for key in ('control','variant')}
    dates = {key: {r['date'] for r in items} for key,items in groups.items()}
    start,end = date.fromisoformat(ctx['start_date']),date.fromisoformat(ctx['end_date'])
    expected = {(start+timedelta(days=i)).isoformat() for i in range((end-start).days+1)}
    if ctx['method'] == 'before_after' and max(dates['control']) >= min(dates['variant']):
        raise ValueError('Before-and-after data must have an earlier control period and a later, non-overlapping revised period.')
    a,b = metrics(groups['control']),metrics(groups['variant'])
    comparisons = []
    for key in METRICS:
        before,after = a[key],b[key]
        delta = after-before if before is not None and after is not None else None
        relative = 100*delta/before if delta is not None and before else None
        comparisons.append({'metric':key,'control':before,'variant':after,'delta':delta,
                            'relative_change_pct':relative,'higher_is_better':key in ('ctr','conversion_rate','roas'),
                            'eligible':eligible({'metrics':a},key) and eligible({'metrics':b},key)})
    primary = next(x for x in comparisons if x['metric']==ctx['metric'])
    reasons = []
    if ctx['method'] != 'ab': reasons.append('Before-and-after comparisons are observational.')
    if ctx['method'] == 'ab' and (dates['control'] != expected or dates['variant'] != expected): reasons.append('Both A/B arms must include every registered day, with explicit zero rows where needed.')
    if not ctx['randomized']: reasons.append('Random assignment was not confirmed.')
    if not ctx['same_conditions']: reasons.append('Comparable targeting, placement, offer, attribution and bidding were not confirmed.')
    if not ctx['independent_units']: reasons.append('Independent denominator observations were not confirmed.')
    if not primary['eligible']: reasons.append('The primary KPI has insufficient exposure or an unavailable denominator in at least one arm.')
    if ctx['metric'] not in ('ctr','conversion_rate'): reasons.append('The aggregated CSV lacks per-observation variance for inference on this primary metric.')
    if ctx['metric'] == 'conversion_rate' and any(r['conversions'] > r['clicks'] for r in rows): reasons.append('Conversions exceed clicks in at least one row, so the binomial rate assumption is unsuitable.')
    statistics = None
    if not reasons:
        statistics = proportion_test(a,b,ctx['metric'])
        if statistics is None: reasons.append('Each arm needs at least five successes and five failures for the proportion approximation.')
    outcome = 'descriptive' if ctx['method']=='before_after' else 'insufficient_evidence'
    if statistics:
        significant = statistics['p_value'] < .05 and (statistics['ci_low_pp']>0 or statistics['ci_high_pp']<0)
        practical = primary['relative_change_pct'] is not None and abs(primary['relative_change_pct']) >= ctx['minimum_relative_lift']
        outcome = ('variant_wins' if primary['delta']>0 else 'control_wins') if significant and practical else 'inconclusive'
        if not practical: reasons.append('The observed relative difference is below the declared practical threshold.')
        if not significant: reasons.append('The primary proportion comparison is statistically inconclusive at the 5% level.')
    # Directional lessons are limited to features that were measurably changed and declared as the isolated intervention.
    learning_reasons = []
    feature = ctx['feature']; before = experiment['control']['description']['features'].get(feature); after = experiment['variant']['description']['features'].get(feature)
    if outcome not in ('variant_wins','control_wins'): learning_reasons.append('A directional controlled-test result is required.')
    if feature not in FEATURES or before is None or after is None or before==after: learning_reasons.append('A measurable change between supported feature groups is required for reuse.')
    if not ctx['single_change'] or not ctx['change_confirmed']: learning_reasons.append('Confirm the isolated implemented change and inspect both versions.')
    other_changes = [definition['label'] for key,definition in FEATURES.items() if key != feature
                     and experiment['control']['description']['features'].get(key) is not None
                     and experiment['variant']['description']['features'].get(key) is not None
                     and experiment['control']['description']['features'][key] != experiment['variant']['description']['features'][key]]
    if other_changes:
        learning_reasons.append('Additional measured feature groups changed: ' + ', '.join(other_changes) + '. Use this result as a version-level comparison.')
    if experiment['control']['critical_violations'] or experiment['variant']['critical_violations']: learning_reasons.append('Resolve the critical brand findings before reusing the result.')
    # A learning represents a tested association within the declared conditions, even for a randomized experiment.
    winner = ('variant' if outcome=='variant_wins' else 'control') if outcome in ('variant_wins','control_wins') else None
    canonical = sorted(rows,key=lambda r:(r['creative'],r['date']))
    for row in canonical:
        for key in ('spend','revenue'):
            row[key] = format(Decimal(row[key]).normalize(),'f')
    return {'digest':digest(canonical),'rows':canonical,'control_metrics':a,'variant_metrics':b,'comparisons':comparisons,
            'primary_metric':ctx['metric'],'statistics':statistics,'outcome':outcome,'limitations':reasons,
            'learning_eligible':not learning_reasons,'learning_limitations':learning_reasons,
            'winner':winner,'feature':feature,'original_group':before,'revised_group':after,
            'date_start':min(r['date'] for r in rows),'date_end':max(r['date'] for r in rows)}


def retrieve_impact(experiments, description, brief, requested_metric='', selected_experiment='', brand_rules=None):
    """Approved matching tests only. Simulated learning requires explicit selection."""
    matched = []
    sample_selected = next((e for e in experiments if e['id']==selected_experiment and e['context']['sample_data']),None)
    sample_mode = bool(sample_selected)
    for e in experiments:
        ctx,result = e['context'],e.get('result') or {}
        if e.get('review',{}).get('status')!='approved' or not result.get('learning_eligible'):
            continue
        if ctx['sample_data'] != sample_mode or (sample_mode and e['id']!=selected_experiment):
            continue
        if not all(brief.get(k) and normalize(brief[k])==normalize(ctx[k]) for k in ('objective','audience','channel')):
            continue
        if requested_metric and ctx['metric'] != requested_metric:
            continue
        feature = result['feature']; current = description['features'].get(feature)
        if current not in (result['original_group'],result['revised_group']):
            continue
        if description['sha256'] in (e['control']['sha256'],e['variant']['sha256']):
            continue
        similar = max(similarity(description,e[k]['description'])['score'] for k in ('control','variant'))
        if similar < .35:
            continue
        better = result['revised_group'] if result['winner']=='variant' else result['original_group']
        primary = next(c for c in result['comparisons'] if c['metric']==ctx['metric'])
        observation = (f"In {ctx['name']}, {FEATURES[feature]['label']} changed from {result['original_group']} to {result['revised_group']}. "
                       f"The tested {result['winner']} had stronger {ctx['metric'].upper()}. Original {primary['control']:.2f}% and revised {primary['variant']:.2f}%."
                       + (' Simulated sample data.' if sample_mode else ''))
        matched.append({'experiment_id':e['id'],'name':ctx['name'],'feature':feature,'metric':ctx['metric'],'sample_data':sample_mode,
                        'observation':observation,'current_group':current,'better_group':better,'similarity':similar,
                        'recommendation':feature_action(feature, better, brand_rules) if current!=better else '',
                        'validation':f'Repeat the controlled test in the new campaign using {ctx["metric"].upper()} and verify brand compliance.',
                        'statistics':result['statistics'],'control':{'report_id':e['control']['report_id'],'image_index':e['control']['image_index']},
                        'variant':{'report_id':e['variant']['report_id'],'image_index':e['variant']['image_index']}})
    if not requested_metric and len({r['metric'] for r in matched})>1:
        return []
    # Multiple imported copies of the same experiment must not multiply the evidence.
    matched.sort(key=lambda r:(-r['similarity'],r['experiment_id']))
    unique = {}; conflicting = set()
    for item in matched:
        key = item['feature']
        if key in unique and unique[key]['better_group'] != item['better_group']:
            conflicting.add(key)
        unique.setdefault(key,item)
    output = [v for k,v in unique.items() if k not in conflicting][:3]
    for i,item in enumerate(output,1): item['evidence_ids'] = [f'IL{i}']
    return output
