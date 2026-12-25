"""Local HTTP API for the creative-analysis interface."""
from __future__ import annotations

from functools import lru_cache
from contextlib import asynccontextmanager
import asyncio
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit
from threading import Lock
import json
import uuid
import os
import re
import logging

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field

from .analysis import MAX_BYTES, analyze_image, compare, preview, exact_set_comparison
from .azure import analyze_with_azure, compare_with_azure, build_conclusion
from .regions import annotate, create_ocr, crop_region, detect_text, measurements
from .document_ocr import AzureDocumentOCR, DocumentOCRError, document_ocr_config
from .creative_review import creative_review
from .competitor import comparable_creatives
from .claims import ClaimCheckRequest, capture_claim_source, verify_claims as verify_source_claims
from .store import ReportStore
from .brief import parse_brief, model_context
from .brand import BrandProfile, validate_profile, evaluate_brand
from .monitoring import MonitoringConfig, METRICS, Match, parse_csv, baseline_for, dashboard
from .pdf_guidelines import extract_guidelines, MAX_PDF_BYTES
from .guideline_import import extract_document
from .audience import evaluate_audience
from .agent_workflow import run_workflow
from .quality import list_runs, get_run, run_benchmark
from .evaluation import build_evaluation, RUBRIC_VERSION
from .company_lookup import search_companies, company_summary
from .logo_evidence import locate_logo
from .pdf_creative import open_creative_page, pdf_regions
from .recommendations import review_recommendations
from .historical import parse_context as parse_history_context, prepare_campaign, campaign_view, describe, retrieve_history, model_history_context
from .trends import TrendScope, research_trends, select_snapshot, model_trend_context, finalize_trend_review, reusable_snapshot, today as trend_today
from .trend_monitor import INTERVAL, refresh_monitor, utcnow
from .impact import ImpactConfig, ImpactReview, version_details, public_version, register_experiment, experiment_view, calculate_result, retrieve_impact
from .meta_ads import MetaRequest, fetch_meta
from .landing_audit import AuditRequest, CaptureError, load_creative, run_audit, speculative_promo
from .pagespeed import measure_pagespeed
from .competitor import CompetitorProfile, PublicCapture, public_links, discover_public, register_capture, analyze_competitor_asset, comparison as competitor_comparison
from .website_competitors import WebsiteScope, WebsiteSelection, discover_websites, benchmark_websites
from .revisions import planned_change, compare_revision_text
from typing import Literal

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


async def trend_monitor_loop():
    while True:
        try:
            store = ReportStore()
            for brand_id in store.due_trend_monitors(utcnow().isoformat()):
                if brand_id not in _trend_research_busy:
                    await run_monitored_trend_refresh(store, brand_id)
        except Exception:
            logging.getLogger(__name__).exception('Trend monitor polling failed')
        await asyncio.sleep(60)


@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(trend_monitor_loop())
    try:
        yield
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


app = FastAPI(title="Creative QA API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
                   allow_methods=["GET", "POST", "PUT"], allow_headers=["Content-Type"])
_ocr_lock = Lock()
_workers = ProcessPoolExecutor(max_workers=1)
_analysis_busy = False
_quality_busy = False
_trend_research_busy = set()
_progress_dir = Path(__file__).resolve().parent.parent / 'data' / 'analysis-progress'


def write_progress(job_id, stage, index, total):
    if not job_id:
        return
    try:
        _progress_dir.mkdir(parents=True, exist_ok=True)
        path = _progress_dir / (job_id + '.json')
        temp = _progress_dir / (job_id + '.tmp')
        temp.write_text(json.dumps({'stage':stage, 'image':index, 'total':total}), encoding='utf-8')
        os.replace(temp, path)
    except OSError:
        pass


@lru_cache(maxsize=1)
def ocr_engine():
    return create_ocr()


def review_ocr(image, width):
    endpoint, key = document_ocr_config()
    if endpoint and key:
        try:
            regions = detect_text(image, width, AzureDocumentOCR(endpoint, key))
            if regions:
                return regions, 'azure_document_intelligence'
        except DocumentOCRError as exc:
            logging.getLogger(__name__).info('%s Using local OCR.', exc)
    with _ocr_lock:
        return detect_text(image, width, ocr_engine()), 'local_fallback' if endpoint and key else 'local'


