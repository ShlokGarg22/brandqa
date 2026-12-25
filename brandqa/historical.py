"""Company-scoped historical creatives, local retrieval and performance associations."""
from collections import defaultdict
from hashlib import sha256
import json
import math
import re
from statistics import median
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .analysis import analyze_image
from .monitoring import METRICS, metrics, parse_csv
from .regions import create_ocr, detect_text, measurements
from .store import ReportStore


class HistoricalContext(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=200)
    objective: str = Field(min_length=1, max_length=1000)
    audience: str = Field(min_length=1, max_length=1000)
    channel: str = Field(min_length=1, max_length=1000)
    currency: str = Field(pattern=r'^[A-Z]{3}$')
    metric: Literal['ctr', 'cpc', 'conversion_rate', 'cpa', 'roas'] = 'ctr'
    sample_data: bool = False


def parse_context(raw):
    try:
        if len(raw) > 6000:
            raise ValueError()
        return HistoricalContext.model_validate_json(raw).model_dump()
    except (ValidationError, ValueError) as exc:
        raise ValueError('Provide a campaign name, objective, audience, channel, three-letter currency and supported primary KPI.') from exc


def normalize(text):
    return ' '.join(str(text).casefold().split())


def describe(report, regions, stats, text_available=True):
    """Store comparable local features at a fixed preview width, with unknowns preserved."""
    confident = [r for r in regions if r.confidence >= .8] if text_available else []
    words = re.findall(r'[^\W_]+', ' '.join(r.text.casefold() for r in confident), re.UNICODE)
    heights = [r.height_px * 360/report.width for r in confident]
    ids = {r.id for r in confident}
    ratios = [r['contrast']['ratio'] for r in stats.get('regions', [])
              if r['region_id'] in ids and r.get('contrast', {}).get('status') == 'estimated' and r['contrast'].get('ratio') is not None]
    return {'sha256':report.sha256, 'fingerprint':report.visual_fingerprint, 'aspect_ratio':report.aspect_ratio,
            'words':sorted(set(words))[:400], 'text_available':text_available,
            'features': {'copy_load': ('longer' if len(words) > 15 else 'concise') if words else None,
                         'text_scale': ('large' if max(heights) >= 20 else 'small') if heights else None,
                         'text_contrast': ('lower' if min(ratios) < 4.5 else 'higher') if ratios else None},
            'measurements':{'detected_words':len(words) if confident else None,
                            'largest_text_preview_px':round(max(heights), 1) if heights else None,
                            'minimum_estimated_contrast':round(min(ratios),2) if ratios else None},
            'text': ' '.join(r.text for r in confident)[:1500]}


