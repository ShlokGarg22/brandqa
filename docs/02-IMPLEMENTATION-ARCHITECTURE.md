# BrandQA — implementation architecture and contracts

This document explains the current implementation for an AI taking over the repository. See [project context](01-PROJECT-CONTEXT.md) for product intent and [run/test roadmap](03-RUN-TEST-ROADMAP.md) for setup, fixtures and next work. The original [HLD](HLD.md) is also available.

## 1. Runtime and architecture

- Backend — Python 3.10+, FastAPI, Uvicorn, Pydantic v2, process and thread executors. Main ASGI app is `brandqa.api:app`.
- Frontend — Next.js 16 App Router, React 19, TypeScript, Lucide icons, shared CSS. Development UI on port 3000, Python API on port 8000. Each route uses the company workspace shell.
- Pixel/document processing — Pillow, NumPy, OpenCV headless, Tesseract English OCR and PaddleOCR/PaddlePaddle fallback, pypdfium2 for PDF rendering/text extraction. Some historical design notes mention PyMuPDF, but the actual dependency is pypdfium2.
- AI — Azure OpenAI v1 through the OpenAI Python SDK. GPT-4.1 is the configured deployment. Structured multimodal chat responses use Pydantic schemas; Azure Responses API Web Search powers trends and indexed competitor discovery.
- Design retrieval — curated versioned JSON and Python catalog, optional local Sentence Transformers (all-MiniLM-L6-v2 on CPU) and ChromaDB, with local lexical fallback. The model and its cache stay under the project data directory when installed using the documented setup.
- Persistence — Python sqlite3, immutable report snapshots and original uploads in one local SQLite database. No separate vector store, framework orchestration service or authentication backend currently required.

```mermaid
flowchart TD
    W["Next.js company workspace"] --> A["FastAPI API"]
    A --> C["Company rules, brief and context retrieval"]
    A --> I["Image and PDF preparation"]
    I --> M["Local OCR, geometry, colors, contrast, logo and fingerprints"]
    C --> R["General visual, brand and audience reviewers"]
    M --> R
    R --> V["Claim checks and optional evidence reviewer"]
    V --> E["Deterministic weighted evaluation"]
    V --> N["Brand-compatible recommendations"]
    E --> S["SQLite immutable reports"]
    N --> S
    S --> P["Monitoring and creative version comparison"]
    P --> L["Approved learning and historical evidence"]
    L --> C
    X["Public web and directory sources"] --> C
    D["Authorized Meta account and CSV uploads"] --> P
```

## 2. Repository map

### Backend

