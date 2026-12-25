# BrandQA — setup, verification, demonstrations and continuation

**Handoff checkpoint: 23 December 2026.** Read [01-PROJECT-CONTEXT.md](01-PROJECT-CONTEXT.md) and [02-IMPLEMENTATION-ARCHITECTURE.md](02-IMPLEMENTATION-ARCHITECTURE.md) before beginning development. This file contains the operational details and current evidence of what works.

## 1. Transfer the project to another AI or machine

For the same machine, open the project directory in the new AI coding session. The application code, dependency declarations and test materials are already in the repository. Share the three handoff documents as context.

For a new machine, transfer the source project, including `brandqa/`, `frontend/` (source and package-lock.json), `tests/`, `docs/`, `test-materials/`, `README.md`, `requirements.txt`, and `.env.example`. Regenerate `.venv/` and `frontend/node_modules/` by installing dependencies. Build caches and logs need not be transferred.

If existing saved local workspaces are needed, privately back up `data/reports.sqlite3` while the application is stopped, or use a consistent SQLite backup. It contains the actual saved company profiles, guideline files, report images, performance data and model outputs. Transfer relevant data fixtures in `data/brand-samples/` and `data/quality-runs/` if needed for benchmarking, subject to rights and private-data handling. Third-party creatives are local analysis samples and have no redistribution license from this project. A fresh database will be empty.

Do not copy secrets into an AI handoff, documentation, screenshots, sample CSVs or logs. Create a new local `.env` from the example and supply valid authorized credentials. Neither the Azure key nor the historical Meta access token is necessary in these documents. Keep the Meta token request-only.

## 2. Install and launch

### Prerequisites

- Python 3.10+ (64-bit, supported by current PaddlePaddle wheels).
- Node.js and npm compatible with Next.js 16.
- Tesseract OCR with English language data, recommended for local measurement. On Windows its conventional path is `C:\Program Files\Tesseract-OCR\tesseract.exe`; the application also looks for it on PATH. PaddleOCR is a fallback and may need a first-use model download.
- An Azure OpenAI deployment named/configured for GPT-4.1 with multimedia structured responses supported, and access to Responses API Web Search for the trend and public competitor features.
- Internet connectivity only for live Azure, public research/lookup or authorized Meta API requests. Much local processing and mocked testing can work without an AI key.

### Python setup (PowerShell)

```powershell
cd C:\Users\sayantan\Desktop\BrandQA
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Use the actual new project path if moved. If an existing `.env` already contains working settings, retain it securely rather than overwriting it.

Edit `.env` to supply the resource endpoint, actual deployment name and local key:

```dotenv
AZURE_OPENAI_ENDPOINT=https://your-resource.services.ai.azure.com/openai/v1
AZURE_OPENAI_DEPLOYMENT=gpt-4.1
AZURE_OPENAI_API_KEY=replace-with-your-credential
```

The client accepts a supported Azure resource root or the `/openai/v1` endpoint and normalizes the base URL. Check deployment name rather than assuming every resource calls it gpt-4.1.

Start the backend from the repository root:

```powershell
.\.venv\Scripts\python.exe -m uvicorn brandqa.api:app --host 127.0.0.1 --port 8000
```

In a second terminal:

```powershell
cd frontend
npm ci
npm run dev -- --hostname 127.0.0.1 --port 3000
```

Open [the local application](http://127.0.0.1:3000). Confirm that [the health endpoint](http://127.0.0.1:8000/api/health) returns status ok and [the API docs](http://127.0.0.1:8000/docs) load. Keep both server terminals running, and restart the backend after editing Python source. Next.js development normally hot-reloads frontend edits. The previous assistant started both servers successfully, but process lifetime across sessions and restarts is not guaranteed.

For a basic CLI report, execute `.\.venv\Scripts\python.exe -m brandqa path\to\creative.png`. The full brand-aware flow is through the API/UI.

### Local design knowledge retrieval setup (optional semantic mode)

The current Windows repository uses a uv-managed virtual environment, which may not contain pip. The updated design engine works with lexical retrieval using the standard dependencies. To reproduce the verified local semantic mode, install the optional requirements, then explicitly acquire the public CPU model once:

```powershell
uv pip install --python .venv\Scripts\python.exe -r requirements-design.txt
$env:HF_HOME=(Join-Path (Get-Location).Path 'data\design-model-cache')
.\.venv\Scripts\python.exe -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2',device='cpu').save('data/design-embedding-model')"
```

The historical installation completed with ChromaDB 1.5.9 and Sentence Transformers 5.7.0. Installation and model download took several minutes, with initial CPU/model loading overhead on Windows. Store the model under `data/design-embedding-model` in the new machine or obtain it again. The application initializes the local model/index once per analysis process and automatically uses lexical retrieval if the optional model is unavailable. It does not fetch new weights while analyzing. Force lexical mode using `$env:BRANDQA_DESIGN_RETRIEVAL='lexical'` when running local regression tests or avoiding first-use overhead.

Verify actual semantic retrieval by running:

```powershell
.\.venv\Scripts\python.exe -c "from brandqa.design_principles import retrieve_principles; entries,method=retrieve_principles('tiny body text on mobile','typography'); print(method,[p['id'] for p in entries])"
```

The previous live run returned `local semantic + lexical` with type_preview, type_readability and type_roles. An installation without local weights will report a lexical method.

## 3. Verification commands and expected baseline

From the repository root:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

For the complete suite including installed OCR integration:

```powershell
$env:BRANDQA_RUN_OCR_TEST='1'
$env:PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK='True'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

