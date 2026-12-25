# Intelligent Creative QA

The image analyzer processes one or more creatives. It measures text regions and image properties, generates crops and previews, and can request structured assessments and comparisons from Azure OpenAI. Reviews use local Tesseract or PaddleOCR by default. Set `AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT` and `AZURE_DOCUMENT_INTELLIGENCE_KEY` to send raster creative images to Azure Document Intelligence Read for OCR, with local OCR as a fallback. Reviews keep selectable PDF text when available. The report labels the text source and highlights detected lines on the image. Reports and originals are stored locally in SQLite.

New reports include a **Design breakdown** for typography, hierarchy, contrast, composition, and creative concept. A versioned, curated [design-principles library](brandqa/design_principles.py) supplies definitions, questions, cautions and links to general design sources. The model selects applicable principles; the application checks principle IDs and image-evidence references. Click an OCR region ID in the report to highlight it. These checks do not establish that an interpretation is supported, and sources about general principles do not establish designer intent or measured viewer attention. Existing reports remain unchanged; analyze the creative again to generate a breakdown.

The optional **Campaign brief** captures the objective, audience, channel, key message, and desired action. The supplied brief and any missing fields are saved with each new report and passed to Azure as user-provided context; the model can discuss visible campaign alignment in its findings. Missing details stay unknown. This is not a validated audience assessment or a brand-guideline compliance check. Opening an older report without a brief remains supported.

**Brand guidelines** lets you save reusable manual rules across ten areas: logo, colors, typography, tone, required and prohibited wording, imagery, composition, CTA, and another rule. Select a brand before analysis to see a Brand consistency tab for each creative. The profile is snapshotted in the report. The model reviews configured rules against the image and OCR; each evidence-linked pass earns one point and a fail zero. A score out of ten is shown only if all ten areas are assessed. Unconfigured, uncertain, missing-reference, or unavailable checks remain unscored. These are AI judgments, not proof of compliance; review each finding and its evidence manually.

You can upload a PDF in the brand editor to extract selectable text locally. The application extracts labeled RGB color rows, converts RGB values into hex, retains labeled font specimens, and combines wrapped rule sentences while removing repeated running headers. Each candidate retains its page and, where available, the original excerpt. Review and edit each candidate against its original page before approving it. Multiple approved rules can be added to each area, with separate source metadata. The uploaded PDF is stored locally in SQLite so source pages can be reopened. Editing an entire area field removes that area's individual source links. Scanned or image-only guidelines are unsupported and pages without selectable text are flagged; complex tables and diagrams may be missed. PDFs are limited to 10 MB, 100 pages and 200,000 extracted characters. PDF text is not sent to Azure during extraction; applied rules are sent during creative analysis.

Creative uploads accept PNG, JPEG, WebP and original PDF files (up to 20 MB each). For a PDF, choose the page to analyze; the default is page 1. The app renders that page and uses its visible selectable text, font resource names, point sizes and text coordinates. PDF pages without usable selectable text fall back to OCR. The original PDF is saved with the report and the page image can be reopened with the original source. Exact font identity for raster or outlined lettering requires additional evidence. An explicit font-family mismatch can be reported locally, alongside the measured logo reference match and nearby visible clearance. The full logo rule may still require review of approved variants and other conditions.

The campaign brief also accepts audience needs, interests and the source of those insights. When an audience and at least one need or interest are supplied, the Audience tab provides hypotheses linked to the supplied fields and image evidence, plus suggested validation. Azure receives the entered audience context and image. Missing audience inputs remain unknown; no external audience research or behavioral validation is implied. A valid reference confirms an ID exists, not that the interpretation is supported.

Enable **Compare evidence-agent workflow** to run an additional evidence reviewer over the existing brand and audience specialist drafts. The Agent comparison tab preserves the current pipeline's original findings and shows the evidence agent's reasons alongside a coordinated result. The deterministic coordinator never upgrades a finding; missing, uncertain or contradictory reviews lower confidence and remove affected brand points. The three roles currently use the same Azure deployment, so their agreement is not independent proof. The reviewer uses an additional call, plus a focused face check with overlapping crops for positive face-presence rules; both add time and cost. A silhouette, unavailable review or image filtered by Azure is marked for human review instead of automatically passing. General design analysis remains outside this comparison.

