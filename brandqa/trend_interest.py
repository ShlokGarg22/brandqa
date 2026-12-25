"""Optional Google Trends enrichment. Search interest is a proxy, never sales volume."""
from datetime import date, datetime, timedelta, timezone
import json
import os
import re
from urllib.parse import urlencode
from urllib.request import urlopen

MARKETS = {"global":"", "worldwide":"", "india":"IN", "united states":"US", "usa":"US",
           "uk":"GB", "united kingdom":"GB", "canada":"CA", "australia":"AU", "germany":"DE",
           "france":"FR", "singapore":"SG", "uae":"AE", "united arab emirates":"AE",
           "japan":"JP", "brazil":"BR", "spain":"ES", "south africa":"ZA", "mexico":"MX"}


def fetch_series(terms, geo, key):
    params = dict(engine="google_trends", data_type="TIMESERIES", date="today 3-m",
                  q=",".join(terms), geo=geo, tz=0, api_key=key)
    # Keep credential-bearing URLs out of HTTP client logs and stored snapshots.
    with urlopen("https://serpapi.com/search.json?" + urlencode(params), timeout=15) as response:
        data = json.load(response)
    if data.get("error"):
        raise ValueError("Search unavailable")
    return data["interest_over_time"]["timeline_data"]


def momentum(rows, term, today):
    daily = {}
    for row in rows:
        if row.get("partial_data") or row.get("isPartial") or row.get("is_partial"):
            continue
        day = datetime.fromtimestamp(int(row["timestamp"]), timezone.utc).date()
        if day >= today:
            continue
        for item in row["values"]:
            if item.get("query","").strip().casefold() != term.casefold():
                continue
            value = item.get("extracted_value", item.get("value"))
            if str(value).isdigit() and 0 <= int(value) <= 100:
                daily[day] = int(value)
    if not daily or (today - max(daily)).days > 7:
        return None
    end = max(daily)
    values = [daily.get(end - timedelta(days=i)) for i in range(60)]
    if None in values or sum(v > 0 for v in values) < 30:
        return None
    recent, prior = sum(values[:30])/30, sum(values[30:])/30
    if prior < 5:
        return None
    change = round(100*(recent/prior-1),1)
    return dict(change=change, recent=round(recent,1), prior=round(prior,1), end=end.isoformat(),
                direction="Rising" if change>=10 else "Falling" if change<=-10 else "Steady")


def shared_phrase(trend, market):
    """Use only public wording shared by the headline and cited source."""
    words = re.findall(r"[\w-]+",trend.get("name","").lower())
    stop = set(("a an is are the in for from how to of by and or with as on at this that more " 
                "leads sales growth buyers market consumers brands strong use helps online "
                "prominent readable packaging per serving helpful becomes new rise rising demand " + market).split())
    excerpts = " | ".join(e.get("excerpt","").lower() for e in trend["evidence"])
    for size in (2,1):
        for i in range(len(words)-size+1):
            group = words[i:i+size]
            if any(w in stop or w.isdigit() or len(w)<3 for w in group):
                continue
            phrase = " ".join(group)
            if len(phrase)<=65 and re.search(r"\b"+re.escape(phrase)+r"s?\b", excerpts):
                return phrase
    return ""


def enrich(trends, sources, market, today):
    key = os.getenv("SERPAPI_API_KEY","").strip()
    market = market.strip().lower()
    geo = MARKETS.get(market, market.upper() if re.fullmatch("[a-z]{2}",market) else None)
    for t in trends:
        if t.get("signal_type") == "creative_guidance":
            t["search_term"] = ""
        elif not t.get("search_term"):
            t["search_term"] = shared_phrase(t, market)
    terms = list(dict.fromkeys(t["search_term"] for t in trends if t.get("search_term")))[:5]
    rows = []
    reason = "Key not configured" if not key else "Use a supported country or country code" if geo is None else ""
    if not reason and terms:
        try:
            rows = fetch_series(terms, geo, key)
        except Exception:
            reason = "Search unavailable. Check the key, quota or connection."
    retried = False
    dates = {s["id"]:s.get("published_date") for s in sources}
    for t in trends:
        term = t.get("search_term","")
        result = None
        if term in terms and rows:
            try:
                result = momentum(rows, term, today)
            except (ValueError, TypeError, KeyError, AttributeError, OverflowError, OSError):
                pass
        # A broad term can flatten a niche phrase on Google's shared scale.
        if (not result and not retried and rows and term in terms and
                any(other != term and other in term.split() for other in terms)):
            retried = True
            try:
                result = momentum(fetch_series([term], geo, key), term, today)
            except Exception:
                result = None
        missing = reason or ("Insufficient daily data" if term in terms else "No matching query in batch")
        if t.get("signal_type") == "creative_guidance":
            missing = "Design advice has no direct search metric."
        t["interest"] = {"geo":geo, "term":term, "missing":"" if result else missing, **(result or {})}
        ages = []
        for ref in t["evidence"]:
            try:
                age = (today-date.fromisoformat(dates.get(ref["source_id"]) or "")).days
                if age >= 0:
                    ages.append(age)
            except (ValueError, TypeError):
                pass
        # Score actionability as a proxy for brand fit.
        parts = {"Publishers":10 if t["support"]=="multi_source" else 5,
                 "Freshness":round(10*max(0,1-min(ages)/365)) if ages else None,
                 "Brand fit":25 if t.get("brand_action") and t.get("applicability") else 10 if t.get("applicability") else 0,
                 "Search":max(0,min(30,round(15+result["change"]*.5))) if result else None,
                 "Social":None}
        coverage = 10+10*bool(ages)+25+30*bool(result)
        t["score"] = {"points":sum(v or 0 for v in parts.values()), "coverage":coverage, "parts":parts}




