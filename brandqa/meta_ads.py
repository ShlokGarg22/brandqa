"""Read-only Meta Ads snapshot import. Credentials are used once and never stored."""
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, SecretStr, Field


class MetaRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    token: SecretStr
    account_id: str = Field(pattern=r'^(?:act_)?[0-9]{1,30}$')
    brand_id: str = Field(default='', max_length=100)
    days: Literal[7, 30] = 30


def get_json(client, path, params):
    try:
        response = client.get('https://graph.facebook.com/v27.0/' + path, params=params)
        body = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ValueError('Could not reach Meta. Check the network and try again.') from exc
    if not isinstance(body, dict):
        raise ValueError('Unexpected response from Meta.')
    if not response.is_success or body.get('error'):
        code = (body.get('error') or {}).get('code')
        if code == 190:
            raise ValueError('The Meta access token is invalid or expired. Generate a fresh user token with ads_read.')
        if code in (10, 200):
            raise ValueError('Meta denied access. Confirm ads_read permission and your role on the ad account.')
        raise ValueError(f'Meta could not complete this read request (HTTP {response.status_code}, code {code if isinstance(code,int) else "unknown"}).')
    return body


def number(raw, integral=False):
    if raw is None:
        return None
    try:
        value = Decimal(str(raw))
        if not value.is_finite() or value < 0 or value > Decimal('1000000000000') or (integral and value != value.to_integral_value()):
            raise ValueError()
        return int(value) if integral else str(value)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError('Meta returned an unexpected metric value.') from exc


def action_value(row, field, integral=False):
    # Use an explicitly reported purchase action only. Do not sum overlapping event aliases.
    values = row.get(field)
    if not isinstance(values, list):
        return None
    matches = [item.get('value') for item in values if isinstance(item,dict) and item.get('action_type') == 'purchase']
    if len(matches) != 1:
        return None
    try:
        return number(matches[0], integral)
    except ValueError:
        return None


def fetch_meta(request, client=None):
    token = request.token.get_secret_value().strip()
    if not token or len(token) > 4096:
        raise ValueError('Enter a valid Meta user access token.')
    account_id = 'act_' + request.account_id.removeprefix('act_')
    if client is None:
        with httpx.Client(timeout=25, headers={'Authorization': 'Bearer ' + token}, follow_redirects=False) as connection:
            return fetch_meta(request, connection)
    body = get_json(client, account_id, {'fields':'id,name,currency,account_status'})
    if body.get('id') != account_id or not isinstance(body.get('currency'),str) or len(body['currency']) != 3 or not body['currency'].isalpha():
        raise ValueError('Meta did not return the requested account and currency.')
    account = {'id':account_id,'name':str(body.get('name') or 'Meta Ads')[:100], 'currency':body['currency'].upper(), 'status':body.get('account_status')}
    params = {'fields':'ad_id,ad_name,impressions,clicks,spend,actions,action_values,account_currency,date_start,date_stop',
              'level':'ad','date_preset':f'last_{request.days}d','time_increment':'1','breakdowns':'publisher_platform','limit':'250'}
    items, seen_cursors = [], set()
    while True:
        page = get_json(client, account_id+'/insights', params)
        if not isinstance(page.get('data'),list):
            raise ValueError('Meta did not return an insights data list.')
        items.extend(page['data'])
        paging = page.get('paging') or {}
        if len(items) > 20000:
            raise ValueError('Too many rows. Select a shorter date range.')
        if not paging.get('next'):
            break
        cursor = (paging.get('cursors') or {}).get('after')
        if not cursor or cursor in seen_cursors or len(seen_cursors)>=80:
            raise ValueError('Meta pagination could not finish. Select a shorter date range.')
        seen_cursors.add(cursor)
        params['after'] = cursor
    names, unique = {}, set()
    rows = []
    for item in items:
        ad = str(item.get('ad_id') or '')
        platform = str(item.get('publisher_platform') or 'unknown')
        day = item.get('date_start')
        if not ad.isdigit() or not day or date.fromisoformat(day).isoformat() != day or item.get('date_stop') != day:
            raise ValueError('Meta returned an invalid daily ad record.')
        if item.get('account_currency') and item['account_currency'] != account['currency']:
            raise ValueError('Meta returned mixed account currencies.')
        group = (platform,ad)
        if (*group,day) in unique:
            raise ValueError('Meta returned duplicate daily ad rows. Try again.')
        unique.add((*group,day))
        if group not in names or day >= names[group][0]:
            names[group] = (day,str(item.get('ad_name') or 'Ad')[:120])
        rows.append({'group': group,'date':day,'impressions':number(item.get('impressions'),True),'clicks':number(item.get('clicks'),True),
                     'spend':number(item.get('spend')),'conversions':action_value(item,'actions',True),'revenue':action_value(item,'action_values')})
    for row in rows:
        platform,ad = row.pop('group')
        row['creative'] = f'{platform} · {names[(platform,ad)][1]} [{ad}]'
    return {'account':account,'rows':rows,'days':request.days}