| Module | Responsibility |
|---|---|
| `brandqa/api.py` | HTTP routes, validation, background execution, progress, overall image workflow, context selection, report assembly and recovery. |
| `brandqa/analysis.py` | Image normalization, dimensions, pixel/edge features, palette, SHA-256 and perceptual fingerprints, previews and duplicate comparison. |
| `brandqa/regions.py` | OCR engine selection, text reading, region IDs/polygons, crop and annotation, word/phrase matching and measurable layout. |
| `brandqa/contrast.py`, `color_evidence.py` | Local foreground/background contrast estimation and text-color evidence consistency guard. |
| `brandqa/pdf_creative.py` | Render original PDF page, use embedded/selectable text with font names, sizes and positioning. |
| `brandqa/pdf_guidelines.py` | Extract guideline text/rule candidates and page evidence locally, normalize colors and combine wrapped rules. |
| `brandqa/logo_evidence.py` | Local logo-template matching, inferred box, foreground palette and nearby clearance evidence. |
| `brandqa/design_principles.py`, `brandqa/design_knowledge.json` | Curated design principle catalog v2, source references, bounded category-scoped retrieval, local semantic and lexical ranking, principle ID/reference validation. |
| `brandqa/azure.py` | Azure client, typed visual/semantic model schemas, prompt assembly, evidence reference checks, design understanding, conclusion and set comparison. |
| `brandqa/verification.py` | Distinct structured claim review, support verdict mapping and uncertainty handling. |
| `brandqa/brand.py` | Company/brand profile schemas, rules, local brand evidence and model-based rule assessment, ten-area score. |
| `brandqa/brief.py`, `audience.py` | Campaign context schema and audience assessment based on entered needs, interests and provenance. |
| `brandqa/agent_workflow.py` | Optional extra evidence reviewer and deterministic coordinator; focused text/face checks; baseline and coordinated result. |
| `brandqa/evaluation.py` | Versioned seven-dimensional criteria, coverage and deterministic weighted score. |
| `brandqa/recommendations.py` | Brand-policy review for proposed changes, protected-logo rules, local small-text evidence, continuous PDF title grouping, conditional contrast recommendations, hold/allow decisions and recommendation access. |
| `brandqa/company_lookup.py` | Public Wikipedia company search and editable summary excerpt. |
| `brandqa/historical.py` | Import daily data with original assets, local creative retrieval, eligibility gates, pattern analysis, historical recommendations. |
| `brandqa/trends.py` | Azure web search, public source domain checks, dates and passage verification, research snapshots and creative trend review. |
| `brandqa/competitor.py` | Generic watchlist, directory and web discovery, source identity, reviewed captures, focused OCR, visual review and cross-brand aggregation. |
| `brandqa/monitoring.py` | CSV parsing/validation, daily metrics, aggregation, threshold alerts, replay, creative issue linking and baseline comparison. |
| `brandqa/meta_ads.py` | Read-only authorized Meta Marketing API account verification and paginated daily paid-ad insights. |
| `brandqa/impact.py` | Creative version tracking, experiment registration, deterministic KPI comparison and gated inference, approved learning retrieval. |
| `brandqa/quality.py` | Repeatable labeled claim-review benchmark, quality-run metrics and result storage. |
| `brandqa/store.py` | SQLite data model, per-company access, deduplication, assets, report and experiment persistence. |
| `brandqa/__main__.py` | Basic local command line image-report utility. |

### Frontend

| Path / component | Responsibility |
|---|---|
| `frontend/app/page.tsx` | Company directory or creative workspace depending on brand/report query; upload, analysis, comparison checkbox, saved reports, per-image selection and report views. |
| `company-directory.tsx`, `setup/page.tsx`, `company/` | Workspace selection, company onboarding and company management routes. |
| `overview/page.tsx` | Company-specific overview and workflow entry points. |
| `identity/page.tsx`, `brand.tsx`, `pdf-review.tsx` | Saved identity, rule entry, PDF candidate approval and reference logo. |
| `review-overview.tsx`, `measured-details.tsx` | Visual-first creative summary, evidence and measured details. |
| `evaluation.tsx`, `audience.tsx`, `agents.tsx`, `recommendation.tsx` | Structured report sections and expandable detail. |
| `historical-review.tsx`, `trend-review.tsx`, `market-context.tsx` | Show contextual intelligence and source evidence inside report. |
| `competitors/page.tsx` | Watchlist, account suggestions, reviewed capture editor, creative library and comparison. |
| `trends/page.tsx`, `history/page.tsx` | Trend research and historical data import/selection workflows. |
| `monitoring/page.tsx`, `impact/page.tsx` | Monitoring, Meta import, versioned experiments and learning workflows. |
| `quality/page.tsx` | Repeatable benchmark controls and results. |
| `workspace-shell.tsx`, `workspace.css`, `globals.css` | Shared company navigation, layout, responsive behavior and theme. |

The same report can be reached with `/?report=<id>&image=<index>&view=evaluation` (or `evidence` / `recommendations`). For a new review use `/?brand=<company-id>`. Company feature pages carry `?brand=<company-id>`. Follow existing helpers such as `companyUrl` and `reportViewUrl` so navigation preserves the right entity.

## 3. End-to-end pre-publication algorithm