The legacy `python tests/run_agent_workflow_benchmark.py` tests the general reviewer on hand-labeled, deliberately seeded cases; use the Quality page to include focused checks and repeated runs. The rules and audience inputs are synthetic and results are not brand performance claims. The benchmark measures error flagging and unnecessary flags on a small controlled set, not general production accuracy; keep prior results when comparing runs because model judgments vary.

The **Quality** page at `/quality` runs the expanded five-image labeled set one to three times and stores each run in `data/quality-runs`. It reports claims labeled incorrect or uncertain that were flagged or missed, supported claims unnecessarily flagged, and unavailable reviews separately. The sample images and prior OCR in `data/brand-samples` must be present, and each run sends the samples to Azure. The set contains seeded, human-labeled examples; it is not a production accuracy estimate. Brand, audience and general image reviews run concurrently after serialized OCR, and the workspace shows actual backend stage updates. A focused exact-phrase check uses confident OCR when a required-wording rule contains one quoted phrase; unmatched or unavailable OCR requires review, not a failed rule.

For prohibited-wording checks, an AI pass is held for manual review: OCR cannot prove a word is absent. Failures for missing required wording or a CTA are likewise held for review. Uppercase typography passes require a cited OCR region with an uppercase word; a capitalized initial does not qualify. These safeguards are conservative, and OCR evidence and the rest of each rule still need human review. Earlier saved reports retain their original assessments.

New analyses attempt a conservative light/dark text-color estimate within high-confidence OCR boxes. Explicit white/black text claims are checked only when linked to a unique region. Conflicts and unavailable estimates require human review; OCR regions can contain graphics or antialiasing, so the estimate is not proof of text color or accessibility compliance. The recommendations summary includes the issue, change, reason, validation method and evidence references, and excludes findings with unresolved color conflicts. Suggestions follow model order, not measured impact order. Older reports retain their original fields.

The **Evaluation** tab calculates a deterministic weighted score from the seven original project dimensions (brand 20%, messaging 15%, audience 20%, trends 10%, creative effectiveness 15%, historical learning 10%, campaign alignment 10%). New multimodal analyses request specific rubric categories with directional findings and separately reviewed visual evidence. A pass earns 1, a fail 0, and a partial or conflicting assessment 0.5. Each applicable criterion has an equal share of its dimension weight. Unknown criteria remain unassessed. The provisional score normalizes earned points by assessed weight, while a final score requires complete applicable criteria. Critical logo and mandatory/prohibited wording failures require review regardless of numeric score. Historical scores require comparable real performance patterns. Related verified trends receive partial credit. The assessment measures evidence-linked rubric alignment, and creative judgments still require review. Existing reports derive scores from their saved evidence where the rubric supports it; reanalyze to assess the newly specified criteria.

## Run the image analyzer

### Automatic trend refresh

Open **Context intelligence → Trends**. Once a search has saved verified signals, select **Turn on daily refresh** on that snapshot. Each company can monitor one research scope. BrandQA checks for due work every minute while the backend runs and resumes overdue work on restart. Use **Refresh now** to run the same scope on demand. New verified sources are marked in the resulting snapshot. A failed or inconclusive refresh retains the last successful snapshot and retries at the next daily check.

Search uses the configured Azure Web Search by default. To use Tavily for new searches, add `TAVILY_API_KEY` to the backend's local `.env` and restart the API. BrandQA uses basic Tavily searches and its existing source verification and Azure GPT-4.1 extraction. Azure usage still applies to extraction.

### Landing page audit

Set `FIRECRAWL_API_KEY` in the backend's local `.env` and restart the API. Open **Context intelligence → Landing page audit**, enter a public URL, and optionally select a saved creative and image. Firecrawl captures desktop and mobile page text and screenshots. GPT-4.1 reviews messaging, layout, calls to action and brand fit. The comparison checks product, offer, message and CTA against quoted page text and saved creative regions. The company workspace saves the captures, evidence and review. A failed model response leaves the captured evidence available.

Select **Run PageSpeed** on a saved audit to measure mobile and desktop performance, accessibility, best practices, and SEO with Google's Lighthouse lab test. The scores and available lab metrics are saved with the audit. Set `PAGESPEED_API_KEY` in the local backend `.env` to use your Google Cloud project's PageSpeed Insights quota. Enable the PageSpeed Insights API in that project and restart the backend after setting the key.

