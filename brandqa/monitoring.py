"""Deterministic CSV validation, campaign metrics and threshold alerts."""
import csv
import io
import math
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from pydantic import BaseModel, ConfigDict, Field

COLUMNS = ('creative', 'date', 'impressions', 'clicks', 'conversions', 'spend', 'revenue')
METRICS = ('ctr', 'cpc', 'conversion_rate', 'cpa', 'roas')


class Match(BaseModel):
    model_config = ConfigDict(extra='forbid')
    report_id: str = Field(min_length=1, max_length=100)
    image_index: int = Field(ge=0, le=19)


class MonitoringConfig(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    targets: dict[str, float | None] = Field(default_factory=dict)
    min_impressions: int = Field(default=1000, ge=0, le=10**12)
    min_clicks: int = Field(default=30, ge=0, le=10**12)
    min_conversions: int = Field(default=5, ge=0, le=10**12)
    matches: dict[str, Match] = Field(default_factory=dict)
    brand_id: str = Field(default='', max_length=100)
    currency: str = Field(default='', pattern=r'^(?:[A-Z]{3})?$')
    sample_data: bool = False
    objective: str = Field(default='', max_length=1000)
    audience: str = Field(default='', max_length=1000)
    channel: str = Field(default='', max_length=1000)
    baseline_id: str = Field(default='', max_length=100)
    alert_tolerance_pct: float = Field(default=0, ge=0, le=100)
    meta_account_id: str = Field(default='', pattern=r'^(?:act_[0-9]{1,30})?$')


def parse_csv(data):
    if len(data) > 5_000_000:
        raise ValueError('CSV must be 5 MB or smaller.')
    try:
        text = data.decode('utf-8-sig')
    except UnicodeDecodeError as exc:
        raise ValueError('CSV must use UTF-8 encoding.') from exc
    try:
        reader = csv.DictReader(io.StringIO(text, newline=''), strict=True)
        if not reader.fieldnames:
            raise ValueError('CSV is empty.')
        headers = [h.strip().lower() for h in reader.fieldnames]
        if len(set(headers)) != len(headers) or any(c not in headers for c in COLUMNS):
            raise ValueError('CSV needs unique headers: ' + ', '.join(COLUMNS))
        reader.fieldnames = headers
        rows, seen = [], set()
        for line, raw in enumerate(reader, 2):
            if len(rows) >= 20000:
                raise ValueError('CSV may contain at most 20,000 rows.')
            if None in raw or any(raw.get(c) is None for c in COLUMNS):
                raise ValueError(f'Row {line}: missing or extra fields.')
            name = raw['creative'].strip()
            if not name or len(name) > 200:
                raise ValueError(f'Row {line}: creative name must be 1–200 characters.')
            try:
                day = date.fromisoformat(raw['date'].strip()).isoformat()
                if day != raw['date'].strip():
                    raise ValueError()
            except ValueError as exc:
                raise ValueError(f'Row {line}: date must be YYYY-MM-DD.') from exc
            key = (name, day)
            if key in seen:
                raise ValueError(f'Row {line}: duplicate creative and date; combine those rows before import.')
            seen.add(key)
            row = {'creative': name, 'date': day}
            for field in COLUMNS[2:]:
                try:
                    value = Decimal(raw[field].strip())
                    if not value.is_finite() or value < 0 or value > Decimal('1000000000000'):
                        raise ValueError()
                    if field in ('impressions', 'clicks', 'conversions'):
                        if value != value.to_integral_value():
                            raise ValueError()
                        row[field] = int(value)
                    else:
                        row[field] = str(value)
                except (InvalidOperation, ValueError) as exc:
                    raise ValueError(f'Row {line}: {field} must be a nonnegative number' + (' (whole number).' if field in ('impressions', 'clicks', 'conversions') else '.')) from exc
            if row['clicks'] > row['impressions']:
                raise ValueError(f'Row {line}: clicks cannot exceed impressions.')
            rows.append(row)
        if not rows:
            raise ValueError('CSV has no data rows.')
        return rows
    except csv.Error as exc:
        raise ValueError('Could not read CSV format.') from exc


def validate_config(config, rows, store):
    if set(config.targets) - set(METRICS):
        raise ValueError('Unknown target metric.')
    for metric, value in config.targets.items():
        if value is not None and (not math.isfinite(value) or value < 0 or value > 1e12 or (metric in ('ctr', 'conversion_rate') and value > 100)):
            raise ValueError('Targets must be nonnegative; percentage targets must be at most 100.')
    names = {r['creative'] for r in rows}
    for name, match in config.matches.items():
        if name not in names:
            raise ValueError('Match references a creative not in this dataset.')
        try:
            report, assets = store.load(match.report_id)
        except KeyError as exc:
            raise ValueError('Matched report was not found.') from exc
        if match.image_index >= len(report.get('images', [])) or match.image_index >= len(assets):
            raise ValueError('Matched creative index was not found.')
        if config.brand_id and (report.get('brand_profile') or {}).get('id') != config.brand_id:
            raise ValueError('Match must belong to the same company workspace.')
    if config.brand_id:
        store.get_brand(config.brand_id)
    if config.baseline_id:
        baseline_for(config.model_dump(), rows, store)
    return config.model_dump()


def baseline_for(config, rows, store):
    """Use an explicitly selected, earlier campaign with matching declared context."""
    if not config.get('baseline_id'):
        return None
    if not config.get('brand_id'):
        raise ValueError('Select a company workspace to use campaign history.')
    campaign = store.get_historical_campaign(config['brand_id'], config['baseline_id'])
    context = campaign['context']
    fields = ('objective', 'audience', 'channel', 'currency')
    if any(not str(config.get(f, '')).strip() or ' '.join(config[f].casefold().split()) != ' '.join(context[f].casefold().split()) for f in fields):
        raise ValueError('Historical baseline needs matching objective, audience, placement and currency.')
    if config.get('sample_data', False) != context.get('sample_data', False):
        raise ValueError('Sample and real campaign performance cannot be compared.')
    if campaign['date_end'] >= min(r['date'] for r in rows):
        raise ValueError('Historical baseline must end before the monitored campaign starts.')
    return {'id': campaign['id'], 'name': context['name'], 'date_start': campaign['date_start'],
            'date_end': campaign['date_end'], 'metrics': campaign['totals'], 'sample_data': context['sample_data']}


def metrics(rows):
    sums = {k: (None if any(r.get(k) is None for r in rows) else sum((Decimal(str(r[k])) for r in rows), Decimal(0))) for k in COLUMNS[2:]}
    def ratio(n, d, scale=1):
        return float(sums[n] / sums[d] * scale) if sums[d] and sums[n] is not None else None
    raw = {k: (None if v is None else int(v) if k in ('impressions','clicks','conversions') else float(v)) for k,v in sums.items()}
    return {**raw,
            'ctr': ratio('clicks', 'impressions', 100), 'cpc': ratio('spend', 'clicks'),
            'conversion_rate': ratio('conversions', 'clicks', 100), 'cpa': ratio('spend', 'conversions'),
            'roas': ratio('revenue', 'spend')}


def alerts(m, config):
    gates = {'ctr': (m['impressions'] or 0) >= config['min_impressions'],
             'cpc': (m['clicks'] or 0) >= config['min_clicks'], 'conversion_rate': (m['clicks'] or 0) >= config['min_clicks'],
             'cpa': (m['conversions'] or 0) >= config['min_conversions'], 'roas': (m['impressions'] or 0) >= config['min_impressions']}
    output = []
    for metric in METRICS:
        target = config['targets'].get(metric)
        if target is None:
            continue
        actual = m[metric]
        if actual is None:
            status = 'unavailable'
        elif not gates[metric]:
            status = 'insufficient_data'
        elif (actual < target * (1 - config.get('alert_tolerance_pct', 0) / 100) if metric in ('ctr', 'conversion_rate', 'roas') else actual > target * (1 + config.get('alert_tolerance_pct', 0) / 100)):
            status = 'below_target'
        else:
            status = 'on_target'
        output.append({'metric': metric, 'status': status, 'actual': actual, 'target': target})
    return output


def baseline_alerts(m, config, baseline):
    if not baseline:
        return []
    # Both current and reference metrics must have adequate denominator/exposure.
    targets = {key: baseline['metrics'].get(key) for key in METRICS if baseline['metrics'].get(key) is not None}
    comparison = {**config, 'targets': targets}
    reference = {a['metric']: a['status'] for a in alerts(baseline['metrics'], comparison)}
    output = alerts(m, comparison)
    for row in output:
        if reference[row['metric']] != 'on_target':
            row['status'] = 'insufficient_baseline'
        target, actual = row['target'], row['actual']
        row['relative_change_pct'] = round(100 * (actual - target) / target, 2) if actual is not None and target else None
    return output


DIAGNOSIS = {
    'ctr': ('Review the hook, headline and message clarity against the intended audience.', 'Check placement, targeting, delivery mix and frequency.', ('messag', 'hierarchy', 'hook', 'cta', 'concept', 'copy', 'typography', 'contrast')),
    'cpc': ('Review whether the opening message and visual hierarchy attract relevant clicks.', 'Check auction costs, bidding, placement and click-through rate.', ('messag', 'hierarchy', 'hook', 'copy')),
    'conversion_rate': ('Review the offer, CTA and consistency with the destination.', 'Check landing-page speed, offer availability, tracking and audience intent.', ('messag', 'cta', 'campaign alignment', 'value')),
    'cpa': ('Review the offer, CTA and decision-stage message.', 'Check CPC, conversion rate, attribution and conversion delays.', ('messag', 'cta', 'campaign alignment', 'value')),
    'roas': ('Review product positioning, offer and audience relevance.', 'Check order values, pricing, conversion attribution and spend allocation.', ('messag', 'audience', 'campaign alignment', 'value')),
}


def diagnose(target_alerts, comparisons, report=None):
    from .recommendations import displayed_recommendation
    output = []
    for metric, (creative_check, other_check, keywords) in DIAGNOSIS.items():
        flagged = [{'comparison': label, **a} for label, rows in (('target', target_alerts), ('historical baseline', comparisons))
                   for a in rows if a['metric'] == metric and a['status'] == 'below_target']
        if not flagged:
            continue
        findings = ((report or {}).get('analysis') or {}).get('findings', [])
        evidence = [{'observation': f['observation'], 'evidence_ids': f['evidence_ids'], 'recommendation': displayed_recommendation(f)}
                    for f in findings if f.get('status') == 'needs_attention' and f.get('reference_status') == 'valid_references'
                    and (f.get('verification') or {}).get('verdict') == 'supported' and (f.get('color_evidence_review') or {}).get('status', 'consistent') == 'consistent'
                    and f.get('observation') and f.get('evidence_ids') and any(k in f.get('category', '').casefold() for k in keywords)][:3]
        output.append({'metric': metric, 'alerts': flagged, 'creative_check': creative_check, 'other_check': other_check,
                       'evidence': evidence, 'validation': 'Test one change at a time under comparable conditions and measure the flagged KPI.'})
    return output


def dashboard(rows, config, baseline=None, reports=None, through=None):
    dates = sorted({r['date'] for r in rows})
    selected = [r for r in rows if through is None or r['date'] <= through]
    grouped = defaultdict(list)
    for row in selected:
        grouped[row['creative']].append(row)
    creatives = []
    for name, items in sorted(grouped.items()):
        m = metrics(items)
        targets = alerts(m, config)
        comparisons = baseline_alerts(m, config, baseline)
        creatives.append({'name': name, 'metrics': m, 'alerts': targets, 'baseline_alerts': comparisons,
                          'diagnosis': diagnose(targets, comparisons, (reports or {}).get(name)), 'match': config['matches'].get(name),
                          'daily': [{'date': item['date'], **metrics([item])} for item in sorted(items, key=lambda r: r['date'])]})
    daily_rows = defaultdict(list)
    for row in selected:
        daily_rows[row['date']].append(row)
    # Per-date campaign totals can be replayed without averaging daily ratios.
    daily = [{'date': day, **metrics(items)} for day, items in sorted(daily_rows.items())]
    return {'totals': metrics(selected), 'creatives': creatives, 'baseline': baseline, 'dates': dates,
            'through': through or dates[-1], 'daily': daily}