1. The UI submits multipart `POST /api/analyze` using 1–20 files, maximum 20 MB per file, preview width 100–2000 pixels (360 default), optional context, campaign brief JSON, brand ID, PDF page, historical KPI, trend snapshot ID, impact experiment ID, compare-agents flag, set comparison flag and UUID job ID.
2. The API validates inputs, resolves the selected brand profile, loads the applicable historical/trend/impact context and competitor comparison snapshot. A single process worker handles creative analysis and returns HTTP 429 for another simultaneous main-analysis request. Progress is saved atomically under `data/analysis-progress`; `GET /api/progress/{job_id}` exposes actual stages. An interrupted client does not automatically cancel the shielded work. Existing reports should remain recoverable via report history.
3. For a PDF, render the requested page and extract selectable text/font resources. If usable text exists, construct evidence regions from source coordinates; otherwise OCR the rasterized page.
4. Decode and normalize the image, handle orientation and transparency (composite against white), compute file/image dimensions, pixel features, palette, exact hash and perceptual fingerprint. Measure relative text sizes at declared preview width, coverage and layout when evidence exists. OCR region IDs are stable within a report, for example T1. A measured logo candidate uses L1.
5. Detect text locally using Tesseract when installed, with PaddleOCR as fallback. Keep coordinates in image space, store recognized strings and confidence, and produce a marked preview and selected crops. The local engine is serialized where shared. Low-confidence or missing OCR yields limited evidence rather than hallucinated text.
6. Compute regional contrast using estimated foreground and background pixels when defensible. Complex or textured areas can return unavailable. Polygon coverage measures region area; it is not glyph ink coverage. Use source PDF font evidence when available, and never infer exact raster font family from box dimensions.
7. If an approved logo reference exists, run local template localization and derive box, similarity, palette and nearby clearance evidence. The candidate is inspected for relevance; a template match cannot establish all logo rules or authenticate the artwork.
8. Run local historical similarity and eligibility checks. Select matching research snapshots and approved impact lessons. Pass a bounded competitor-pattern summary to the interpretation model when captured records exist. These patterns cannot override own-brand rules or substitute for current-image evidence.
9. Run general creative, brand and audience specialist review concurrently (bounded to three threads per image), using the shared prepared image and evidence. Each specialist has typed output. The general review receives the image, annotated version, preview, OCR, measured properties, selected crops and a bounded retrieved catalog of design principles. It requests rubric-aligned directional findings, design breakdown, messaging, visual techniques and attention hypotheses. The lookup uses the campaign context and measurable cues such as small text, source typography, alignment and local contrast availability.
10. Validate evidence and principle references. Separately review visual claims where implemented. Compare local estimated text/color/presence evidence against relevant explicit claims. Mark unresolved or conflicting findings for review.
11. Audit proposed revisions against saved brand rules. Revisions conflicting with protected logo artwork or policy are held. The optional evidence-agent workflow reviews brand/audience drafts and preserves the original baseline alongside the coordinated result; uncertain or missing specialist verification lowers confidence.
12. Build per-creative evaluation and conclusion from qualifying findings and brand checks. If Azure is unavailable, retain local measurements and available deterministic assessments. Additional context dimensions are only assessed where relevant evidence is available.
13. If set comparison was selected, calculate exact and near-duplicate candidates and semantic similarities/differences based on saved image IDs. Exact-duplicate sets can use a deterministic comparison shortcut. Larger semantic sets are reviewed in batches of up to eight, with the first image as a shared reference. No comparison requested means independent per-image insights only.
14. Save a report snapshot and original uploaded files in SQLite. The report stores schema version, company-and-rule snapshot, campaign brief, optional context references, per-image regions, local measurements, model findings and errors, evaluation, recommendations and set comparison. Reopening older reports must handle missing new fields without altering original evidence.

## 4. Evidence and scoring contracts

### Interpretation and evidence