### Research-backed design retrieval

The design catalog (version 2) adds curated source-backed implementation guidance to the existing five design areas. The analysis retrieves a bounded set of relevant principles using the campaign context and local measurements; the report saves the selected source IDs and source content. Invalid or unretrieved IDs are rejected. Recommendations expose applicable source links, supporting evidence and validation steps, with brand-rule corrections and measured review actions prioritized.

Local lexical retrieval works with the standard dependencies. For optional CPU semantic retrieval, install the additional dependencies and cache the public embedding model once:

```powershell
uv pip install --python .venv\Scripts\python.exe -r requirements-design.txt
.\.venv\Scripts\python.exe -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('sentence-transformers/all-MiniLM-L6-v2', device='cpu').save('data/design-embedding-model')"
```

When the local model is available, Sentence Transformers creates embeddings and Chroma ranks them alongside local lexical retrieval. No embedding download occurs during analysis. Set `BRANDQA_DESIGN_RETRIEVAL=lexical` to run the lexical path explicitly, or `BRANDQA_DESIGN_EMBEDDING_MODEL` to point to another installed model. The report records the retrieval method. The catalog is in `brandqa/design_principles.py` and `brandqa/design_knowledge.json`.

### Next.js workspace

Start the Python analysis API from the project directory:

```powershell
.\.venv\Scripts\python.exe -m uvicorn brandqa.api:app --host 127.0.0.1 --port 8000
```

In a second terminal, start the interface:

```powershell
cd frontend
npm install
npm run dev -- --hostname 127.0.0.1 --port 3000
```

Open http://127.0.0.1:3000. The browser connects to the local API on port 8000. Keep both services running. The homepage lists local company workspaces and their separate report histories. The interface uploads images and optional context to the API, which sends them to your configured Azure deployment and saves reports locally. Set `NEXT_PUBLIC_API_URL` before building the frontend if the API is hosted elsewhere.

### Company setup

Open `/setup` to add a company description, website, industry, products, intended audience and optional brand rules. Users can optionally search public Wikipedia article titles and choose a short source-linked excerpt as an editable starting point. Search sends the entered company name to Wikipedia. The user reviews the details before saving; search results may be missing, ambiguous or outdated, and are not official brand guidelines. Selectable-text PDF guidelines can be read locally, with individual candidate rules reviewed and approved. The original PDF is stored locally for page-level reference. The saved profile is selected in the creative workspace; company context and applied rules are sent to Azure when a creative is analyzed. Audience needs or interests must still be supplied separately for an audience review.

### Campaign monitoring

Open **Monitoring** inside a company workspace and upload a UTF-8 CSV with headers `creative,date,impressions,clicks,conversions,spend,revenue`. Use one campaign and currency per file, one row per creative per day, ISO dates, nonnegative values, and explicit zeroes. Mark simulated data before importing. A synthetic [example CSV](frontend/public/campaign-sample.csv) is available in the dashboard. Imported datasets are saved per company. Select saved report images explicitly. Use **Add daily data** for further records. Repeated identical rows are ignored and conflicting duplicate rows are rejected atomically. The timeline replays cumulative campaign results through a selected date and displays daily KPI values. Specify KPI targets, allowable deviation and minimum exposure, and optionally select an earlier company history campaign with matching objective, audience, placement, currency and sample status. An alert lists possible creative checks, supported issues from the linked creative report, other campaign factors and a validation method. The historical comparison and creative diagnoses are observational.

### Meta Ads import

In **Monitoring**, use **Connect Meta Ads** with an authorized ad account ID and a user token containing `ads_read`. The read-only connector retrieves a 7- or 30-day snapshot of individual paid ads by date and publisher platform. It verifies the account and currency before reading paginated insights. The token is used for the request and is never saved. Impressions, clicks and spend are imported, while purchase counts and values are populated only when the exact purchase action is present. Unavailable metrics remain unknown. An account with no records shows a successful account verification with zero rows. Each fetch containing data creates a campaign snapshot in the selected workspace for creative matching and alerts. Refresh by requesting another snapshot.

### Competitor intelligence