def prepare_campaign(brand_id, context, csv_data, uploads, store_path=None):
    """Require explicit filename matches, then atomically persist the whole upload."""
    rows = parse_csv(csv_data)
    if not 1 <= len(uploads) <= 20:
        raise ValueError('Upload 1–20 historical creative images per campaign.')
    names = {}
    for name, data in uploads:
        key = name.casefold()
        if key in names:
            raise ValueError('Creative filenames must be unique (case-insensitive).')
        names[key] = (name, data)
    groups = defaultdict(list)
    labels = {}
    for row in rows:
        key = row['creative'].casefold()
        if key in labels and labels[key] != row['creative']:
            raise ValueError('Use one consistent filename spelling for each creative in the CSV.')
        groups[key].append(row)
        labels[key] = row['creative']
    if set(groups) != set(names):
        missing = [labels[k] for k in sorted(set(groups)-set(names))]
        extra = [names[k][0] for k in sorted(set(names)-set(groups))]
        raise ValueError('CSV creative names must match uploaded image filenames. ' +
                         ('Missing images: '+', '.join(missing[:10])+'. ' if missing else '') +
                         ('Images without rows: '+', '.join(extra[:10])+'.' if extra else ''))
    # Validate image files before writing anything to the database.
    hashes = {key:sha256(data).hexdigest() for key,(_,data) in names.items()}
    if len(set(hashes.values())) != len(hashes):
        raise ValueError('The same image was supplied under multiple names. Combine its performance rows first.')
    digest = sha256(json.dumps({'context':context,'rows':sorted(rows,key=lambda x:(x['creative'],x['date'])), 'assets':hashes},sort_keys=True).encode()).hexdigest()
    store = ReportStore(store_path) if store_path else ReportStore()
    store.get_brand(brand_id)
    # Check repeat uploads before running OCR again.
    for campaign in store.list_historical_campaigns(brand_id):
        if campaign.get('digest') == digest:
            return campaign_view(campaign)
    creatives, assets = [], []
    engine = None
    engine_failed = False
    for number, key in enumerate(sorted(names),1):
        name, data = names[key]
        report, image = analyze_image(data, 360)
        available = True
        try:
            if engine_failed:
                raise RuntimeError('OCR engine unavailable')
            if engine is None:
                try:
                    engine = create_ocr()
                except Exception:
                    engine_failed = True
                    raise
            regions = detect_text(image, 360, engine)
        except Exception:
            available, regions = False, []
        stats = measurements(image, regions)
        description = describe(report, regions, stats, available)
        items = groups[key]
        creative_id = f'C{number}'
        creatives.append({'id':creative_id,'name':name,'metrics':metrics(items),'date_start':min(r['date'] for r in items),
                          'date_end':max(r['date'] for r in items),'rows':len(items),'description':description})
        assets.append((creative_id,name,data))
    payload = {'context':context,'digest':digest,'date_start':min(r['date'] for r in rows),'date_end':max(r['date'] for r in rows),
               'creatives':creatives,'rows':rows,'totals':metrics(rows)}
    return campaign_view(store.save_historical_campaign(brand_id,digest,payload,assets))


def campaign_view(campaign):
    """Expose performance and readable features; keep large local fingerprints internal."""
    return {**{k:v for k,v in campaign.items() if k not in ('rows','creatives','digest')},
            'creatives':[{**{k:v for k,v in c.items() if k!='description'},
                          'features':c['description']['features'], 'measurements':c['description']['measurements'],
                          'text_available':c['description']['text_available']} for c in campaign['creatives']]}


def similarity(query, reference):
    a,b = query['fingerprint'], reference['fingerprint']
    shape = 1-(int(a['phash'],16)^int(b['phash'],16)).bit_count()/64
    pixel = 1-float(np.mean(np.abs(np.array(a['thumbnail_rgb'],dtype=float)-np.array(b['thumbnail_rgb'],dtype=float))))/255
    aspect = math.exp(-abs(math.log(max(.0001,query['aspect_ratio'])/max(.0001,reference['aspect_ratio']))))
    visual = (.55*shape + .45*pixel)*aspect
    aw,bw = set(query['words']),set(reference['words'])
    text = len(aw&bw)/len(aw|bw) if aw and bw else None
    score = .65*visual+.35*text if text is not None else visual
    return {'score':round(score,3),'visual':round(visual,3),'text':round(text,3) if text is not None else None,
            'same_asset':query['sha256']==reference['sha256']}


def eligible(creative, metric):
    m = creative['metrics']
    minimum = {'ctr':m['impressions']>=1000,'cpc':m['clicks']>=30,'conversion_rate':m['clicks']>=30,
               'cpa':m['conversions']>=5,'roas':m['impressions']>=1000 and m['spend']>0}
    return m[metric] is not None and minimum[metric]


def format_metric(value, metric, currency):
    if metric in ('ctr','conversion_rate'):
        return f'{value:.2f}%'
    if metric == 'roas':
        return f'{value:.2f}×'
    return f'{currency} {value:.2f}'