From `frontend/`:

```powershell
npx tsc --noEmit
```

Use `npm run build` as a production-build check when frontend changes warrant it. Avoid assuming successful typechecking implies the actual browser workflow works.

Latest verified baseline after the design knowledge and recommendation improvements: **130 tests passed with no skips** when real OCR integration was enabled and lexical retrieval was selected for the automated suite. The final suite took about 61 seconds on the previous machine; earlier runs were faster. TypeScript check passed. Most automated model calls are mocked. Local semantic retrieval was separately exercised with the actual installed MiniLM model and ChromaDB, and IBM and RTS completed live Azure reviews. The previous competitor checkpoint had 124 passing tests. Re-run tests before claiming this baseline on a different machine or after code edits.

### Test map

- Image validity, local measurement, contrast, duplicates, text regions, literal OCR punctuation: `test_analysis.py`, `test_regions.py`, `test_contrast_duplicates.py`.
- Analysis API, persistence, isolation, lifecycle and progress: `test_api.py`, `test_storage_comparison.py`, `test_end_to_end.py`.
- Design catalog, claim verification, agents, quality benchmark: `test_design_principles.py`, `test_claim_verification.py`, `test_agent_workflow.py`, `test_quality.py`.
- Brand, PDF/audience, deterministic source evidence, recommendation and text-color guardrails: `test_brand.py`, `test_pdf_audience.py`, `test_deterministic_brand_evidence.py`, `test_color_recommendations.py`, `test_recommendation_guard.py`, `test_brief.py`.
- Company search, scoring and research: `test_company_lookup.py`, `test_evaluation.py`, `test_trends.py`.
- Historical, monitoring, impact and social import: `test_historical.py`, `test_monitoring.py`, `test_impact.py`, `test_meta_ads.py`, `test_competitor.py`.

For a focused suite, use `-p "test_competitor.py"` (or a relevant filename) after unittest discover. Verify edge cases such as missing evidence, malformed input, account mismatches, ambiguous profiles, retry/deduplication, sample-versus-real data, context mismatch and company isolation. Test error states rather than relying only on successful model calls.

## 4. Complete end-to-end demo with fictional Northstar Outdoors

Use [test-materials/northstar-outdoors/START-HERE.md](../test-materials/northstar-outdoors/START-HERE.md) and its fixtures. This is the quickest repeatable test without private customer data.

