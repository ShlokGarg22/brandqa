"""Daily opt-in refresh for one existing research scope per company."""
from datetime import datetime, timedelta, timezone
import logging

from .trends import canonical, research_trends

INTERVAL = timedelta(days=1)
LEASE = timedelta(minutes=15)


def utcnow():
    return datetime.now(timezone.utc)


def refresh_monitor(store, brand_id, force=False):
    now = utcnow()
    lease = (now + LEASE).isoformat()
    claim = store.claim_trend_monitor(brand_id, now.isoformat(), lease, force)
    if not claim:
        return None

    research_id, latest_id = claim
    try:
        profile = store.get_brand(brand_id)
        original = store.get_trend_research(brand_id, research_id)
        previous = store.get_trend_research(brand_id, latest_id)
        result = research_trends(profile, original['scope'])
        if result['status'] == 'ready':
            old_urls = {canonical(source['url']) for source in previous['sources']
                        if source.get('access') == 'verified' and source.get('freshness') == 'fresh'}
            result['new_source_ids'] = [source['id'] for source in result['sources']
                                        if source.get('access') == 'verified' and source.get('freshness') == 'fresh'
                                        and canonical(source['url']) not in old_urls]
            return store.finish_trend_monitor(brand_id, lease, (utcnow() + INTERVAL).isoformat(),
                                              'ready', '', result)
        message = (result.get('missing') or ['No verified trend signals were returned.'])[0]
    except Exception:
        logging.getLogger(__name__).exception('Scheduled trend refresh failed')
        message = 'Trend refresh failed. BrandQA will retry.'
    return store.finish_trend_monitor(brand_id, lease, (utcnow() + INTERVAL).isoformat(),
                                      'needs_retry', message)