FEATURES = {
    'copy_load':{'label':'Detected copy length','concise':'15 or fewer detected words','longer':'More than 15 detected words',
                 'actions':{'concise':'Test a shorter supporting message while retaining required wording and approved artwork.',
                            'longer':'Test a fuller supporting message that addresses the audience need while retaining required wording and approved artwork.'}},
    'text_scale':{'label':'Largest detected text scale','large':'At least 20 px at 360 px preview','small':'Below 20 px at 360 px preview',
                  'actions':{'large':'Test a larger primary message while retaining approved artwork, wording and layout requirements.',
                             'small':'Test a more balanced primary-message scale while retaining legibility and approved artwork.'}},
    'text_contrast':{'label':'Estimated text contrast','higher':'All available estimates at least 4.5:1','lower':'At least one estimate below 4.5:1',
                     'actions':{'higher':'Test a clearer text/background separation using approved brand colors and preserve the approved artwork.',
                                'lower':'Review the stronger-performing examples and test their treatment only with approved colors and verified readability.'}},
}


def feature_action(feature, better, brand_rules=None):
    action = FEATURES[feature]['actions'][better]
    if feature == 'copy_load' and better == 'concise':
        action = 'Test shortening the supporting body copy toward the concise historical variants. Keep the headline, CTA, required wording, approved artwork and approved palette intact.'
        required = (brand_rules or {}).get('required_wording', '')
        phrases = re.findall(r'[“"]([^”"]{2,200})[”"]', required)
        if phrases:
            action += ' Preserve this required wording verbatim: '+', '.join(f'“{phrase}”' for phrase in phrases)+'.'
    return action