General design principle categories are typography, hierarchy, contrast, composition and creative concept. A library entry defines the mechanism, observable cues, review question, practical guidance, a validation approach, caution and an explanatory source. Expanded entries also include examples, retrieval keywords and source-check dates. Validate both principle ID/category and current retrieval-set membership, as well as all cited current-image IDs. General design references explain possible mechanisms; creative-specific observations still require their own image evidence.

Separate the image itself, attached/source caption and user-provided campaign context. A caption CTA does not make it visible in the image. Visual focus is a prominence hypothesis; there is no eye tracker currently implemented.

General claims use statuses such as strength, needs attention and uncertain with reference status and support review. Supported findings are those meeting required reference and verification gates. Exact text claims should cite confidently recognized matching OCR. Contradictions remain explicit. Do not silently upgrade model uncertainty or replace unknown measurements with zero.

### Brand compliance

The ten areas use pass, fail, needs review and unconfigured/unavailable outcomes. Assess each against approved rules and evidence rather than an arbitrary LLM score. One pass contributes one point and one fail zero; unresolved/unconfigured areas are unscored. Show a full score out of ten only with appropriate coverage. A specific rule may have multiple guideline sources.

Important conservative controls include:

- Required wording or CTA absence needs review when OCR is insufficient. An AI pass for prohibited wording is held because local text extraction cannot establish complete absence.
- An uppercase typography pass needs a relevant uppercase OCR word, not merely a capitalized initial. Embedded PDF font evidence can support explicit family mismatch.
- Logo evaluation should use the approved reference; weak/partial match or missing reference requires review.
- Labeled PDF RGB values are transformed locally to hex; measured whole-image colors cannot establish object-specific usage. Explicit local color conflicts affect recommendation eligibility.
- A focused face-presence check can hold positive rules if an image shows only a silhouette or the model evidence is absent. The optional evidence reviewer never upgrades a baseline assessment.

### Weighted creative evaluation

The seven dimensions and weights in [project context](01-PROJECT-CONTEXT.md) are encoded in `evaluation.py` (rubric version 1). Each dimension divides its weight equally across applicable criteria.

An assessed pass earns 1, fail 0, partial or conflicting evidence 0.5. Unknown criteria carry no assessed weight. A directional model finding needs supported verification and resolvable evidence. Provisional score = earned weight / assessed weight × 100. Report assessed weight, criteria and missing inputs. A final score requires all applicable evidence. Critical logo/mandatory/prohibited wording failures override favorable numeric results. Trend alignment does not force use of every optional trend; historical real-data scoring requires a comparable real pattern.

### Recommendations

The actionable result exposes the issue, proposed change, rationale, referenced evidence, validation method and uncertainty. Hold recommendations with brand-policy conflicts or unavailable review. Strong historical or impact learning can support a proposed test, but the new creative needs its own evidence. Legacy stored reports can be reviewed against their saved brand snapshot without modifying the old model result.

**Current engine (December 23, 2026):**

- `Finding.principle_ids` lets the model cite applicable retrieved knowledge. The application resolves valid selected and category-appropriate IDs to `design_sources`; unsupported IDs are recorded without source attribution.
- `preview_readability_finding` uses high-confidence small OCR/source-text regions, excluding a detected logo overlap. It reports the smallest measured text boxes with specific region IDs and conditional reflow/size guidance. Preview geometry is a review signal and requires checking the intended placement.
- `continuous_pdf_title` recognizes the narrow case of a multi-page PDF cover with 2–6 consistently aligned, sized and styled source-text lines beginning with a headline and continuing in lowercase. `review_title_hierarchy` downgrades unsupported separate-heading or uniform-scale defect claims when the cited regions belong to this group. This guard corrected an IBM live-test false positive.
- `qualify_contrast_recommendation` retains the original model proposal for audit and makes text backing or repositioning conditional when cited local contrast estimates are unavailable. It asks for targeted inspection and approved treatment before applying a visual change.
- `build_conclusion` prioritizes deterministic brand typography corrections, evidence-backed measured review actions, then localized research-linked proposals. It deduplicates repeated actions, including overlapping typography and local readability advice, and displays a maximum of five actions.
- If a reliably measured concern needs brand approval, `review_steps` exposes the exact evidence and a verification action in **Verify before revising**. It does not present a held design modification as approved.
- The recommendation UI renders source links, research guidance and clickable OCR/image evidence. The Creative understanding design section includes a collapsible **Research used** snapshot. Older v2 design reports missing the new review-action presentation may derive it when reopened; their stored observations remain unchanged.