def process_images(uploads, width, context, use_azure, campaign_brief=None, brand_profile=None, compare_agents=False, job_id=None, historical_metric='', trend_snapshot_id='', impact_experiment_id='', compare_set=True, reference=None, verify_plan=False):
    campaign_brief = campaign_brief or parse_brief('{}')
    analysis_context = model_context(context, campaign_brief)
    company = (brand_profile or {}).get('company') or {}
    if brand_profile:
        analysis_context = json.dumps({'campaign_context': analysis_context, 'company_name':brand_profile.get('name',''),
                                       'company_profile':company, 'brand_rules':brand_profile.get('rules',{}), 'note':'User-provided company details and approved rules.'}, ensure_ascii=False)
    historical_campaigns = ReportStore().list_historical_campaigns(brand_profile['id']) if brand_profile and brand_profile.get('id') else []
    trend_snapshots = ReportStore().list_trend_research(brand_profile['id']) if brand_profile and brand_profile.get('id') else []
    impact_experiments = ReportStore().list_impact(brand_profile['id']) if brand_profile and brand_profile.get('id') else []
    competitor_snapshot = None
    if brand_profile and brand_profile.get('id'):
        store = ReportStore()
        company_id = brand_profile['id']
        competitor_snapshot = competitor_comparison([
            (profile, store.list_competitor_creatives(company_id, profile['id']))
            for profile in store.list_competitors(company_id) if profile.get('active', True)
        ])
        observed = [row for row in competitor_snapshot['brands'] if row['records']]
        if observed:
            patterns = [{
                'name': row['name'], 'market': row['market'], 'records': row['records'],
                'observed_design': [{'label': item['label'], 'count': item['count']} for item in row['design_principles'][:5]],
                'observed_copy': [{'label': item['label'], 'count': item['count']} for item in row['copy_signals'][:5]],
            } for row in observed[:8]]
            analysis_context = json.dumps({
                'creative_context': analysis_context, 'public_competitor_patterns': patterns,
                'competitor_evidence_limit': 'Small captured public samples. Use as inspiration for hypotheses only. Do not infer performance or override approved brand rules. Own-creative findings require own-image evidence.',
            }, ensure_ascii=False)
    trend_snapshot,trend_missing = select_snapshot(trend_snapshots,campaign_brief,trend_snapshot_id)
    trend_context = model_trend_context(trend_snapshot)
    results, reports, assets, semantic = [], [], [], []
    for upload in uploads:
        name, data = upload[:2]
        pdf_page = upload[2] if len(upload) > 2 else 1
        index = len(results) + 1
        write_progress(job_id, 'Preparing image', index, len(uploads))
        source, source_lines, typography = None, [], None
        rendered = data
        if data.startswith(b'%PDF-'):
            rendered, source_lines, source = open_creative_page(data, pdf_page)
            source['filename'] = name
        report, image = analyze_image(rendered, width)
        ocr_error = None
        text_source = None
        try:
            write_progress(job_id, 'Detecting text and measuring', index, len(uploads))
            if source_lines:
                regions, typography = pdf_regions(source_lines, image, width)
                text_source = 'pdf'
            else:
                regions, text_source = review_ocr(image, width)
        except Exception:
            regions, ocr_error = [], "Text detection unavailable."
        stats = measurements(image, regions)
        if typography:
            stats['source_typography'] = typography
        if source:
            stats['creative_source'] = source
        if brand_profile and brand_profile.get('logo_reference'):
            stats['logo_match'] = locate_logo(image, brand_profile['logo_reference'])
        history = None
        image_context = analysis_context
        if brand_profile and brand_profile.get('id'):
            write_progress(job_id, 'Retrieving comparable campaign history', index, len(uploads))
            description = describe(report, regions, stats, text_available=ocr_error is None)
            history = retrieve_history(brand_profile['id'], description, campaign_brief, historical_metric, historical_campaigns, brand_profile.get('rules'))
            history['learned'] = retrieve_impact(impact_experiments, description, campaign_brief, historical_metric, impact_experiment_id, brand_profile.get('rules'))
            historical_context = model_history_context(history)
            if historical_context:
                image_context = json.dumps({'creative_context':analysis_context, 'historical_campaign_evidence':historical_context},ensure_ascii=False)
            if history['learned']:
                lessons = [{k:v for k,v in lesson.items() if k not in ('control','variant','recommendation','validation')} for lesson in history['learned']]
                image_context = json.dumps({'creative_context':image_context,'approved_impact_learning':lessons},ensure_ascii=False)
        if trend_context:
            image_context = json.dumps({'creative_context':image_context,'trend_evidence':trend_context},ensure_ascii=False)
        marked = annotate(image, regions)
        selected = sorted((r for r in regions if r.confidence >= .8), key=lambda r: (r.id not in stats.get('layout', {}).get('key_copy_regions', []), -r.preview_height_px))[:4]
        crops = [(r.id, crop_region(image, r)[0]) for r in selected]
        ai, ai_error = None, None
        write_progress(job_id, 'Running creative, brand and audience reviews', index, len(uploads))
        # These independent reviewers only read the prepared image and OCR data.
        # Keep the shared OCR engine serialized, and bound model concurrency per image.
        with ThreadPoolExecutor(max_workers=3) as pool:
            general_future = pool.submit(analyze_with_azure, image, marked, preview(image, width), regions, stats, crops, image_context) if use_azure else None
            brand_future = pool.submit(evaluate_brand, brand_profile, image, regions, use_model=use_azure, logo_match=stats.get('logo_match'), typography=typography) if brand_profile else None
            audience_future = pool.submit(evaluate_audience, campaign_brief, image, regions, use_azure)
            if general_future:
                try:
                    ai = general_future.result()
                except Exception as exc:
                    logging.getLogger(__name__).warning('Creative interpretation failed: %s', type(exc).__name__)
                    ai_error = "Azure analysis unavailable. Check credentials, deployment and connection."
            brand = brand_future.result() if brand_future else None
            audience = audience_future.result()
        trends = finalize_trend_review(trend_snapshot,(ai or {}).get('trend_assessments',[]),trend_missing,regions) if brand_profile else None
        if brand_profile and (ai or audience or history or trends):
            write_progress(job_id, 'Checking recommendations against brand rules', index, len(uploads))
            review_recommendations(ai, audience, brand_profile, use_model=use_azure, historical=history, trends=trends)
        image_id = f"I{len(results)+1}"
        if compare_agents and use_azure:
            write_progress(job_id, 'Checking evidence', index, len(uploads))
        workflow = run_workflow(image, regions, brand, audience, ocr_available=ocr_error is None) if compare_agents and use_azure else None
        if ai and 'findings' in ai:
            ai['conclusion'] = build_conclusion(ai['findings'], (workflow or {}).get('brand') or brand, analysis_available=not ocr_error)
            ai['recommendation_policy_version'] = 2
        image_result = {"image_id": image_id, "name": name + (f' · page {pdf_page}' if source else ''), "image": report.to_dict(), "measurements": stats,
                        "regions": [r.to_dict() for r in regions], "ocr_error": ocr_error, "text_source": text_source,
                        "analysis": ai, "analysis_error": ai_error, "local_conclusion": build_conclusion([], (workflow or {}).get('brand') or brand, analysis_available=False) if ai is None and brand else None,
                        "brand_consistency": brand, "audience_review": audience, "multi_agent": workflow, "historical": history, "trends":trends}
        image_result['evaluation'] = build_evaluation(image_result, campaign_brief, brand_profile)
        image_result['creative_review'] = creative_review(image_result)
        results.append(image_result)
        reports.append(report)
        assets.append((name, data))
        semantic.append({"id": image_id, "image": image, "ocr": [r.text for r in regions],
                         "summary": ai["summary"] if ai else "Analysis unavailable"})
    measured_comparison = compare(reports) if compare_set else {'exact_duplicates': [], 'near_duplicate_candidates': [], 'dimensions': [], 'note': 'Set comparison was not requested.'}
    semantic_comparison = exact_set_comparison(measured_comparison, [image['image_id'] for image in results]) if compare_set else None
    semantic_error = None
    if compare_set and len(results) > 1 and use_azure and semantic_comparison is None:
        write_progress(job_id, 'Comparing creatives', len(uploads), len(uploads))
        try:
            semantic_comparison = compare_with_azure(semantic, analysis_context)
        except Exception:
            semantic_error = "Azure comparison unavailable."
    payload = {"schema_version": 1, "context": context, "campaign_brief": campaign_brief, "brand_profile": brand_profile, "competitor_context": competitor_snapshot, "compare_agents": compare_agents, "historical_metric":historical_metric, "trend_snapshot_id":trend_snapshot['id'] if trend_snapshot else '', "impact_experiment_id":impact_experiment_id, "preview_width": width, "images": results,
               "compare_set": compare_set, "comparison": measured_comparison, "semantic_comparison": semantic_comparison,
               "semantic_error": semantic_error}
    if reference:
        write_progress(job_id, 'Comparing with saved creative', len(uploads), len(uploads))
        report_id, image_index, previous, data = reference
        if data.startswith(b'%PDF-'):
            data, _, _ = open_creative_page(data, previous['measurements']['creative_source']['page'], collect_text=False)
        prior_report, prior_image = analyze_image(data, width)
        reference_metrics = compare([prior_report, *reports])
        ids = ['Previous', *(item['id'] for item in semantic)]
        visual_review = exact_set_comparison(reference_metrics, ids)
        if use_azure and visual_review is None:
            prior = {'id': ids[0], 'image': prior_image, 'ocr': [r['text'] for r in previous.get('regions', [])],
                     'summary': (previous.get('analysis') or {}).get('summary', '')}
            try:
                visual_review = compare_with_azure([prior, *semantic], analysis_context +
                    ' Use Previous as the baseline. Describe what changed from Previous in message, layout, typography, color and visual focus. Identify what to keep or revisit based on visible evidence.')
            except Exception:
                logging.getLogger(__name__).warning('Saved creative visual comparison unavailable.')
        payload['previous_comparison'] = {
            'report_id': report_id, 'image_index': image_index, 'name': previous['name'], 'visual_review': visual_review,
            'exact_matches': [ids[i - 1] for group in reference_metrics['exact_duplicates'] if 1 in group for i in group if i != 1],
            'dimensions': reference_metrics['dimensions'],
        }
        if verify_plan and previous.get('revision_plan'):
            payload['previous_comparison']['planned_change'] = previous['revision_plan']
            payload['previous_comparison']['text_changes'] = compare_revision_text(previous, payload['images'][0])
    write_progress(job_id, 'Saving report', len(uploads), len(uploads))
    report_id = ReportStore().save(payload, assets)
    write_progress(job_id, 'Complete', len(uploads), len(uploads))
    return {"id": report_id, **payload}


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get('/api/progress/{job_id}')
def progress(job_id: str):
    try:
        if str(uuid.UUID(job_id)) != job_id:
            raise ValueError()
        return json.loads((_progress_dir / (job_id + '.json')).read_text(encoding='utf-8'))
    except (ValueError, OSError):
        raise HTTPException(404, 'Progress not available.')