def retrieve_history(brand_id, query, brief, requested_metric='', campaigns=None, brand_rules=None):
    """Retrieve visually similar assets and only learn from explicitly comparable cohorts."""
    campaigns = ReportStore().list_historical_campaigns(brand_id) if campaigns is None else campaigns
    empty = {'status':'no_history','matches':[],'evidence':[],'recommendations':[],'patterns':[], 'cohort':None,
             'missing':['Import historical images and their performance CSV in this company workspace.'],
             'notice':'Historical performance is observational. Campaign conditions and creative changes can affect outcomes.'}
    if not campaigns:
        return empty
    context_fields = ('objective','audience','channel')
    complete = all(str(brief.get(field,'')).strip() for field in context_fields)
    matches = [c for c in campaigns if complete and all(normalize(c['context'][f])==normalize(brief[f]) for f in context_fields)
               and (not requested_metric or c['context']['metric']==requested_metric)]
    # Prefer real cohorts, then the newest matching campaign. Do not mix currencies, KPIs or sample and real data.
    anchor = next((c for c in matches if not c['context']['sample_data']), matches[0] if matches else None)
    cohort = [c for c in matches if all(c['context'][k]==anchor['context'][k] for k in ('currency','metric','sample_data'))] if anchor else []
    selected = cohort if anchor else campaigns
    # One record per asset across uploads (newest imported campaign first), to avoid duplicated evidence and overlapping runs.
    seen, evidence = set(), []
    for campaign in selected:
        for c in campaign['creatives']:
            desc = c['description']
            if desc['sha256'] in seen:
                continue
            seen.add(desc['sha256'])
            evidence.append({'id':f'H{len(evidence)+1}','campaign_id':campaign['id'],'campaign_name':campaign['context']['name'],
                'creative_id':c['id'],'name':c['name'],'metrics':c['metrics'],'date_start':c['date_start'],'date_end':c['date_end'],
                'features':desc['features'],'measurements':desc['measurements'],'similarity':similarity(query,desc),
                'comparable':bool(anchor),'sample_data':campaign['context']['sample_data'], 'metric':campaign['context']['metric'], 'currency':campaign['context']['currency']})
    ranked = sorted(evidence,key=lambda c:(-c['similarity']['score'],c['id']))[:5]
    if not anchor:
        reason = 'Add audience, objective and channel to the creative brief.' if not complete else 'No historical cohort matches the brief and selected KPI.'
        return {**empty,'status':'context_missing','matches':ranked,'evidence':ranked,'missing':[reason, 'Similarity is available for reference; performance-backed recommendations require matching context.']}
    metric = anchor['context']['metric']
    for c in evidence:
        c['eligible'] = eligible(c,metric) and not c['similarity']['same_asset']
    usable = [c for c in evidence if c['eligible']]
    cohort_summary = {**anchor['context'],'campaign_count':len(cohort),'creative_count':len(evidence),'eligible_count':len(usable),
                      'metric_median':median([c['metrics'][metric] for c in usable]) if usable else None}
    patterns, recommendations = [], []
    higher_better = metric in ('ctr','conversion_rate','roas')
    for feature,definition in FEATURES.items():
        groups = defaultdict(list)
        for c in usable:
            if c['features'].get(feature):
                groups[c['features'][feature]].append(c)
        if len(groups)!=2 or min(map(len,groups.values()))<2:
            continue
        medians = {k:median([c['metrics'][metric] for c in v]) for k,v in groups.items()}
        ordered = sorted(medians,key=medians.get,reverse=higher_better)
        better,worse = ordered
        difference = abs(medians[better]-medians[worse])/max(abs(medians[better]),abs(medians[worse]),1e-9)
        if difference < .20:
            continue
        group_results = [{'value':k,'label':definition[k],'median':round(medians[k],4),'count':len(groups[k]),
                          'evidence_ids':[c['id'] for c in groups[k]]} for k in (better,worse)]
        pattern = {'id':f'P{len(patterns)+1}','feature':feature,'label':definition['label'],'metric':metric,
                   'groups':group_results,'better':better,'current':query['features'].get(feature),'relative_gap':round(difference,3)}
        patterns.append(pattern)
        if query['features'].get(feature)==worse:
            action = feature_action(feature, better, brand_rules)
            recommendation = {'category':'Historical '+definition['label'].lower(),'pattern_id':pattern['id'],
                'observation':f"{definition[better]} had median {metric.upper()} {format_metric(medians[better],metric,anchor['context']['currency'])} versus {format_metric(medians[worse],metric,anchor['context']['currency'])} for {definition[worse]} in this comparable cohort ({len(groups[better])} and {len(groups[worse])} creatives)."+(' Simulated sample data.' if anchor['context']['sample_data'] else ''),
                'recommendation':action,
                'validation':f'A/B test the change against the original using {metric.upper()} and comparable campaign conditions. Recheck brand rules before launch.',
                'evidence_ids':[c['id'] for c in groups[better]+groups[worse]],'strength':'exploratory_association', 'relative_gap':pattern['relative_gap']}
            recommendations.append(recommendation)
    recommendations.sort(key=lambda r:-r['relative_gap'])
    missing = []
    if len(usable)<4:
        missing.append('At least four distinct eligible creatives (two in each feature group) are needed for a historical pattern.')
    elif not patterns:
        missing.append('No measured feature has two sufficient groups with a median KPI difference of at least 20%.')
    elif not recommendations:
        missing.append('No weaker historical feature group matches the current creative.')
    return {**empty,'status':'evidence_available' if usable else 'insufficient_data','cohort':cohort_summary,'matches':ranked,
            'evidence':evidence,'patterns':patterns,'recommendations':recommendations[:3],'missing':missing,
            'notice':'Comparisons use median KPI per distinct eligible creative within the same declared audience, objective, channel, currency and sample status. Small groups provide exploratory associations, not statistical significance or causal performance predictions.'}


def model_history_context(result):
    """Bound the local evidence supplied to the existing interpretation call."""
    if not result or not result.get('cohort'):
        return None
    return {'cohort':result['cohort'], 'patterns':[{**p,'groups':[{**g,'evidence_ids':g['evidence_ids'][:10]} for g in p['groups']]} for p in result['patterns']],
            'similar_creatives':[{'evidence_id':c['id'],'name':c['name'],'metrics':c['metrics'],'features':c['features'],'similarity':c['similarity'],'sample_data':c['sample_data']} for c in result['matches'] if c['comparable']],
            'recommended_tests':[{'observation':r['observation'],'recommendation':r['recommendation'],'evidence_ids':r['evidence_ids']} for r in result['recommendations']],
            'notice':result['notice']}