Open **Competitors** inside a company workspace. Add each competitor name, two-letter search market and approved Facebook and Instagram handles. An optional Meta Page ID scopes the public Ad Library link to the actual advertiser. The watchlist supports editing and pausing competitors. **Find public posts** uses Azure Web Search separately for Facebook and Instagram and persists the source citations and search queries. Only individual public post/reel links enter the candidate list. Facebook links with unapproved advertiser handles are excluded, and opaque Instagram post links require independent author verification. Search candidates are never automatically counted as inspected creatives.

Open an original public Ad Library or social post and use **Capture ad or post** to record its source URL, exact advertiser profile, visible copy, date, observed platforms, CTA and optional creative preview. The app validates the source and advertiser against approved handles, deduplicates identical captures and keeps the selected visual variant alongside its source. Public organic engagement counts are optional and unavailable values remain unknown. Click **Analyze creative** to measure the selected asset and run the existing Azure visual and design-principle pipeline. A focused OCR fallback inspects overlapping image bands when standard text detection lacks confident regions. Exact quoted text claims require matching high-confidence cited OCR regions. Creative design observations are reviewed separately from the accompanying post caption. The **Compare brands** view aggregates distinct public records, observed copy signals, CTA choices, image formats and supported design principles within the selected markets, including source links.

Public Meta Ad Library search is accessible without a competitor's ad account. In the live test, the supplied Marketing API token lacked permission for the Ad Library API. The current watchlist uses public search links and reviewed captures for paid ads, plus Azure web discovery for indexed organic posts. Private campaign results remain available only through the authorized own-brand Monitoring connector. The [Nike and Adidas demonstration](test-materials/competitor-samples/START-HERE.md) contains public examples and repeatable steps.

### Historical campaign intelligence

Open a company workspace and select **Campaign history**. Upload the previous PNG/JPEG/WebP creatives together with a performance CSV using the same headers as monitoring. The `creative` column must identify each uploaded filename. Enter a single campaign audience, objective, channel, currency and primary KPI. Sample data is explicitly labeled and excluded from real-data cohorts. Historical images, parsed daily rows, measured features and metadata are stored per company; identical imports are reused.

From a saved campaign, choose **Review new creative with this context** to prefill the current brief and KPI. The analysis retrieves similar creatives using perceptual hashes, pixel thumbnails and detected-word overlap locally. For performance comparisons it uses only matching objective, audience, channel, KPI, currency and sample-data status, with minimum exposure gates (1,000 impressions for CTR/ROAS, 30 clicks for CPC/conversion rate, five conversions for CPA). Exact duplicate assets and the current asset are excluded from pattern calculations. Patterns compare medians across at least two eligible creatives per feature group with a minimum 20% relative gap; these are small-sample observational associations. Recommendations propose a controlled test and pass through the existing brand-rule review. The report includes original historical image links, the measured KPI values, sample sizes, and the historical evaluation dimension. The configured Azure interpretation receives a bounded summary of the historical evidence alongside the current creative.

Try the fictional [historical sample campaign](test-materials/historical-sample/). Upload assets 01–05 and the CSV, mark it as sample data, and analyze asset 06 using the same campaign context. The test materials include the saved result and setup instructions.

### Trend intelligence

Open a company workspace and select **Trend research**. Enter the current campaign objective, audience, placement, market and optional research focus. Azure OpenAI's Responses API performs Web Search with the configured deployment and approved public source domains. Source URLs are accepted from actual search actions and citations. The backend checks readable public HTML articles, publication metadata and a rolling 12-month freshness window. It generates bounded, exact source passages with stable IDs, then asks the model to select relevant passages for narrow industry, audience, creative guidance or forecast signals. Missing dates, inaccessible sources and invalid passage IDs are recorded separately. Multiple publisher domains are identified explicitly; source relevance and broader trend interpretation remain reviewable.

Research snapshots are saved per company in SQLite and used for up to 30 days. Choose **Review creative with these trends** to prefill the matching campaign brief. New reports use only a current snapshot with matching audience, objective and placement; if several markets match, select the intended research snapshot. The existing creative analysis compares the current image with those source-backed signals. Visual claims receive evidence review, proposed changes receive brand-rule review, and the Trend relevance evaluation dimension is populated when relevant creative evidence is available. Named technical capabilities without visible text evidence are held for product-specification verification. Broader thematic alignment is identified separately. Current trends are opportunities for future revisions; they do not prove causal performance outcomes. Selecting **Retry source verification** rechecks cited source pages from a current snapshot without repeating web discovery.