1. Open the company directory and create Northstar Outdoors, using `company-details.txt`. Its website and brand are fictional.
2. Add `brand-guidelines.pdf`. Review the extracted rules and open source pages, approve correct candidates and fill missing areas using `brand-rules.txt`. Add `00-approved-logo.png` as the approved reference. Save.
3. In Creative understanding, enter campaign fields from `campaign-brief.txt`. The PDF copy of the brief is a reference for manual entry.
4. Upload `01-trail-ready.jpg` and analyze. Inspect OCR evidence, creative design principles, brand checks, missing rubric dimensions, and concise recommendations.
5. Upload `01-trail-ready.jpg` and `02-trail-variant.jpg` together with comparison selected. Inspect separate reports and the comparison. Run the additional `03-low-contrast.jpg` and `04-off-brand.jpg` cases to check contrast, off-brand colors, a deliberately prohibited claim and missing CTA.
6. Optional: rerun with **Compare evidence-agent workflow** selected. Inspect baseline versus coordinated results. Verify uncertain or missing evidence is downgraded, not spuriously passed.
7. Open Monitoring. Import `campaign-performance.csv`, mark data simulated and match each CSV creative to an actual saved report. Use CTR target 2%, ROAS target 2 and minimum 1,000 impressions. Image 01 is designed for CTR 3% and ROAS 5×; the other three have CTR/ROAS below target. Inspect alerts for relevant creative evidence and contextual checks.
8. Switch company and return. Verify the company, guidelines, analyses and monitoring remain saved, and that another company does not show this company's reports.

The image and campaign fixtures are synthetic. Correctness includes appropriately expressing uncertainty on hard visual claims, not simply returning the expected model label every time.

## 5. Real brand evidence and regression history

### Five-brand image evaluation

See [five-creative-sources.md](five-creative-sources.md) and `data/brand-samples/` for Nike Kobe Bryant, adidas Muhammad Ali, Coca-Cola illustration, McDonald's visual and Apple billboard photograph. Some are portfolio examples, with official campaign usage unestablished. The Apple example contains multiple billboards. These distinctions matter when judging visual evidence.

The set was used to test design principle identification, comparison, evidence validation and baseline versus optional specialist-agent behavior. The Coca-Cola silhouette highlighted a failure mode in which the model interpreted a graphic silhouette as a face. A focused positive face-rule review was added. Other fixes address exact OCR wording, uppercase evidence, text color and uncertainty.

Repeat benchmark helpers are `tests/run_claim_review_benchmark.py`, `tests/run_agent_workflow_benchmark.py` and `/quality`. The Quality page supports one to three repetitions where source samples and prior OCR are available. It reports seeded incorrect/uncertain findings caught or missed, supported findings wrongly flagged and unavailable results. Saved runs are under `data/quality-runs/`. Treat it as a small controlled regression set rather than a production accuracy estimate.

### HPM, Glaston, IBM, Red Hat and RTS

See `test-materials/real-brands/`, its [extended baseline](../test-materials/real-brands/extended-test/RESULTS.md), [deterministic retest](../test-materials/real-brands/extended-test/RETEST.md), and [trend and weighted-scoring retest](../test-materials/real-brands/extended-test/TREND-RETEST.md). These include public documents, actual guideline PDFs, source metadata, creatives, approved reference examples and JSON reports.

| Deterministic retest | IBM | RTS |
|---|---|---|
| Logo candidate | 76.9% missed → 91.5% candidate | 86.2% candidate → 85.2% partial/uncertain |
| Text evidence | 24 noisy OCR regions → 4 source lines | 32 noisy OCR regions → 14 source lines |
| Typography | Review → IBM Plex Sans Light pass | Review → source Nunito Sans versus supplied Bosch Sans fail |
| Rule results | 0 pass, 4 review → 2 pass, 2 review | 1 pass, 4 review → 1 fail, 4 review |

The RTS rule concerned a 2024 guideline applied to a 2025 asset. The later guideline revision requires confirmation before declaring definitive brand noncompliance. The logo candidate did not capture the full RTS lockup, so clearance remains uncertain. The improved PDF extraction reduced IBM candidate count from 74 to 55 and RTS from 36 to 29, recovering missing RTS RGB colors and styled font specifications.

The local 27-page brochure benchmark found 6/6 expected logos, zero false candidates on 21 negative pages and 25/27 expected OCR phrases. Reproduce with:

```powershell
.\.venv\Scripts\python.exe test-materials/real-brands/benchmark/run-local.py --output test-materials/real-brands/benchmark/local-results.json
```

#### IBM Test workspace