@app.get('/api/quality/runs')
def quality_runs():
    return list_runs()


@app.get('/api/quality/local-benchmark')
def local_benchmark():
    path = Path(__file__).resolve().parent.parent / 'test-materials' / 'real-brands' / 'benchmark' / 'local-results.json'
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise HTTPException(404, 'Run the local benchmark to generate results.') from exc
    return {**{k: v for k,v in data.items() if k != 'results'},
            'results': [{k: r[k] for k in ('id','ocr_phrase_detected','expected_logo','logo_correct','matched','iou')} for r in data['results']]}


@app.get('/api/quality/runs/{run_id}')
def quality_run(run_id: str):
    try:
        return get_run(run_id)
    except KeyError as exc:
        raise HTTPException(404, 'Quality run not found.') from exc


@app.post('/api/quality/run')
async def quality_start(repeats: int = Form(1)):
    global _quality_busy
    if repeats not in (1, 2, 3):
        raise HTTPException(400, 'Choose one to three repetitions.')
    if _quality_busy:
        raise HTTPException(429, 'A quality test is already running.')
    _quality_busy = True
    try:
        # Continue the test even if a browser disconnects; its result is saved locally.
        task = asyncio.create_task(asyncio.to_thread(run_benchmark, repeats))
        def release(_):
            global _quality_busy
            _quality_busy = False
        task.add_done_callback(release)
        return await asyncio.shield(task)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        if 'task' not in locals():
            _quality_busy = False
        raise HTTPException(500, 'Quality test could not be completed.') from exc


@app.post("/api/analyze")
async def analyze(files: list[UploadFile] = File(...), width: int = Form(360),
                  context: str = Form(""), use_azure: bool = Form(True), campaign_brief: str = Form('{}'), brand_id: str = Form(''), compare_agents: bool = Form(False), job_id: str = Form(''), pdf_page: int = Form(1), historical_metric: str = Form(''), trend_snapshot_id: str = Form(''), impact_experiment_id: str = Form(''), compare_set: bool = Form(True), reference_report_id: str = Form(''), reference_image_index: int = Form(0), verify_plan: bool = Form(False)):
    global _analysis_busy
    if not 1 <= len(files) <= 20 or not 100 <= width <= 2000 or len(context) > 10000 or not 1 <= pdf_page <= 10000:
        raise HTTPException(400, "Provide 1–20 images, a preview width of 100–2000, and context under 10,000 characters.")
    if historical_metric and historical_metric not in METRICS:
        raise HTTPException(400, 'Choose a supported historical KPI.')
    if len(trend_snapshot_id)>100 or len(impact_experiment_id)>100:
        raise HTTPException(400, 'Invalid research or impact experiment ID.')
    if job_id:
        try:
            if str(uuid.UUID(job_id)) != job_id:
                raise ValueError()
        except ValueError as exc:
            raise HTTPException(400, 'Invalid progress ID.') from exc
    try:
        brief = parse_brief(campaign_brief)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    brand_profile = None
    if brand_id:
        try:
            brand_profile = ReportStore().get_brand(brand_id)
        except KeyError as exc:
            raise HTTPException(404, 'Brand profile not found.') from exc
    if impact_experiment_id:
        try:
            experiment = ReportStore().get_impact(brand_id, impact_experiment_id)
            if experiment.get('review',{}).get('status') != 'approved':
                raise ValueError('Select an approved impact learning.')
        except KeyError as exc:
            raise HTTPException(404, 'Impact learning not found in this company.') from exc
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
    uploads = []
    for file in files:
        data = await file.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise HTTPException(400, "Image exceeds 20 MB.")
        uploads.append((Path(file.filename or "image").name, data, pdf_page))
    if _analysis_busy:
        raise HTTPException(429, "Another analysis is still running. Please wait for it to finish before retrying.")
    reference = None
    if reference_report_id:
        try:
            prior, assets = ReportStore().load(reference_report_id)
            prior_company = (prior.get('brand_profile') or {}).get('id', '')
            if (brand_id or '') != prior_company or not 0 <= reference_image_index < min(len(assets), len(prior['images'])):
                raise KeyError(reference_report_id)
            reference = (reference_report_id, reference_image_index, prior['images'][reference_image_index], assets[reference_image_index][1])
        except KeyError as exc:
            raise HTTPException(404, 'Saved creative not found in this workspace.') from exc
    if verify_plan and (not reference or len(uploads)!=1 or not reference[2].get('revision_plan')):
        raise HTTPException(400, 'A planned change needs one revised creative and its saved original.')
    _analysis_busy = True
    write_progress(job_id, 'Starting analysis', 0, len(uploads))
    try:
        future = asyncio.get_running_loop().run_in_executor(_workers, process_images, uploads, width, context, use_azure, brief, brand_profile, compare_agents, job_id, historical_metric, trend_snapshot_id, impact_experiment_id, compare_set, reference, verify_plan)
        def release_worker(_):
            global _analysis_busy
            _analysis_busy = False
            if _.exception():
                write_progress(job_id, 'Analysis failed', 0, len(uploads))
        future.add_done_callback(release_worker)
        return await asyncio.shield(future)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        if 'future' not in locals():
            _analysis_busy = False
        raise HTTPException(500, "Analysis could not be completed.") from exc