### Research-backed design knowledge retrieval

The v2 catalog contains 22 principles in the existing five categories. Its first ten IDs remain stable for legacy reports. The twelve added JSON entries cover consistent text roles, display-size readability, competing focal points, Gestalt grouping, palette roles, text over imagery, alignment, closure, product focus and action/message consistency. Public references were curated from sources including Nielsen Norman Group, W3C, Adobe, Google Ads and D&AD. The source URLs explain general design guidance. There is no automated Tavily or Firecrawl ingestion service for the catalog yet.

`prompt_library(context, measurements)` performs area-scoped retrieval. `_lexical_index` caches local term frequencies and inverse-frequency weights. When a compatible local model is available, `_semantic_index` loads MiniLM on CPU, embeds the catalog with normalized vectors and inserts those vectors into an in-process Chroma collection. `retrieve_principles` ranks relevant entries by semantic and lexical relevance. The method uses three entries in each of the first four areas and four in creative concept, with general anchor principles retained. The model receives 16 bounded entries from the 22-entry library rather than the entire knowledge base. No external inference call is needed for retrieval; embedding files must be acquired during explicit setup. Without optional dependencies or local weights, lexical ranking remains usable. `BRANDQA_DESIGN_RETRIEVAL=lexical` forces that mode; `BRANDQA_DESIGN_EMBEDDING_MODEL` can select a different installed model. See `requirements-design.txt` and [README.md](../README.md).

The report retains `analysis.design_knowledge` with version, method, catalog size, retrieved IDs and source entries. The model sees and cites those IDs; `enrich_breakdown(..., allowed_ids=...)` validates that selected principles are present and applicable to the design area. Design and recommendation citations remain separate from proof of actual campaign outcomes, user attention and intent.

## 5. Context engines in detail

### Brand documents and company profile

Company lookup uses the fixed Wikipedia public search/summary API and returns editable source-linked excerpt candidates. Brand guideline extraction processes PDFs locally, with a 10 MB, 100-page and 200,000 extracted-character limit. It extracts selectable text, page numbers, wrapped rule sentences, labeled RGB rows and font specimen cues. Store the original PDF by content digest. Approve/edit grouped rules individually and retain page-level lineage. Scanned PDFs, complex reading order, spatially laid-out charts and image-based rules remain limitations. Editing an entire area can remove that area's individual rule-source links.

Audience review uses the brief's intended audience, needs, interests and cited source. The system does not currently purchase or independently verify demographic datasets. Missing inputs prevent evidence-scored audience alignment.

### Historical campaign retrieval

Historical assets and matching CSV rows are scoped per company. Similarity is calculated locally with perceptual hashes, pixel thumbnails and confident OCR-word overlap. It can find visual matches independent of performance comparability.

Performance cohorts must match campaign objective, audience, channel, selected KPI, currency and sample/real status. Minimum gates are 1,000 impressions for CTR/ROAS, 30 clicks for CPC/conversion rate and five conversions for CPA. Exclude exact duplicate assets and current asset from pattern calculations. Compare medians only with at least two eligible creatives in each feature group and a minimum 20% relative gap. Findings are observational. Retrieve original asset and metric evidence, propose a controlled test and brand-review the change. Sample observations remain separate from real scoring.

### Trend intelligence

