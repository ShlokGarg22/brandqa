"""Google PageSpeed Insights lab measurements for a saved landing page."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import math
import os

import httpx

ENDPOINT = "https://pagespeedonline.googleapis.com/pagespeedonline/v5/runPagespeed"
CATEGORIES = ("performance", "accessibility", "best-practices", "seo")
METRICS = {
    "largest-contentful-paint": "largest_contentful_paint_ms",
    "total-blocking-time": "total_blocking_time_ms",
    "cumulative-layout-shift": "cumulative_layout_shift",
}


def _measurements(client, url, device, key):
    params = [("url", url), ("strategy", device), ("locale", "en")]
    params.extend(("category", category) for category in CATEGORIES)
    if key:
        params.append(("key", key))
    result = {"device": device, "scores": {}, "metrics": {}}
    try:
        response = client.get(ENDPOINT, params=params)
        if response.status_code in (401, 403, 429):
            message = {
                401: "Google rejected the API key. Check the PageSpeed Insights API configuration.",
                403: "Google denied access. Check that the API is enabled and the key permits it.",
                429: "Google's PageSpeed quota is unavailable or exhausted. Try again later.",
            }[response.status_code]
            if not key:
                message += " Configure PAGESPEED_API_KEY to use your Google Cloud project quota."
            return {**result, "error": message}
        response.raise_for_status()
        data = response.json()
        lighthouse = data.get("lighthouseResult") or {}
        if lighthouse.get("runtimeError"):
            return {**result, "error": "Lighthouse could not complete this page test."}
        categories = lighthouse.get("categories") or {}
        for name in CATEGORIES:
            score = (categories.get(name) or {}).get("score")
            if type(score) in (int, float) and 0 <= score <= 1:
                result["scores"][name] = round(score * 100)

        audits = lighthouse.get("audits") or {}
        for audit_id, name in METRICS.items():
            value = (audits.get(audit_id) or {}).get("numericValue")
            if type(value) in (int, float) and math.isfinite(value) and value >= 0:
                result["metrics"][name] = value
        if not result["scores"]:
            return {**result, "error": "Google returned no Lighthouse category scores."}
        return {**result, "error": None}
    except httpx.TimeoutException:
        return {**result, "error": "Google PageSpeed timed out. Try again."}
    except (httpx.HTTPError, ValueError, AttributeError):
        return {**result, "error": "Google PageSpeed did not return usable results. Try again."}


def measure_pagespeed(url):
    key = os.getenv("PAGESPEED_API_KEY", "").strip()
    with httpx.Client(timeout=httpx.Timeout(55, connect=8), follow_redirects=False) as client:
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(_measurements, client, url, strategy, key) for strategy in ("mobile", "desktop")]
            devices = [job.result() for job in jobs]
    return {"checked_at": datetime.now(timezone.utc).isoformat(), "devices": devices}