@app.get("/api/reports")
def reports(brand_id: str | None = None):
    return ReportStore().list_reports(brand_id)


@app.get('/api/brands')
def brands():
    return ReportStore().list_brands()


@app.get('/api/brands/{brand_id}/landing-audits')
def landing_audits(brand_id: str):
    store = ReportStore()
    try:
        store.get_brand(brand_id)
        return store.list_landing_audits(brand_id)
    except KeyError as exc:
        raise HTTPException(404, "Company workspace not found.") from exc


@app.post('/api/brands/{brand_id}/landing-audits')
def create_landing_audit(brand_id: str, request: AuditRequest):
    store = ReportStore()
    try:
        company = store.get_brand(brand_id)
        creative, image = load_creative(store, brand_id, request)
        return run_audit(store, company, request, creative, image)
    except KeyError as exc:
        raise HTTPException(404, "Company workspace or creative report not found.") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except CaptureError as exc:
        raise HTTPException(502, str(exc)) from exc


@app.get('/api/brands/{brand_id}/landing-audits/{audit_id}')
def landing_audit_detail(brand_id: str, audit_id: str):
    try:
        audit = ReportStore().get_landing_audit(brand_id, audit_id)
        if audit.get("review"):
            review = audit["review"]
            review["recommendations"] = [r for r in review["recommendations"] if not speculative_promo(r)]
        return audit
    except KeyError as exc:
        raise HTTPException(404, "Landing page audit not found.") from exc


@app.get('/api/brands/{brand_id}/landing-audits/{audit_id}/screenshot/{device}')
def landing_audit_screenshot(brand_id: str, audit_id: str, device: str):
    try:
        image = ReportStore().landing_screenshot(brand_id, audit_id, device)
    except KeyError as exc:
        raise HTTPException(404, "Screenshot not found.") from exc
    return Response(image, media_type="image/jpeg")


@app.post('/api/brands/{brand_id}/landing-audits/{audit_id}/pagespeed')
def landing_audit_pagespeed(brand_id: str, audit_id: str):
    store = ReportStore()
    try:
        audit = store.get_landing_audit(brand_id, audit_id)
        result = measure_pagespeed(audit["url"])
        store.save_landing_pagespeed(brand_id, audit_id, result)
        return result
    except KeyError as exc:
        raise HTTPException(404, "Landing page audit not found.") from exc


@app.get('/api/brands/{brand_id}/competitors')
def competitors_list(brand_id: str):
    store=ReportStore()
    try:
        store.get_brand(brand_id)
        profiles=store.list_competitors(brand_id)
        return [{**p,'links':public_links(p),'capture_count':len(store.list_competitor_creatives(brand_id,p['id']))} for p in profiles]
    except KeyError as exc:
        raise HTTPException(404,'Company workspace not found.') from exc


@app.post('/api/brands/{brand_id}/competitors')
def competitors_create(brand_id: str, profile: CompetitorProfile):
    store=ReportStore()
    try:
        store.get_brand(brand_id)
        return store.save_competitor(brand_id,profile.identity(),profile.model_dump())
    except KeyError as exc:
        raise HTTPException(404,'Company workspace not found.') from exc


@app.get('/api/brands/{brand_id}/competitors/comparison')
def competitors_compare(brand_id: str):
    store=ReportStore()
    try:
        store.get_brand(brand_id)
        return competitor_comparison([(p,store.list_competitor_creatives(brand_id,p['id'])) for p in store.list_competitors(brand_id) if p.get('active',True)])
    except KeyError as exc:
        raise HTTPException(404,'Company workspace not found.') from exc


@app.get('/api/brands/{brand_id}/customer-voice')
@app.post('/api/brands/{brand_id}/customer-voice')
def customer_voice(brand_id: str, request: Request):
    from .customer_voice import identity, research
    store = ReportStore()
    try:
        profile = store.get_brand(brand_id)
        name, domain = identity(profile)
        with store._connect() as conn:
            row = conn.execute("SELECT payload FROM customer_voice WHERE brand_id=?", (brand_id,)).fetchone()
        previous = json.loads(row[0]) if row else None
        if previous and (previous["company"],previous["domain"]) != (name,domain):
            previous = None
        if request.method == "GET":
            return previous
        result = research(profile)
        if result["failures"] and not result["items"] and previous:
            raise RuntimeError("Partial search failed. Kept the last saved reviews.")
        with store._connect() as conn:
            conn.execute("INSERT OR REPLACE INTO customer_voice VALUES (?,?)",(brand_id,json.dumps(result)))
        return result
    except KeyError as exc:
        raise HTTPException(404,"Company workspace not found.") from exc
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503,str(exc)) from exc


@app.get('/api/brands/{brand_id}/competitors/websites')
def website_research_get(brand_id: str):
    store = ReportStore()
    try:
        store.get_brand(brand_id)
        return store.get_website_research(brand_id)
    except KeyError as exc:
        raise HTTPException(404, 'Company workspace not found.') from exc


@app.post('/api/brands/{brand_id}/competitors/websites')
def website_research_create(brand_id: str, scope: WebsiteScope):
    store = ReportStore()
    try:
        profile = store.get_brand(brand_id)
        if not (profile.get('company') or {}).get('website'):
            raise ValueError('Save your website in Company information first.')
        research = discover_websites(profile, scope.model_dump())
        from .website_competitors import connect_instagram
        try:
            connect_instagram(store, brand_id, profile, research)
        except Exception as exc:
            logging.getLogger(__name__).warning('Instagram connection failed: %s', type(exc).__name__)
            research['issues'].append('Instagram analysis unavailable. Website results are still available.')
        return store.save_website_research(brand_id, research)
    except KeyError as exc:
        raise HTTPException(404, 'Company workspace not found.') from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        logging.getLogger(__name__).warning('Competitor website discovery failed: %s', type(exc).__name__)
        raise HTTPException(503, 'Website discovery is unavailable. Check Tavily and Azure, then retry.') from exc


@app.post('/api/brands/{brand_id}/competitors/websites/{research_id}/benchmark')
def website_research_benchmark(brand_id: str, research_id: str, selection: WebsiteSelection):
    store = ReportStore()
    try:
        current = store.get_website_research(brand_id, research_id)
        return store.save_website_benchmark(brand_id, research_id, benchmark_websites(current, selection.candidate_ids, selection.company_page))
    except KeyError as exc:
        raise HTTPException(404, 'Website research not found.') from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get('/api/brands/{brand_id}/competitors/{competitor_id}')
def competitor_get(brand_id: str,competitor_id: str):
    store=ReportStore()
    try:
        profile=store.get_competitor(brand_id,competitor_id)
        discoveries=store.list_competitor_discoveries(brand_id,competitor_id)
        return {'profile':profile,'links':public_links(profile),'discoveries':discoveries[:5],
                'captures':store.list_competitor_creatives(brand_id,competitor_id)}
    except KeyError as exc:
        raise HTTPException(404,'Competitor not found.') from exc