Use Azure Responses Web Search tool with approved public domains. Accept source URLs from actual tool actions or citations. Verify readable HTML content and publication dates against a rolling 12-month freshness window. Extract exact bounded passages, assign stable source and passage IDs, and validate the model's selection and references. Keep rejected/unknown source reasons.

Research is scoped by campaign objective, audience, channel, market and optional focus, saved for up to 30 days and used only in matching context. A source revalidation route retries verification without rediscovering sources. Relevant thematic alignment and named product capability claims need distinct treatment. Unsupported technical benefit claims require a source/product specification.

### Competitor intelligence — latest implementation

1. Create a competitor with name and a two-letter market. Facebook/Instagram handles and Meta Page ID are optional.
2. For missing accounts, `directory_accounts` queries Wikidata for a matching organization entity. Normalize company names and legal suffixes, screen result descriptions and avoid ambiguous matches. Retrieve the entity's P2013 (Facebook username) and P2003 (Instagram username) claims, ignore deprecated/ended records, validate profile URL shape and attach the directory record as provenance. These are suggestions until reviewed.
3. Search Azure Web Search for each platform independently. Supply approved handles or unconfirmed directory hints, accept actual direct citations and search-action sources. Named authors outside approved handles are excluded. For name-only results, apply conservative name/handle/title checks so sources mentioning the brand do not become its accounts. When no account lead exists, do a focused profile search. Opaque Instagram post URLs require independent author verification.
4. Display source-linked account leads and post candidates. The UI starts discovery automatically after a new active **Save & find accounts** submission. The user confirms official accounts, or manually provides the source advertiser with explicit confirmation.
5. For paid ads open the public Meta Ad Library with market and brand or known page ID. Capture an individually inspected record using its ad/post URL, advertiser profile, visible caption/headline/CTA, platform, date/status, optional public engagement and optional image. Validate public identity, approved author, supported platform and inspected-source confirmation. Exact repeated captures are deduplicated. Public searches do not count as saved creative captures.
6. Uploaded images trigger automatic competitor visual analysis. Local OCR uses confidence-filtered initial text and overlapping bands with inverted luminance or bright-text masks when required. Exact quoted image text needs cited matching OCR; caption copy is separate. Save the image, observations and verification. Analysis failure preserves the reviewed capture for retry.
7. Aggregate distinct reviewed records by brand and market, copy signals, CTA/format distribution and supported design principles. Shared patterns are scoped to comparable markets. Include source links. Use those observed patterns only as contextual inspiration in the company's subsequent creative report.

This approach is generic. Directory coverage and indexed posts vary, especially for small companies and login-restricted platforms. Manual capture remains essential when discovery is unavailable. Meta Ad Library API permission was unavailable in testing (permission error 10); the application uses the public interface rather than assuming an owned account token can retrieve competitors' private performance.

## 6. Monitoring and impact contracts

All performance CSV inputs use UTF-8 with headers `creative,date,impressions,clicks,conversions,spend,revenue`. Dates are ISO YYYY-MM-DD, counts are nonnegative whole numbers, and money values are nonnegative finite decimals. One creative/day is unique in the generic CSV; duplicate conflicts are rejected rather than silently double-counted. CSV parser caps at 20,000 rows. Explicit zero is a measured number.

| Metric | Calculation on aggregated rows |
|---|---|
| CTR | clicks / impressions × 100 |
| CPC | spend / clicks |
| Conversion rate | conversions / clicks × 100 |
| CPA | spend / conversions |
| ROAS | revenue / spend |

An unavailable denominator returns unavailable. Minimum exposure requirements and configured target deviation determine whether an alert fires. Match monitoring rows explicitly to saved company reports and use observed report issues, relevant baseline comparisons, alternative campaign-factor hypotheses and validation steps. Daily append supports identical-row retries and rejects conflicting duplicates atomically. Replay through a selected date displays cumulative and daily results.