The user previously created an existing **IBM Test** workspace (ID `c23af69b-f5a7-4bb7-b78a-d8dca6e4d8f8`). If the original database is available, open [its overview](http://127.0.0.1:3000/overview?brand=c23af69b-f5a7-4bb7-b78a-d8dca6e4d8f8). Use `test-materials/real-brands/extended-test/ibm-guidelines.pdf`, `ibm-approved-logo.png`, `ibm-creative.pdf` or `ibm-creative.jpg`. The `ibm-workflow/` directory contains rendered creative-page images and three explicitly simulated CSVs covering history, monitoring and impact.

Test the seven feature pages for this company in sequence. Supply relevant context and approve PDF rules, review and optionally compare actual creative pages, inspect rubric coverage, evidence and recommendations, import simulated history/monitoring, and register version comparisons before loading impact results. Verify company context appears in each report.

### Live trend results

The previous IBM and RTS tests used actual Azure Web Search. IBM retained 5 source-linked trend signals from 6 fresh dated pages; RTS retained 4 signals from 10 fresh dated pages. IBM found related AI governance/adoption/scale themes. RTS surfaced production and mobility trends but held 5G-specific and other technical product claims for specification confirmation.

The weighted scoring retest had assessed weight 39.5% for IBM and 72.5% for RTS. Provisional scores were 100 and 94.5 respectively. Both were incomplete, and final scores were unavailable. These are saved historical runs, not expected fixed model outputs. Real history and some audience/brand input coverage were missing.

## 6. Repeatable historical, monitoring and impact demo

See the complete [historical sample instructions](../test-materials/historical-sample/START-HERE.md) and corresponding JSON reports.

1. Create/open the Northstar historical-demo company. Import assets 01–05 and `campaign-performance.csv` with objective **Drive collection visits**, audience **Weekend hikers**, channel **Instagram feed**, primary KPI **CTR**, currency **USD**, and sample flag selected.
2. Review `06-new-creative.jpg` using the matching context. Eligible short-copy group median CTR is 3.50%, longer-copy group median CTR is 1.10%; the low-sample example is excluded. The new image resembles the detailed group and the historical finding proposes a shorter supporting message with a controlled test, preserving mandatory brand wording.
3. Change the new creative's channel to Email and repeat. Similarity matches remain, but performance-linked recommendations are withheld due to incomparable context.
4. In Monitoring import `monitoring-day-1.csv`, match the saved report, specify the baseline and targets. Append `monitoring-day-2.csv`. Replaying through day 2 should produce CTR 1.67%, CPC 1.80 and ROAS 2.22×, versus 3.00%, 1.00, and 5.00× on day 1. CPA may be gated for too few conversions. Reimporting identical rows should add zero rows.
5. Analyze `06-new-creative.jpg` and `07-revised-creative.jpg` as original and variation. Register a simulated experiment with CTR primary KPI, June 5–6, 2026, matching context, and the measurable copy-length change.
6. Upload `impact-sample.csv`. Expected simulated A/B counts are 20,000 impressions per arm, 240 vs. 360 clicks, 1.20% vs. 1.80% CTR, a 50% relative lift and +0.60 percentage points absolute. Conditional statistical output was 95% CI +0.36–+0.84 percentage points and p ≈ 7.97×10⁻⁷ under declared assumptions.
7. Approve the simulated lesson after inspecting original/revised evidence. Review `08-future-creative.jpg` with explicit selected learning. Check that the future recommendation cites the stored experiment and does not become real-world performance evidence.

The original DB contains the historical-demo company with ID `b5be6169-f8c3-4303-af38-6c355f560d7c`. [History](http://127.0.0.1:3000/history?brand=b5be6169-f8c3-4303-af38-6c355f560d7c), [monitoring](http://127.0.0.1:3000/monitoring?brand=b5be6169-f8c3-4303-af38-6c355f560d7c) and [impact](http://127.0.0.1:3000/impact?brand=b5be6169-f8c3-4303-af38-6c355f560d7c) are saved demo pages. New machines without this database need to create/import them.

## 7. Latest competitor tests and workflow

Open [the saved sportswear public demo](http://127.0.0.1:3000/competitors?brand=a43ef6ef-0a17-46be-8e52-e849259f26b7) if the original database is present.

### Steps

1. In any company, choose Context intelligence → Competitors → Add competitor.
2. Enter a competitor name and two-letter search country (for example Oracle, IN; Patagonia, US). Leave account handles empty. Click **Save & find accounts**.
3. Inspect returned public directory or source-backed suggested accounts, open each actual profile, and confirm the correct account. If search is sparse, enter the official profile manually or verify it during capture.
4. Review public post links; open the original page before capturing. For paid ads, use the public Meta Ad Library link and choose an individual ad. Record the actual advertiser URL, source URL, copy/CTA, platform and optional image or observed engagement.
5. Click **Save & analyze creative** when an image is attached. Wait for saved visual analysis. Review the visual strategy and confirmed design observations.
6. Switch to **Compare brands**. Inspect source-linked recorded patterns, CTA choices, formats and supported principles. Candidate search links do not inflate captured-record counts.

### Previous verified live results

- The first Nike/adidas public demo inspected four paid Meta Ad Library records (two per brand). Source captures, individual analysis JSON and comparison are in [competitor-samples/START-HERE.md](../test-materials/competitor-samples/START-HERE.md). The demo found shared scale/hierarchy, figure-ground separation and balance/negative space. It also exposed Adidas headline OCR and Nike stylized-lettering errors, leading to the focused OCR and exact-text gate.
- In IBM Test, Microsoft discovery produced 8 candidate links (3 Facebook, 5 Instagram) and a reviewed Copilot public ad, [Ad Library record 2462971647566064](https://www.facebook.com/ads/library/?id=2462971647566064). Difficult white-overlay headline text on the social preview was recovered with the band-based OCR fallback. The fixture is `test-materials/competitor-samples/microsoft-copilot-2462971647566064.jpg`.
- Final generic name-only discovery test in isolated API test workspaces returned Oracle with 5 Facebook post links and zero Instagram indexed posts, alongside source-linked oracle account suggestions on both platforms. Oracle Careers also appeared as a separate post-derived Facebook account lead. Patagonia returned 7 Facebook / 10 Instagram post candidates in the isolated run, with both patagonia accounts from the directory. Confirming accounts and fetching persisted discovery/profile succeeded. The live search JSON is `data/competitor-generic-check.json` if transferred.
- A separate browser run created Patagonia in the sportswear demo using its name and US market alone. It returned **2 account suggestions, 9 Facebook and 10 Instagram post links**. Both public account profiles were inspected and explicitly confirmed. The browser captured the image of Patagonia's [Matilija Dam Instagram post](https://www.instagram.com/p/DhG1TLXDq7v/), then completed real Azure visual analysis. It recognized the large scissor and dashed-line symbol as the central concept, with supported scale/hierarchy and balance/negative-space findings. The comparison page displayed the new record alongside the four prior Nike/adidas captures.

That Patagonia demo is saved under competitor ID `f8e807cb-5ed7-4ae5-9933-9aea829a5e2d` in the sportswear workspace. The selected record ID is `736013ac-dcac-438e-a866-9d94db4d7146`. [Open the saved Patagonia creative library](http://127.0.0.1:3000/competitors?brand=a43ef6ef-0a17-46be-8e52-e849259f26b7&competitor=f8e807cb-5ed7-4ae5-9933-9aea829a5e2d).

Search result counts will change between runs; they are subject to indexing and source availability. Oracle's incomplete Instagram post discovery is a known example. The system remains usable by manual verified capture for unfamiliar brands. Ads Library API access returned permission error 10 during previous testing; public capture is the supported competitor paid-ad path.

### Own-brand Meta testing

Using Monitoring → Connect Meta Ads, enter an authorized account ID and a read access token containing ads_read. Choose a supported snapshot window. The account must belong to or be authorized by the user. Inspect returned data and match ads to reports. The prior user supplied a token and an account ID; never repeat their credentials from prior conversation. Re-obtain valid access locally for a new live test. Public competitor analysis uses its separate workflow.

### Latest development and live regression — design retrieval and recommendations

On 23 December 2026 the 10-principle catalog was expanded to 22 source-backed entries. The new JSON knowledge entries and the local semantic/lexical retrieval code were implemented, the actual MiniLM model was downloaded, and ChromaDB was tested locally. A small retrieval check found suitable typography principles for tiny mobile text, grouping/alignment principles for related labels, and message/action/product principles for landing-page intent. Full live creative analysis retrieved 16 of 22 entries for each asset.

The same IBM AI report and RTS NOMAD flyer PDFs, saved company rules, existing briefs and applicable trend context as the historical weighted-evaluation reports were reused. This permits a comparison of the output and evidence across implementation versions, while model judgments can vary independently of code changes.

| Test | IBM | RTS |
|---|---|---|
| Original saved weighted report | 39.5% assessed weight, no safe recommended change | 72.5% assessed weight, one source-font correction |
| First v2 live review | 16 retrieved principles, a proposed title hierarchy change exposed a false positive | Four proposed changes, including local preview readability; two model suggestions overlapped |
| Final live review | 16 retrieved principles; four source lines recognized as one continuous title; false hierarchy change withheld; 68.5% assessed weight | 16 retrieved principles; source font mismatch retained; four supporting regions measured at 4.5–4.8 px in the 360 px preview; 22.5% assessed weight |
| Final presentation | Headline explicitly requests logo and color verification; no approved creative change | One conditional source-font correction, plus one measured text-readability verification action requiring approved brand treatment |

IBM's visible source lines T1–T4 all have approximately 21 px preview box heights and one consistent PDF font. The initial response incorrectly treated portions of one title as separate headline and supporting roles. The source-title guard withheld that recommendation when the model repeated it. The final report retained supported design references including scale/hierarchy, visual contrast, layout alignment, balance/negative space and visual storytelling.

RTS's source PDF declares Nunito Sans, while its supplied guideline specifies Bosch Sans. The action remains to verify the applicable guideline revision and apply the correct approved family when required. It is not a new mismatch, as the earlier deterministic implementation had already detected it. The new engine adds source-linked implementation guidance and a measured review action for T8 and T12 (4.5 px) and T6 and T7 (4.8 px). Brand review held the actual type-size change, so the final report asks for verification of readability and approved treatment before editing. The initial overlap between local and model typography suggestions was addressed through recommendation deduplication. The engine also makes backing/contrast suggestions conditional when local contrast estimates are unavailable.

The final RTS AI claim review returned unavailable verdicts for some model observations, lowering coverage from earlier results. Preserve the distinction between verified measurement, model interpretation and actual approved recommendation. These two examples demonstrate retrieval, evidence gating, source links and practical review behavior. They do not establish broad accuracy or performance uplift.

### Open and reproduce the new results

- [IBM final creative review](http://127.0.0.1:3000/?report=05deb217-1d07-4468-abe0-07d534e42607). Expand **Design principles**, then **Research used** to see the sixteen selected principles and their source links. Open Recommendations to inspect the targeted logo and color verification conclusion.
- [RTS final recommendations](http://127.0.0.1:3000/?report=f1fe26a2-c183-458f-896a-4bb1cd55b5b3&view=recommendations). Expand the source-font correction and **Verify before revising**, inspect the measured text sizes, source links and clickable evidence highlights.
- Original inputs remain in `test-materials/real-brands/extended-test/` as `ibm-creative.pdf`, `rts-creative.pdf`, associated guidelines, and the older `*-weighted-evaluation.json` baselines.
- Intermediate and final API responses were saved under `data/design-v2-ibm.json`, `data/design-v2-rts.json`, `data/design-v2-ibm-final.json`, `data/design-v2-rts-final.json`. The verified reopened report presentations are `data/design-v2-ibm-verified-view.json` and `data/design-v2-rts-verified-view.json`. The final presentation derives review actions from the stored evidence without changing the underlying model finding snapshot.
- The browser was used to confirm the actual source-backed recommendation, measured-text verification, evidence highlighting controls and the IBM knowledge retrieval panel. The live analyses completed in approximately 158 seconds for IBM (initial load included) and 94 seconds for RTS (warm process). First-run model startup and external claim review times vary.

To repeat, select the same company, brief, saved guidelines and actual PDF page. Analyze, inspect both Design principles and Recommendations, verify the reported research retrieval method and source IDs, and compare claims that were held rather than only counting accepted changes. Run `test_design_principles.py` and `test_recommendation_guard.py` for focused regression tests; the final full suite is 130 passing tests with OCR.

## 8. Troubleshooting

| Symptom | Investigation and recovery |
|---|---|
| Can't fetch / network error | Ensure both backend and frontend are running, verify /api/health, inspect Uvicorn and Next.js terminal logs, confirm API origin and CORS. Reload the workspace. |
| Analysis runs for a long time | Look at actual progress stages, backend logs and saved reports. OCR, multimodal review, separate evidence review and additional images add runtime. Check whether the request is still active or the report has already saved before initiating another job. |
| HTTP 429 | A main analysis is already running. Wait for completion and reuse its saved report when possible. |
| Azure unavailable | Verify resource endpoint, exact model deployment, local credentials, network availability and API feature support. Avoid printing secret values. Preserve local completed measurements. |
| OCR not working | Confirm Tesseract and language data, run the opt-in OCR test, inspect confidence and text regions; inspect PDF selectable text when available. |
| False logo/typography finding | Inspect actual source PDF fonts, supplied logo variant, crop and local box. Require evidence and retain needs-review if variant or lockup unresolved. |
| PDF rules look wrong | Review the original page and scope, verify table/label context, edit before approval. The parser does not handle every scanned or complex layout. |
| Missing/zero-looking scoring dimension | Check actual missing criteria, assessed weight, audience source, corporate rules, trend snapshot match or real historical cohort. Unknown evidence is distinct from zero performance. |
| No competitor posts | Check both public platform search availability, market, spelling, account suggestions, current profile and manual source capture. Never guess a handle or invent metrics. |
| No historical recommendation | Verify objective, audience, placement, KPI, currency, sample flag, cohort exposure and group sizes. Visual similarity alone is insufficient. |
| Meta import fails or returns no rows | Verify account authorization, read permission, token validity, date window and data availability; inspect account verification state. Use CSV as available. |
| Experiment does not approve learning | Inspect version evidence, primary KPI and declared conditions, complete date coverage, exposure and result, practical-change gate and isolated feature evidence. |

## 9. Remaining work and suggested continuation order

Broad original feature coverage has been implemented. The expanded assignment brief adds a website audit and continuous monitoring, and the user approved building the research-backed knowledge base and recommendations first. Those first two features are now implemented and retested. The next agreed feature is website/landing-page intelligence; no website audit code or automatic trend/competitor scheduler exists yet.

### Agreed next implementation phases

1. **Website and landing-page audit (next).** Create a company-scoped page for entering a website or landing-page URL and saving a timestamped audit. Capture actual desktop/mobile screenshots and page text using Playwright and an appropriate permitted content extractor, such as Firecrawl if its API is available. Evaluate standard performance, SEO and accessibility using Lighthouse or PageSpeed Insights. Reuse the existing GPT-4.1, brand rules and local design retrieval for interpretation. Show a concise set of source-backed fixes with meaningful screenshot/element evidence, and persist the audit. Test two genuine public company websites and failure cases.
2. **Creative-to-landing-page consistency.** Let users select one saved creative and one recorded page audit. Identify explicitly observable differences in product, offer, claims, message, CTA and branding. Link each finding to both source artifacts, distinguish missing information from actual conflict, and propose a specific change or verification. Use the existing report and recommendation infrastructure where practical. Later feed useful landing-page findings into the campaign monitoring diagnosis.
3. **Continuous trend intelligence.** Extend existing scoped research with configured refresh schedules (consider APScheduler), timestamped snapshots, source freshness, change detection, cached results and deduplication. Preserve manual refresh and show last success/failure. Use permitted sources and existing Azure Web Search, adding tools such as RSS or Tavily only if they add real value and required access is available.
4. **Continuous competitor intelligence.** Extend the watchlist with optional competitor website URLs, change monitoring (evaluate ChangeDetection.io), meaningful changes to headlines, offers, launches and positioning, and concise source-linked briefings. Retain genuine public Facebook/Instagram evidence and authorized own-brand monitoring separately. Do not assume private competitor campaign metrics or unrestricted social APIs.
5. **Improve the existing intelligence loop.** Continue extending validated knowledge, practical visual suggestions and before/after examples where feasible, evidence benchmarks, and real authorized monitoring/impact data. Avoid feature expansion that distracts from the prototype's original evidence-to-learning loop.

For each phase, inspect the current code first, use proven libraries when useful, agree on the technical flow with the user before large implementation changes, and preserve the seven-section company workspace. Test a real end-to-end workflow and the corresponding failure/missing-data cases. The earlier broader assignment prompt suggested Gemini, Tavily, Firecrawl, Docling, ChromaDB and several other tools; only genuinely useful integrations should be introduced. Azure GPT-4.1 and Next.js remain the working application stack. ChromaDB and local Sentence Transformers are already installed and implemented. Website extraction and scheduled monitoring still need decisions and setup.

### Ongoing quality priorities

1. **Measurement and evidence accuracy.** Expand labeled real creative coverage with difficult typography, logo variants, tiny overlays, mixed scripts, decorative text, product details and images with no headline. Compare OCR/region detection and logo completeness against human annotations. Benchmark before changing thresholds. Add PDF layout-aware table and exception extraction, and scanned-guideline support when needed.
2. **Stronger practical creative conclusions.** The v2 recommendation engine already ranks source-linked actions, highlights regions and separates held changes from verification actions. Continue testing claim accuracy, deduplication and specific edits with additional brands. Extend visual revision examples only when useful and authorized, and validate rubric/recommendation confidence with controlled regression cases.
3. **Competitor data depth.** Improve account/platform discovery for small or ambiguous brands, source freshness, capture ergonomics, and coverage across markets. Investigate permitted official public APIs as access permits. Support repeatable refresh, provenance and duplicate handling. Keep manual verification for opaque posts and unavailable paid-ad API access. LinkedIn and other social platform connectors remain future work.
4. **Audience and trend specificity.** Add validated audience research or user-provided first-party datasets, deeper source diversity and design-format-specific trends, stronger dates and source freshness, and relevance scoring backed by actual labeled judgments.
5. **Real performance-based learning.** Obtain real authorized campaign data, run controlled creative changes, and evaluate repeatable patterns. Before/after changes and descriptive ratios need caution. Improve comparable cohort size and experiment methods without substituting synthetic numbers.
6. **Monitoring automation.** Scheduled authorized Meta refreshes, platform connectors where credentials and access allow, normalized source IDs, retry/deduplication, clear status and actual historical baselines. Current monitoring supports manual update/replay and Meta snapshot import.
7. **Export and scale.** Improve shareable reports, review workflows, durable background jobs, retention/backups, and production authentication/company authorization only if changing from the selected local prototype scope. The existing SQLite database and company selector are suitable for the current single-machine workflow, not a production multi-tenant access boundary.

## 10. Final acceptance checklist for future changes

- Validate the request against the seven product features and existing paths. Read relevant implementation, existing tests and previous real-world fixture results.
- Preserve company-specific scope, original report evidence and idempotent retry behavior.
- Use deterministically measurable inputs wherever practicable.
- Verify error/missing-data and uncertainty handling alongside successful results.
- Keep a concise visual-first UI, clear back navigation and optional rather than forced comparison.
- Run relevant automated tests, then the full suite and typecheck as appropriate. For a user-facing feature, perform a real browser workflow and confirm the persisted result.
- For new AI/web integrations, use a live test when valid credentials and network are available. Retain source evidence and identify any aspects tested only with mocks.
- State exactly what improved, what was verified and what remains dependent on inputs or access. Real campaign conclusions require real campaign evidence.

### Additional reference files

- [Original HLD](HLD.md) and [technical image-analysis design](image-analysis-technical-flow.md).
- [Existing project README](../README.md), including installation, original feature guides and architecture views.
- [Editable architecture bundle](intelligent-creative-qa-hld.excalidraw) and [full-board preview](intelligent-creative-qa-hld.png).
- [Northstar test guide](../test-materials/northstar-outdoors/START-HERE.md), [history/impact guide](../test-materials/historical-sample/START-HERE.md), [competitor guide](../test-materials/competitor-samples/START-HERE.md), and [real brand verification results](../test-materials/real-brands/extended-test/RETEST.md).