@app.put('/api/brands/{brand_id}/competitors/{competitor_id}')
def competitor_update(brand_id: str,competitor_id: str,profile: CompetitorProfile):
    try:
        return ReportStore().save_competitor(brand_id,profile.identity(),profile.model_dump(),competitor_id)
    except KeyError as exc:
        raise HTTPException(404,'Competitor not found.') from exc
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from exc


@app.post('/api/brands/{brand_id}/competitors/{competitor_id}/discover')
def competitor_discover(brand_id: str,competitor_id: str):
    store=ReportStore()
    try:
        profile=store.get_competitor(brand_id,competitor_id)
        if not profile.get('active',True):
            raise ValueError('Activate this competitor before research.')
        return store.save_competitor_discovery(brand_id,competitor_id,discover_public(profile))
    except KeyError as exc:
        raise HTTPException(404,'Competitor not found.') from exc
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from exc


@app.post('/api/brands/{brand_id}/competitors/{competitor_id}/captures')
async def competitor_capture(brand_id: str,competitor_id: str,metadata: str=Form(...),file: UploadFile | None=File(None)):
    try:
        if len(metadata)>15000:
            raise ValueError('Capture metadata is too large.')
        capture=PublicCapture.model_validate_json(metadata)
        data=await file.read(MAX_BYTES+1) if file else None
        if data is not None and (not data or len(data)>MAX_BYTES):
            raise ValueError('The image must be within 20 MB.')
        return register_capture(ReportStore(),brand_id,competitor_id,capture,data)
    except KeyError as exc:
        raise HTTPException(404,'Competitor not found.') from exc
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from exc


@app.post('/api/brands/{brand_id}/competitors/{competitor_id}/captures/{record_id}/analyze')
async def competitor_analyze(brand_id: str,competitor_id: str,record_id: str):
    store=ReportStore()
    try:
        record,data=store.get_competitor_creative(brand_id,competitor_id,record_id)
        if not data:
            raise ValueError('Capture an image before visual analysis.')
        result=await asyncio.get_running_loop().run_in_executor(_workers,analyze_competitor_asset,record,data)
        return store.set_competitor_analysis(brand_id,competitor_id,record_id,result)
    except KeyError as exc:
        raise HTTPException(404,'Competitor creative not found.') from exc
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from exc


@app.get('/api/brands/{brand_id}/competitors/{competitor_id}/captures/{record_id}/image')
def competitor_image(brand_id: str,competitor_id: str,record_id: str):
    try:
        record,data=ReportStore().get_competitor_creative(brand_id,competitor_id,record_id)
        if not data:
            raise KeyError('Image not found')
        mime={'PNG':'image/png','JPEG':'image/jpeg','WEBP':'image/webp'}.get((record.get('asset') or {}).get('format'))
        if not mime:
            raise KeyError('Image not found')
        return Response(data,media_type=mime,headers={'X-Content-Type-Options':'nosniff'})
    except KeyError as exc:
        raise HTTPException(404,'Competitor creative image not found.') from exc


@app.get('/api/brands/{brand_id}/impact')
def impact_list(brand_id: str):
    store = ReportStore()
    try:
        store.get_brand(brand_id)
        return [experiment_view(e) for e in store.list_impact(brand_id)]
    except KeyError as exc:
        raise HTTPException(404, 'Company workspace not found.') from exc


@app.get('/api/brands/{brand_id}/impact/version')
def impact_version(brand_id: str, report_id: str, image_index: int = 0):
    try:
        return public_version(version_details(ReportStore(), brand_id, Match(report_id=report_id, image_index=image_index)))
    except KeyError as exc:
        raise HTTPException(404, 'Creative version not found in this company.') from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post('/api/brands/{brand_id}/impact')
def impact_register(brand_id: str, config: ImpactConfig):
    try:
        return experiment_view(register_experiment(ReportStore(), brand_id, config))
    except KeyError as exc:
        raise HTTPException(404, 'Company or creative version not found.') from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get('/api/brands/{brand_id}/impact/{experiment_id}')
def impact_get(brand_id: str, experiment_id: str):
    try:
        return experiment_view(ReportStore().get_impact(brand_id, experiment_id))
    except KeyError as exc:
        raise HTTPException(404, 'Impact experiment not found.') from exc


@app.post('/api/brands/{brand_id}/impact/{experiment_id}/results')
async def impact_results(brand_id: str, experiment_id: str, file: UploadFile = File(...)):
    store = ReportStore()
    try:
        experiment = store.get_impact(brand_id, experiment_id)
        result = calculate_result(experiment, await file.read(5_000_001))
        return experiment_view(store.finish_impact(brand_id, experiment_id, result))
    except KeyError as exc:
        raise HTTPException(404, 'Impact experiment not found.') from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.put('/api/brands/{brand_id}/impact/{experiment_id}/review')
def impact_review(brand_id: str, experiment_id: str, review: ImpactReview):
    try:
        return experiment_view(ReportStore().review_impact(brand_id, experiment_id, review.status, review.notes))
    except KeyError as exc:
        raise HTTPException(404, 'Impact experiment not found.') from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get('/api/brands/{brand_id}/trends')
def trend_list(brand_id: str):
    store = ReportStore()
    try:
        store.get_brand(brand_id)
        return store.list_trend_research(brand_id)
    except KeyError as exc:
        raise HTTPException(404,'Brand profile not found.') from exc


@app.post('/api/brands/{brand_id}/trends/research')
async def trend_research(brand_id: str, scope: TrendScope, force: bool = False):
    store = ReportStore()
    try:
        profile = store.get_brand(brand_id)
    except KeyError as exc:
        raise HTTPException(404,'Brand profile not found.') from exc
    scope_values = scope.model_dump()
    cached = None if force else reusable_snapshot(store.list_trend_research(brand_id), scope_values, profile.get('company') or {})
    return cached if cached else await run_trend_research(store,profile,scope_values)


class TrendMonitorSettings(BaseModel):
    research_id: str | None = Field(max_length=64)


@app.get('/api/brands/{brand_id}/trends/monitor')
def get_trend_monitor(brand_id: str):
    store = ReportStore()
    try:
        store.get_brand(brand_id)
        return store.trend_monitor(brand_id)
    except KeyError as exc:
        raise HTTPException(404, 'Company workspace not found.') from exc


@app.put('/api/brands/{brand_id}/trends/monitor')
def set_trend_monitor(brand_id: str, settings: TrendMonitorSettings):
    store = ReportStore()
    try:
        store.get_brand(brand_id)
        research = store.get_trend_research(brand_id, settings.research_id) if settings.research_id else None
        if research and research['status'] != 'ready':
            raise HTTPException(400, 'Select a snapshot with verified trends.')
        return store.set_trend_monitor(brand_id, research['id'] if research else None,
                                       (utcnow() + INTERVAL).isoformat(), research['created_at'] if research else '')
    except KeyError as exc:
        raise HTTPException(404, 'Company or trend snapshot not found.') from exc