The dashboard calculates CTR and conversion rate as percentages and ROAS as a multiplier, from summed raw counts and values. Zero denominators show unavailable. Enter optional targets and minimum data thresholds, then save. CTR and ROAS use minimum impressions, CPC and conversion rate use minimum clicks, and CPA uses minimum conversions. A metric with insufficient data or an unavailable denominator does not generate an underperformance alert. Data and targets are descriptive; they do not establish statistical significance or identify the cause of a result. No ad-platform data is fetched automatically, and a CSV containing overlapping campaign periods or multiple currencies cannot be safely combined.

### Impact measurement and learning

Open **Impact** in a company workspace. Analyze and save the original and revised creative in the same company, then register an experiment by selecting both report versions. Select a prior brand-reviewed recommendation when available, describe the implemented change, specify the primary KPI, campaign context, test dates and experimental conditions. Original and revised source assets remain in their immutable report snapshots. The impact workspace compares high-confidence detected words, text scale and contrast locally and preserves the original recommendation and evidence references. A registered test is reused on an identical retry.

Upload a final daily CSV with `creative` labels exactly `control` and `variant` and the existing monitoring headers. Both A/B arms need every registered day. Before-and-after periods must be chronological and disjoint. All five KPIs are computed from aggregated raw counts and values. CTR and conversion rate can receive a two-sided proportion z-test and 95% interval for an absolute rate difference when the declared independent, randomized, comparable conditions, minimum exposure and event-count gates are met. Cost and revenue ratios use descriptive comparisons because these aggregates do not contain per-observation variance. Only the registered primary KPI receives inference. Statistical significance and the declared minimum practical relative change are required for a directional outcome. The test assumptions are supplied by the user and cannot be independently established from a CSV.

Finalized data is immutable and identical retries reuse it. Approve a lesson only after reviewing a directional controlled result, the isolated and confirmed measurable feature change, and the version evidence. Approval can be withdrawn. Matching future creative reviews retrieve approved tests scoped to the same company, audience, goal, channel, applicable KPI and measured feature group. Simulated tests are available only through explicit selection and excluded from real historical scoring. The assistant proposes a fresh test and runs the existing brand-policy guard. The lesson links to both original reports and the saved experiment.

Try the simulated Northstar copy experiment with `06-new-creative.jpg`, `07-revised-creative.jpg`, `08-future-creative.jpg` and `impact-sample.csv` in [historical sample materials](test-materials/historical-sample/START-HERE.md).

### Python environment