Meta own-account connector uses an authorized account ID and ads_read token to verify the account and currency, request 7- or 30-day paginated ad snapshots by date/publisher platform, and import the supported metrics. Exact purchase actions are needed for purchases/revenue; missing metrics stay unknown. Token is request-only and not persisted. There is no automatic competitor metric retrieval or automatic scheduled refresh.

Impact registration links immutable original and revised report versions, the implemented recommendation, measured feature change, campaign context, primary KPI and experiment conditions. The CSV labels are control and variant. A/B arms require all registered days; before/after periods must be chronological and disjoint.

When declared independent randomized comparable conditions, sample and event-count gates are met, CTR and conversion rate can receive two-sided proportion z-tests and 95% absolute-difference intervals, for the registered primary KPI only. Cost/revenue ratios remain descriptive due to missing individual-level variance. Directional results require statistical and minimum practical relative change gates. User-declared assumptions and actual test execution cannot be proven from aggregate CSV.

Finalized results are immutable with idempotent identical retry. A human may approve a lesson only after reviewing directional controlled results and measurable isolated feature change. Approval can be withdrawn. Future context-matched creative reviews retrieve approved company lessons and propose new brand-compatible tests. Simulated lessons need explicit selection and remain outside real-data scoring.

## 7. SQLite and lineage

Database path `data/reports.sqlite3` (constant `DEFAULT_DB` in store.py). Local storage is created on startup as needed. Tables:

| Table | Stored material |
|---|---|
| reports, assets | JSON report snapshot and original files as BLOBs by report UUID and position. |
| brand_profiles | Company information, rules, approved reference and rule-source metadata. |
| guideline_documents | Original PDF bytes and file name keyed by SHA-256. |
| monitoring_datasets | Daily rows and configuration linked through stored company configuration. |
| historical_campaigns, historical_assets | Company-scoped campaign metadata, import digest, extracted features and original bytes. |
| trend_research | Company-scoped scoped research snapshot and dated source evidence. |
| impact_experiments | Company-scoped registered versions, experiment digest/results/review. |
| competitors, competitor_discoveries, competitor_creatives | Company watchlist, cited discovery batches, reviewed record/asset and analysis. |

Key lineage is company ID → report/competitor/historical/trend/impact context → image evidence → finding/criterion → recommendation → revised report → experiment → approved lesson → future report. Use store methods rather than direct cross-company SQL. SQLite foreign keys are enabled; several company boundaries are enforced through queries and JSON payloads. UUIDs and content digests provide identity and deduplication. The current workspace selector is local organization, not a production security/login boundary.

## 8. HTTP API map

All routes are in `brandqa/api.py`. Use OpenAPI at `http://127.0.0.1:8000/docs` for exact current request bodies. The following groups are useful for navigation.

| Area | Routes |
|---|---|
| Health / progress | GET /api/health, GET /api/progress/{job_id} |
| Creative | POST /api/analyze; GET /api/reports?brand_id=…; GET /api/reports/{report_id}; image and original-source subroutes /images/{index} and /source/{index} |
| Companies | GET/POST /api/brands; GET/PUT /api/brands/{brand_id}; GET /api/company/search and /api/company/search/{page_id} |
| Guidelines | POST /api/brands/extract-pdf; GET /api/brands/guidelines/{digest} |
| Competitors | GET/POST /api/brands/{brand_id}/competitors; /comparison; GET/PUT /{competitor_id}; POST /{competitor_id}/discover; POST /{competitor_id}/captures; POST /{competitor_id}/captures/{record_id}/analyze; GET corresponding /image |
| Trend | GET /api/brands/{brand_id}/trends; POST /research and /{research_id}/revalidate |
| History | GET /api/brands/{brand_id}/history; POST /import; GET /{campaign_id}/creative/{creative_id} |
| Monitoring | GET /api/monitoring; POST /api/monitoring/import; GET /api/monitoring/creatives; POST /api/monitoring/meta; GET/PUT /api/monitoring/{dataset_id}; POST /api/monitoring/{dataset_id}/append |
| Impact | GET/POST /api/brands/{brand_id}/impact; GET /version and /{experiment_id}; POST /{experiment_id}/results; PUT /{experiment_id}/review |
| Quality | GET /api/quality/runs, /local-benchmark, /runs/{run_id}; POST /api/quality/run |