@app.post('/api/brands/{brand_id}/trends/monitor/refresh')
async def refresh_trend_monitor(brand_id: str):
    store = ReportStore()
    if not store.trend_monitor(brand_id):
        raise HTTPException(404, 'Enable automatic trend refresh for a saved scope first.')
    result = await run_monitored_trend_refresh(store, brand_id, force=True)
    if result is None:
        raise HTTPException(409, 'A refresh is already running or monitoring was disabled.')
    return result


async def run_monitored_trend_refresh(store, brand_id, force=False):
    if brand_id in _trend_research_busy:
        return None
    _trend_research_busy.add(brand_id)
    task = asyncio.create_task(asyncio.to_thread(refresh_monitor, store, brand_id, force))
    task.add_done_callback(lambda _: _trend_research_busy.discard(brand_id))
    return await asyncio.shield(task)


@app.post('/api/brands/{brand_id}/trends/{research_id}/revalidate')
async def trend_revalidate(brand_id: str, research_id: str):
    store = ReportStore()
    try:
        profile = store.get_brand(brand_id)
        previous = store.get_trend_research(brand_id,research_id)
    except KeyError as exc:
        raise HTTPException(404,'Trend research not found.') from exc
    if not previous.get('sources') or previous['expires_date']<trend_today().isoformat():
        raise HTTPException(400,'Research has no current source list. Start a new search.')
    return await run_trend_research(store,profile,previous['scope'],previous)


async def run_trend_research(store, profile, scope, previous=None):
    brand_id = profile['id']
    if brand_id in _trend_research_busy:
        raise HTTPException(429,'Research is already running for this company.')
    _trend_research_busy.add(brand_id)
    def research():
        result = research_trends(profile,scope,previous=previous)
        return store.save_trend_research(brand_id,result)
    task = asyncio.create_task(asyncio.to_thread(research))
    task.add_done_callback(lambda _: _trend_research_busy.discard(brand_id))
    return await asyncio.shield(task)


@app.get('/api/brands/{brand_id}/history')
def history_list(brand_id: str):
    store = ReportStore()
    try:
        store.get_brand(brand_id)
        return [campaign_view(c) for c in store.list_historical_campaigns(brand_id)]
    except KeyError as exc:
        raise HTTPException(404, 'Brand profile not found.') from exc


@app.post('/api/brands/{brand_id}/history/import')
async def history_import(brand_id: str, context: str = Form(...), csv_file: UploadFile = File(...), files: list[UploadFile] = File(...)):
    global _analysis_busy
    store = ReportStore()
    try:
        store.get_brand(brand_id)
        metadata = parse_history_context(context)
        if not 1 <= len(files) <= 20:
            raise ValueError('Upload 1–20 historical creative images.')
        csv_data = await csv_file.read(5_000_001)
        if len(csv_data)>5_000_000:
            raise ValueError('CSV must be 5 MB or smaller.')
        uploads, total = [], 0
        for file in files:
            data = await file.read(MAX_BYTES+1)
            total += len(data)
            if len(data)>MAX_BYTES or total>100_000_000:
                raise ValueError('Images must be at most 20 MB each and 100 MB combined.')
            uploads.append((Path(file.filename or 'image').name,data))
    except KeyError as exc:
        raise HTTPException(404, 'Brand profile not found.') from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if _analysis_busy:
        raise HTTPException(429, 'Another creative task is running. Please retry when it completes.')
    _analysis_busy = True
    try:
        future = asyncio.get_running_loop().run_in_executor(_workers,prepare_campaign,brand_id,metadata,csv_data,uploads,str(store.path))
        def release_history(_):
            global _analysis_busy
            _analysis_busy = False
        future.add_done_callback(release_history)
        return await asyncio.shield(future)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:
        if 'future' not in locals():
            _analysis_busy = False
        logging.getLogger(__name__).warning('Historical import failed: %s', type(exc).__name__)
        raise HTTPException(500, 'Historical campaign could not be imported.') from exc


@app.get('/api/brands/{brand_id}/history/{campaign_id}/creative/{creative_id}')
def historical_image(brand_id: str, campaign_id: str, creative_id: str):
    try:
        _,data = ReportStore().get_historical_asset(brand_id,campaign_id,creative_id)
    except KeyError as exc:
        raise HTTPException(404, 'Historical creative not found.') from exc
    from PIL import Image
    import io
    with Image.open(io.BytesIO(data)) as image:
        media_type = Image.MIME.get(image.format,'application/octet-stream')
    return Response(data,media_type=media_type,headers={'X-Content-Type-Options':'nosniff'})


@app.get('/api/company/search')
async def company_search(q: str):
    try:
        return await asyncio.to_thread(search_companies, q)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc


@app.get('/api/company/search/{page_id}')
async def company_search_result(page_id: int):
    try:
        return await asyncio.to_thread(company_summary, page_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc


@app.post('/api/brands/extract-pdf')
async def brand_extract_pdf(file: UploadFile = File(...)):
    return await import_guideline_file(file, extract_guidelines, 'guidelines.pdf')


@app.post('/api/brands/extract-document')
async def brand_extract_document(file: UploadFile = File(...)):
    return await import_guideline_file(file, extract_document, 'guidelines.txt')


async def import_guideline_file(file, extractor, fallback_filename):
    data = await file.read(MAX_PDF_BYTES + 1)
    try:
        result = await asyncio.to_thread(extractor, data, Path(file.filename or fallback_filename).name[:200])
        await asyncio.to_thread(ReportStore().save_guideline, result['sha256'], result['filename'], data)
        return result
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get('/api/brands/guidelines/{digest}')
def get_guideline(digest: str):
    if not re.fullmatch(r'[0-9a-f]{64}', digest):
        raise HTTPException(400, 'Invalid document ID.')
    try:
        _, data = ReportStore().get_guideline(digest)
    except KeyError as exc:
        raise HTTPException(404, 'Guideline document not found.') from exc
    media_type = 'application/pdf' if data.startswith(b'%PDF-') else 'text/plain'
    return Response(data, media_type=media_type, headers={'Content-Disposition': 'inline', 'X-Content-Type-Options': 'nosniff'})


@app.get('/api/monitoring')
def monitoring_list(brand_id: str | None = None):
    return ReportStore().list_monitoring(brand_id)


@app.post('/api/monitoring/import')
async def monitoring_import(file: UploadFile = File(...), brand_id: str = Form(''), sample_data: bool = Form(False)):
    data = await file.read(5_000_001)
    try:
        rows = parse_csv(data)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    name = Path(file.filename or 'Campaign CSV').name[:200]
    store = ReportStore()
    if brand_id:
        try:
            store.get_brand(brand_id)
        except KeyError as exc:
            raise HTTPException(404, 'Company workspace not found.') from exc
    dataset_id = store.save_monitoring(name, rows, MonitoringConfig(brand_id=brand_id, sample_data=sample_data).model_dump())
    return monitoring_get(dataset_id)


@app.get('/api/monitoring/creatives')
def monitoring_creatives(brand_id: str | None = None):
    return ReportStore().list_report_creatives(brand_id)


@app.post('/api/monitoring/meta')
def monitoring_meta(request: MetaRequest):
    store = ReportStore()
    try:
        if request.brand_id:
            store.get_brand(request.brand_id)
        result = fetch_meta(request)
    except KeyError as exc:
        raise HTTPException(404, 'Company workspace not found.') from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    account, rows = result['account'], result['rows']
    dataset = None
    if rows:
        config = MonitoringConfig(brand_id=request.brand_id, currency=account['currency'], meta_account_id=account['id'])
        name = f"Meta Ads · {account['name']} · last {request.days} days"
        dataset_id = store.save_monitoring(name, rows, config.model_dump())
        dataset = monitoring_get(dataset_id, request.brand_id)
    return {'account': account, 'row_count': len(rows), 'days': request.days, 'dataset': dataset}


@app.get('/api/monitoring/{dataset_id}')
def monitoring_get(dataset_id: str, brand_id: str | None = None, through: str | None = None):
    try:
        store = ReportStore()
        item = store.get_monitoring(dataset_id)
        config = MonitoringConfig.model_validate(item['config']).model_dump()
        if brand_id is not None and config['brand_id'] != brand_id:
            raise KeyError('Dataset not found')
        if through is not None and through not in {r['date'] for r in item['rows']}:
            raise ValueError('Select an available campaign date.')
        baseline = baseline_for(config, item['rows'], store)
        reports = {}
        for name, match in config['matches'].items():
            try:
                report, _ = store.load(match['report_id'])
                reports[name] = report['images'][match['image_index']]
            except (KeyError, IndexError):
                continue
    except KeyError as exc:
        raise HTTPException(404, 'Dataset not found.') from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {key: item[key] for key in ('id', 'created_at', 'name')} | {'config': config} | dashboard(item['rows'], config, baseline, reports, through)


@app.put('/api/monitoring/{dataset_id}')
def monitoring_update(dataset_id: str, config: MonitoringConfig, brand_id: str | None = None):
    store = ReportStore()
    try:
        store.update_monitoring(dataset_id, config.model_dump(), brand_id)
    except KeyError as exc:
        raise HTTPException(404, 'Dataset not found.') from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return monitoring_get(dataset_id, brand_id)


@app.post('/api/monitoring/{dataset_id}/append')
async def monitoring_append(dataset_id: str, file: UploadFile = File(...), brand_id: str | None = None):
    try:
        rows = parse_csv(await file.read(5_000_001))
        added = ReportStore().append_monitoring(dataset_id, rows, brand_id)
    except KeyError as exc:
        raise HTTPException(404, 'Dataset not found.') from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return monitoring_get(dataset_id, brand_id) | {'added_rows': added}


def brand_payload(store, profile, existing=None):
    payload = validate_profile(profile)
    if existing and 'guideline_documents' not in profile.model_fields_set:
        payload['guideline_documents'] = existing.get('guideline_documents', [])
    if existing and 'company_sources' not in profile.model_fields_set:
        payload['company_sources'] = {key: source for key, source in existing.get('company_sources', {}).items()
                                      if payload['company'].get(key) and payload['company'][key] == (existing.get('company') or {}).get(key)}
    for document in [*payload['guideline_documents'], *payload['company_sources'].values()]:
        try:
            store.get_guideline(document['sha256'])
        except KeyError as exc:
            raise ValueError('A source document is missing. Upload it again before saving.') from exc
    return payload


@app.post('/api/brands')
def create_brand(profile: BrandProfile):
    try:
        store = ReportStore()
        return store.save_brand(brand_payload(store, profile))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get('/api/brands/{brand_id}')
def get_brand(brand_id: str):
    try:
        return ReportStore().get_brand(brand_id)
    except KeyError as exc:
        raise HTTPException(404, 'Brand profile not found.') from exc


@app.put('/api/brands/{brand_id}')
def update_brand(brand_id: str, profile: BrandProfile):
    try:
        store = ReportStore()
        existing = store.get_brand(brand_id)
        return store.save_brand(brand_payload(store, profile, existing), brand_id)
    except KeyError as exc:
        raise HTTPException(404, 'Brand profile not found.') from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/reports/{report_id}")
def report(report_id: str):
    try:
        payload, _ = ReportStore().load(report_id)
        identical = exact_set_comparison(payload.get('comparison') or {}, [image['image_id'] for image in payload.get('images', [])]) if payload.get('compare_set', True) else None
        if identical:
            payload['semantic_comparison'] = identical
            payload['semantic_error'] = None
        for image in payload.get('images', []):
            if 'creative_review' not in image:
                image['creative_review'] = creative_review(image)
            analysis = image.get('analysis') or {}
            if 'findings' in analysis and not analysis.get('readability_version') and image.get('regions'):
                from types import SimpleNamespace
                from .recommendations import focus_readability
                focus_readability(analysis, [SimpleNamespace(**r) for r in image['regions']], image['measurements'])
                brand = (image.get('multi_agent') or {}).get('brand') or image.get('brand_consistency')
                analysis['conclusion'] = build_conclusion(analysis['findings'], brand, analysis_available=not image.get('ocr_error'))
                image['evaluation'] = build_evaluation(image, payload.get('campaign_brief'), payload.get('brand_profile'))
                image['creative_review'] = creative_review(image)
            if 'findings' in analysis and analysis.get('recommendation_policy_version') != 2:
                review_recommendations(analysis, image.get('audience_review'), payload.get('brand_profile'), legacy=True)
                brand = (image.get('multi_agent') or {}).get('brand') or image.get('brand_consistency')
                analysis['conclusion'] = build_conclusion(analysis['findings'], brand, analysis_available=not image.get('ocr_error'))
                analysis['recommendation_policy_version'] = 2
                image['evaluation'] = build_evaluation(image, payload.get('campaign_brief'), payload.get('brand_profile'))
            elif image.get('claim_review') or (image.get('evaluation') or {}).get('rubric_version') != RUBRIC_VERSION:
                image['evaluation'] = build_evaluation(image, payload.get('campaign_brief'), payload.get('brand_profile'))
            if analysis.get('design_knowledge') and 'review_steps' not in (analysis.get('conclusion') or {}):
                brand = (image.get('multi_agent') or {}).get('brand') or image.get('brand_consistency')
                analysis['conclusion'] = build_conclusion(analysis['findings'], brand, analysis_available=not image.get('ocr_error'))
        return {"id": report_id, **payload}
    except KeyError as exc:
        raise HTTPException(404, "Report not found.") from exc


class RevisionPlanRequest(BaseModel):
    image_index: int = Field(ge=0, le=19)
    step_index: int = Field(ge=0, le=50)


class RevisionReviewRequest(BaseModel):
    status: Literal['implemented','needs_work']
    note: str = Field(default='', max_length=1000)


@app.put('/api/reports/{report_id}/revision-plan')
def save_revision_plan(report_id: str, request: RevisionPlanRequest):
    store = ReportStore()
    try:
        payload, _ = store.load(report_id)
        image = payload['images'][request.image_index]
        plan = planned_change(image, request.step_index)
        store.save_report_revision_plan(report_id, request.image_index, plan)
        return plan
    except (KeyError, IndexError) as exc:
        raise HTTPException(404, 'Creative report not found.') from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.put('/api/reports/{report_id}/revision-review')
def save_revision_review(report_id: str, request: RevisionReviewRequest):
    store = ReportStore()
    try:
        payload, _ = store.load(report_id)
        previous = payload.get('previous_comparison') or {}
        if not previous.get('planned_change'):
            raise HTTPException(400, 'Open a revision created from a planned change.')
        if request.status == 'implemented' and previous.get('exact_matches'):
            raise HTTPException(400, 'The revision is identical to the original.')
        result = request.model_dump()
        store.save_report_revision_review(report_id, 0, result)
        return result
    except KeyError as exc:
        raise HTTPException(404, 'Creative report not found.') from exc


@app.post('/api/reports/{report_id}/claims')
def review_report_claims(report_id: str, request: ClaimCheckRequest):
    store = ReportStore()
    try:
        payload, _ = store.load(report_id)
        image = payload['images'][request.image_index]
        website = ((payload.get('brand_profile') or {}).get('company') or {}).get('website', '')
        company_host = (urlsplit(website).hostname or '').removeprefix('www.')
        source_host = (urlsplit(request.source_url).hostname or '').removeprefix('www.')
        allowed = not company_host or source_host == company_host or source_host.endswith('.' + company_host)
        source = capture_claim_source(request.source_url) if request.source_url and allowed else None
        review = verify_source_claims(image.get('regions') or [], request.source_url, source)
        if request.source_url and not allowed:
            review['reason'] = 'Use an official product page on the company website saved in BrandQA.'
        store.save_report_claim_review(report_id, request.image_index, review)
    except (KeyError, IndexError) as exc:
        raise HTTPException(404, 'Saved creative not found.') from exc
    image['claim_review'] = review
    return {'claim_review': review, 'evaluation': build_evaluation(image, payload.get('campaign_brief'), payload.get('brand_profile'))}


@app.get('/api/reports/{report_id}/competitor-matches')
def report_competitor_matches(report_id: str, image_index: int = 0):
    store = ReportStore()
    try:
        payload, _ = store.load(report_id)
        if not 0 <= image_index < len(payload['images']):
            raise IndexError
        brand = payload.get('brand_profile') or {}
        company_id = brand.get('id')
        companies = [(profile, store.list_competitor_creatives(company_id, profile['id']))
                     for profile in store.list_competitors(company_id) if profile.get('active', True)] if company_id else []
        brief = dict(payload.get('campaign_brief') or {})
        if not brief.get('market') and payload.get('trend_snapshot_id'):
            trend = (payload['images'][image_index].get('trends') or {}).get('scope') or {}
            brief['market'] = trend.get('market', '')
        if not brief.get('category'):
            brief['category'] = (brand.get('company') or {}).get('industry', '')
        return comparable_creatives(payload['images'][image_index], brief, companies)
    except (KeyError, IndexError) as exc:
        raise HTTPException(404, 'Saved creative not found.') from exc


@app.post('/api/reports/{report_id}/competitor-matches/{competitor_id}/{capture_id}/review')
def review_competitor_pair(report_id: str, competitor_id: str, capture_id: str, image_index: int = 0):
    store = ReportStore()
    try:
        payload, assets = store.load(report_id)
        company_id = (payload.get('brand_profile') or {})['id']
        if not 0 <= image_index < len(assets) or not store.get_competitor(company_id, competitor_id).get('active', True):
            raise KeyError(capture_id)
        record, competitor_data = store.get_competitor_creative(company_id, competitor_id, capture_id)
        if not competitor_data:
            raise KeyError(capture_id)
        data = assets[image_index][1]
        current = payload['images'][image_index]
        if data.startswith(b'%PDF-'):
            data, _, _ = open_creative_page(data, current['measurements']['creative_source']['page'], collect_text=False)
        _, own_image = analyze_image(data)
        _, competitor_image = analyze_image(competitor_data)
    except (KeyError, IndexError) as exc:
        raise HTTPException(404, 'Comparison images not found in this workspace.') from exc
    competitor_analysis = record.get('analysis') or {}
    items = [{'id':label, 'image':image, 'ocr':[r['text'] for r in review.get('regions', [])],
              'summary':(review.get('analysis') or {}).get('summary', '')}
             for label, image, review in [('Own', own_image, current), ('Competitor', competitor_image, competitor_analysis)]]
    try:
        return compare_with_azure(items, 'Compare the visible hook, product focus, supporting claims and explicit CTA. '
                                  'Distinguish visual facts from interpretation. Do not claim results, audience targeting or product superiority.')
    except Exception as exc:
        raise HTTPException(502, 'Visual comparison unavailable. The side-by-side evidence is still available.') from exc


@app.get("/api/reports/{report_id}/images/{index}")
def report_image(report_id: str, index: int, saliency: bool = False):
    try:
        payload, assets = ReportStore().load(report_id)
        if index < 0 or index >= len(assets):
            raise IndexError
        _, data = assets[index]
        if data.startswith(b'%PDF-'):
            page = payload['images'][index]['measurements']['creative_source']['page']
            data, _, _ = open_creative_page(data, page, collect_text=False)
        if saliency:
            from .saliency import saliency_overlay
            return Response(saliency_overlay(data), media_type="image/png",
                            headers={"Cache-Control": "private, max-age=3600"})
        from PIL import Image
        import io
        with Image.open(io.BytesIO(data)) as image:
            mime = Image.MIME.get(image.format, "application/octet-stream")
        return Response(data, media_type=mime, headers={"X-Content-Type-Options": "nosniff"})
    except (KeyError, IndexError) as exc:
        raise HTTPException(404, "Image not found.") from exc


@app.get('/api/reports/{report_id}/source/{index}')
def report_source(report_id: str, index: int):
    try:
        _, assets = ReportStore().load(report_id)
        if not 0 <= index < len(assets) or not assets[index][1].startswith(b'%PDF-'):
            raise KeyError(index)
        return Response(assets[index][1], media_type='application/pdf', headers={'Content-Disposition':'inline', 'X-Content-Type-Options':'nosniff'})
    except KeyError as exc:
        raise HTTPException(404, 'PDF source not found.') from exc