Install Python 3.10 or later, then run:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` with your Azure OpenAI resource endpoint (resource root or `/openai/v1` URL), deployed GPT-4.1 deployment name, and API key. The app uses the Azure OpenAI v1 API. Credentials stay in the local `.env` file. Azure analysis transmits the creative, selected crops, detected text, measurements, and entered campaign context to your configured Azure resource. Install Tesseract OCR and its English language data for the faster OCR path. Without Tesseract, the app falls back to PaddleOCR; first use may download model files and can take longer. Install requirements on a supported 64-bit Python installation; PaddleOCR requires a compatible PaddlePaddle runtime.

For a JSON report without the web interface:

```powershell
python -m brandqa path\to\creative.png path\to\another.jpg
```

Run the local tests with `python -m unittest discover -s tests -v`. The SQLite database and original uploaded files are stored together in `data/reports.sqlite3`. This local database contains creative images, campaign context, OCR text and model results; protect it using appropriate filesystem permissions and include it in private backups. The `data/` directory is excluded from Git.

Transparent pixels are composited onto white for analysis. Palette values are approximate, and preview width is an assumption rather than an actual placement measurement. OCR is configured for English. Text coverage measures polygon area, not the exact ink area. Sharpness and edge density are indicators, not quality verdicts. Contrast uses colors estimated from pixels only when the surroundings are sufficiently uniform; complex regions return unavailable. Estimates require human review and are not WCAG compliance results. Model interpretations, numerical statements and evidence relevance also require human review; checking a reference exists does not prove the finding. Comparison uses batches of up to eight images with the first image as a common reference; results from different batches are not an exhaustive pairwise comparison. Near-duplicate candidates use perceptual hash distance, resized pixel difference and aspect ratio thresholds; they are approximate and can miss crops or substantial edits.

To run the complete local integration test with the downloaded OCR models, use:

```powershell
$env:BRANDQA_RUN_OCR_TEST='1'
$env:PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK='True'
python -m unittest discover -s tests -v
```

The integration test uses a mock Azure response. A live Azure check additionally requires valid Azure credentials.

- [Detailed high-level design](docs/HLD.md)
- [Editable Excalidraw board](docs/intelligent-creative-qa-hld.excalidraw)
- [Full-board SVG](docs/intelligent-creative-qa-hld.svg)
- [Full-board PNG](docs/intelligent-creative-qa-hld.png)

## Architecture views

| View | Editable | Preview |
|---|---|---|
| System architecture | [Excalidraw](docs/01-system-architecture.excalidraw) | [SVG](docs/01-system-architecture.svg) |
| Pre-publication QA | [Excalidraw](docs/02-prepublication-qa.excalidraw) | [SVG](docs/02-prepublication-qa.svg) |
| Monitoring, impact and learning | [Excalidraw](docs/03-monitoring-impact-learning.excalidraw) | [SVG](docs/03-monitoring-impact-learning.svg) |
| Logical data model and lineage | [Excalidraw](docs/04-data-model-lineage.excalidraw) | [SVG](docs/04-data-model-lineage.svg) |

Open Excalidraw and use **Open** to load the combined `.excalidraw` board, or drag the file onto its canvas. Each rectangle, text label and connector remains editable. The board contains four views arranged in a 2 × 2 grid.

The official hosted MCP server is registered in Codex as `excalidraw`. Initialization, tool discovery and four `create_view` calls succeeded. The `.mcp.json` files record the requests and `.response.txt` files retain the returned checkpoint references. A running chat may need to be reopened for newly registered tools to appear directly.

Regenerate native diagrams, SVG previews and MCP payloads with `node docs/build-diagrams.mjs`. PNG previews are rasterized from the SVGs using Sharp; diagram generation itself uses only Node built-ins. Regeneration does not call the remote server. The hosted server is used for design work only.

A brand profile can include a user-approved PNG or JPEG logo reference (up to 1 MB). The reference is stored locally with the profile and report, and sent to Azure with the creative for visual comparison. Logo checks without a reference are held for review. Reference-based AI assessments still require human verification and do not prove logo authenticity or pixel-exact compliance.

Brand color review uses local whole-image pixel measurements rather than a model verdict. Hex colors in a rule are compared against sampled pixels with a bounded RGB-distance tolerance. These measurements cannot determine whether the logo or another specific object uses a color, so the rule is marked needs review; image palettes and compression can also affect estimates.

### Brand-aware image review

Local logo template matching identifies a candidate box (L1), similarity and approximate foreground palette. A weak match requires inspection; a high match is not proof of logo approval. Text coverage, box heights at preview size, alignment and regional contrast are measured locally. AI advice is checked against approved brand rules. Protected logo artwork changes are held locally; other proposed changes are compared in one structured policy-review call. Unavailable or conflicting proposals remain visible as held suggestions, not recommended actions. Earlier reports are reviewed against their stored rule snapshot when opened, without a new model call.

The real-collateral benchmark in `test-materials/real-brands/benchmark` contains 27 pages of two published company brochures, a source-linked visually inspected text/logo fixture, and a repeatable local runner. Run `python test-materials/real-brands/benchmark/run-local.py --output test-materials/real-brands/benchmark/local-results.json` to check OCR phrase detection and logo localization. It does not assess audience response, broad visual compliance or independent campaign performance.

Run `python test-materials/ocr-comparison.py --output data/ocr-comparison.json` to compare local OCR with Azure Document Intelligence on five fixed creatives. Set `AZURE_DOCUMENT_INTELLIGENCE_USE_FOUNDRY=1` to reuse a compatible Azure Foundry resource, or pass `--use-foundry` to try it for the comparison only. The runner checks selected visible phrases and numbers against each engine's raw output. It reports Azure failures separately and does not substitute local results for them.

# brandqa