The frontend defaults to direct API requests to localhost:8000. `NEXT_PUBLIC_API_URL` can override this; Next.js also defines an API rewrite using `BRANDQA_API_URL`. FastAPI CORS currently permits localhost:3000 and 127.0.0.1:3000. Change the deployment configuration coherently if ports/origins change.

## 9. Planned architectural extensions — not implemented yet

### Website and landing-page audit

- Add a company-scoped audit record, URL input, retrieval status and evidence snapshots. Reuse the company profile and brand guidelines instead of introducing another identity flow.
- Use Playwright to capture desktop and mobile screenshots and inspect the rendered page structure. Use Firecrawl or a permitted existing extraction tool for page text and metadata when it adds needed value. Use local Lighthouse or PageSpeed Insights for standard performance, accessibility and technical SEO checks; confirm current dependencies and API access before choosing. The backend should validate URLs, restrict access to appropriate public/authorized targets, cap time and resource use, and record inaccessible content explicitly.
- Keep deterministic browser and audit measurements separate from GPT-4.1's interpretation of layout, hierarchy, brand fit and messaging. Retrieve relevant design principles from the existing local knowledge base. Every major issue should reference the captured screenshot, page element, text excerpt or audit metric and include a concrete change and verification.
- Persist the timestamp, requested/final URL, desktop/mobile view sizes, source text, screenshots, measurements, page status, rule snapshot and findings. New website endpoints and tables must be scoped to the selected company. Do not make this feature depend on the success of a live AI call when deterministic evidence exists.
- For advertisement-to-page comparison, select a saved creative/report and an audited destination. Match its explicit product name, promise, offer, CTA and approved brand requirements against the page evidence. Separate genuine mismatches from missing or uncertain content. Allow the user to review and test changes; do not infer conversion improvement from observed consistency.

### Continuous trend and competitor monitoring

- Existing company-scoped trend and competitor snapshots can be reused. Add configurable schedule settings and timestamped refresh jobs, using a lightweight scheduler such as APScheduler if justified. Enforce per-company scope, bounded concurrency, retry/backoff, and idempotency.
- Evaluate ChangeDetection.io for public competitor website changes and existing Azure Web Search or an authorized alternative for relevant campaign, launch and trend discovery. Use Playwright or Firecrawl only where necessary and permitted. Maintain known public sources, query context, retrieval timestamps, previous/current snapshots, content hashes and change evidence.
- Compare actual content changes, suppress irrelevant or duplicate differences and preserve the original source evidence. Produce a short briefing containing the observed change, business relevance, possible opportunities and practical verification. Do not fabricate competitor private metrics or bypass authentication restrictions.
- Keep a manual refresh option, display last successful refresh and errors, and let the user choose refresh frequency. Automatic scheduling and website monitoring are extensions that have yet to be built.

### Quality and scope

The two most recent features are operational but still need repeatable labeled evaluations across more assets. The RTS final live review returned fewer supported AI claims than an earlier run, so coverage and score differences must be interpreted carefully. Prioritize reliable evidence, practical improvement, clear UI and measured performance over migration to additional frameworks or decorative functionality. Keep the existing monitoring and impact workflows connected.

## 10. Maintenance principles

Use actual module symbols and schemas rather than inventing new contracts. Keep local computations reusable, source checks strict, review uncertainty explicit, and UI flows simple. Protect credentials, original creative files and performance data. New model calls add time and cost, so favor local measurement or a focused batched review. Existing report snapshots should preserve historical evidence. Validate error handling and idempotency through relevant API and UI entry points before declaring completion.
