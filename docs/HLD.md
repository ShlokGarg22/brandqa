# Intelligent Creative QA — High-Level Design

Version 1.0 · 17 December 2026 · Proposed architecture for review

## 1. Design intent

Build a local-first decision-support prototype that connects creative observations to brand, audience, campaign, trend and historical evidence. Every finding must be traceable; every calculated score and metric must be reproducible. A report can recommend revision, but the system does not publish advertisements or generate revised creatives.

The editable Excalidraw files beside this document cover four views. The SVG files provide searchable, zoomable previews. This is a design deliverable; application implementation has not started.

## 2. Architecture decisions

| Decision | Proposed choice | Reason / evolution trigger |
|---|---|---|
| Application structure | Modular Python monolith | One deployment and explicit workflow; modules can be tested separately. |
| Interface | Streamlit, four sections | Campaign Workspace, Creative QA Report, Campaign Monitoring, Impact Analysis. |
| Service boundary | Python application services | UI calls services directly. Add FastAPI only for a second client or independent deployment. |
| State | SQLite with foreign keys and migrations | Fits one-user local prototype; move to PostgreSQL if concurrent writes become material. |
| Files | Private local asset directory | Original uploads immutable, identified by content hash; no base64 blobs in SQLite. |
| Retrieval | Metadata filters + SQLite full-text search | Brand, dates, audience, channel and objective filters before relevance ranking. Add embeddings only if measured retrieval misses justify them. |
| AI | One configurable multimodal provider adapter | OpenAI or Gemini; structured Pydantic outputs, explicit model and prompt versions. |
| Execution | Persisted run state and controlled Python stages | No autonomous agent swarm, queue cluster or complex orchestration required. |
| Monitoring | Validated CSV ingestion and sequential replay | Replay provides an in-flight demonstration without ad-platform access. |
| Deployment | Local workstation; optional single private server later | Authentication, billing, ad publishing and video remain outside prototype scope. |

Excalidraw MCP is a design-time tool, not a runtime dependency of the application.

## 3. Users and interaction boundaries

The marketer creates a brand and campaign, supplies sources and an existing creative, reviews extracted rules, then runs evaluation. The reviewer sees both problems and strengths, can inspect source excerpts, records recommendation decisions and uploads a manually revised version. The analyst imports campaign observations and compares versions.

Campaign launch takes place outside the application. The user records launch date, creative version, channel and attribution settings to connect later performance to the correct version. No automatic creative edits, campaign pauses or budget changes occur.

## 4. Component responsibilities and contracts

| Component | Inputs | Responsibilities | Durable outputs |
|---|---|---|---|
| Ingestion | PNG/JPEG/WebP, text/PDF, audience and brief documents, performance CSV | Validate types and sizes, hash, deduplicate, parse, capture provenance; reject malformed inputs | Asset, SourceVersion, SourceChunk, ImportBatch |
| Context intelligence | Campaign scope + source versions | Extract brand rules and audience insights; flag contradictions, stale evidence and missing context; retrieve relevant chunks and comparable campaigns | BrandRule, ContextSnapshot, EvidenceRef |
| Creative understanding | Immutable creative version | Multimodal OCR and semantic interpretation; Pillow/OpenCV dimensions and color measurements; separate observation from inference | CreativeAnalysis with field-level confidence |
| Rubric evaluator | Analysis + frozen context + rubric version | Produce criterion statuses and cited explanations for all seven dimensions | CandidateFinding |
| Evidence validator | Candidate finding + referenced sources | Resolve references, compare excerpts, check scope and source dates, assess whether evidence supports the conclusion | ValidatedFinding or UnsupportedFinding |
| Scoring and readiness | Validated findings + rubric configuration | Deterministic dimension scores, coverage, severity handling and readiness gate | EvaluationResult |
| Recommendation engine | Validated findings + strengths | Specific proposed changes, evidence, priority, benefit hypothesis and validation plan; run proposals through brand checks | Recommendation, brand-check result |
| Monitoring engine | Incremental performance + targets + baseline | Programmatic aggregates, sample eligibility, thresholds, consecutive-window alerts and deduplication | MetricWindow, Alert |
| Diagnosis | Alert + QA + delivery context | Separate creative hypotheses from tracking, delivery, offer, landing-page and audience causes | Diagnosis with evidence and uncertainty |
| Impact and learning | Version mapping + implemented changes + observations | Before/after or controlled comparisons, uncertainty and confounders; human-reviewed learning promotion | ImpactStudy, Learning |
| Infrastructure adapters | Workflow calls | Provider, database, file storage, retrieval, research, cache, audit | Versioned artifacts and RunStage records |

## 5. Pre-publication workflow

1. Create a campaign with brand, objective, audience, channel, KPI targets and optional evaluation date.
2. Validate and store uploads. Extract text with page/character locators. Scanned PDFs require a separately configured OCR path; otherwise mark them unreadable and request usable text.
3. Extract candidate rules and audience insights. Each rule has its source, effective date, severity and review state. Human confirmation is required before an extracted rule can become a critical blocking rule.
4. Freeze a context snapshot. Scope all retrieval to the brand and permitted source set. Retrieve campaign-compatible history; do not pool unrelated channels or objectives as a baseline.
5. Extract observable creative fields and measure image properties. Keep uncertain OCR, approximate locations and inferred emotional appeal explicitly labelled. Do not claim to identify exact fonts or pixel contrast from a model alone.
6. Evaluate the seven rubric dimensions, producing structured criterion results. Missing history or audience evidence produces unknown criteria, not invented judgments.
7. Validate evidence before scoring. Reference and excerpt checks are deterministic; semantic support checking is an additional fallible check. Unsupported conclusions are excluded from scored findings and remain visible for review.
8. Calculate scores, coverage and readiness. Generate and brand-check recommendations. A proposal with an unresolved brand conflict is withheld or marked for revision.
9. Save an immutable report snapshot with source, asset, model, prompt, rubric and code versions. Revisiting a report must not silently refresh its evidence.

### Run lifecycle and recovery

`queued -> ingesting -> contextualizing -> analyzing -> evaluating -> validating -> recommending -> completed`

Any stage can become `failed` or `needs_input`. Completed reports can be `completed_with_gaps`. Persist stage outputs before progressing. Retry only transient provider errors using a bounded backoff; attempt one schema repair for invalid structured output, then stop the dependent stage. Reuse successful stages only when input hashes and dependent versions still match. Provider failure must never turn into a successful-looking synthetic report.

## 6. Rubric and readiness policy

| Dimension | Weight | Example criteria |
|---|---:|---|
| Brand consistency | 20% | Approved palette, logo usage, required disclaimers, tone |
| Messaging | 15% | Legible headline, clear value proposition, supported claims |
| Audience alignment | 20% | Needs, language, pain points and relevant benefits |
| Trend relevance | 10% | Dated and audience-appropriate format evidence |
| Creative effectiveness | 15% | Hook, hierarchy, CTA visibility and story coherence |
| Historical learning | 10% | Applicable validated lessons from comparable campaigns |
| Campaign alignment | 10% | Objective, channel format, offer and desired action |

Each criterion has `criterion_id`, dimension, weight, applicability rule, expected evidence types, status, severity, confidence, explanation, observation references and source references. Status values: `pass`, `partial`, `fail`, `unknown`, `not_applicable`. Map supported pass/partial/fail to 1/0.5/0; unknown has no score. Applicability requires a recorded reason and cannot be chosen simply because evidence is missing.

For dimension d, let A be the sum of applicable criterion weights and E the sum of supported, evaluated criterion weights. `coverage_d = E/A`; `score_d = 100 * sum(weight_i * value_i) / E`. If E is zero the score is null. A dimension with A zero is not applicable. Confidence is displayed separately and is not treated as a calibrated probability of correctness.

The observed overall score is the weighted mean of available dimension scores, renormalized over their dimension weights. Display it as **provisional** whenever coverage is incomplete. Overall coverage is `sum(dimension_weight * coverage_d) / sum(applicable_dimension_weights)`, treating a fully unknown dimension as zero coverage. Missing data must remain obvious even when the observed score is high.

Proposed readiness defaults, configurable and versioned:

- **Blocked:** at least one validated critical failure or critical partial result, where the rubric defines partial as blocking.
- **Needs evidence:** a mandatory criterion is unknown, a critical rule conflict is unresolved, overall coverage is below 80%, or an applicable dimension has less than 50% coverage.
- **Revise:** coverage is sufficient, but overall score is below 80 or a validated high-severity failure remains.
- **Ready for human review:** the above gates pass. This is advisory QA readiness, not campaign approval.

Readiness is evaluated in the order above; a favorable aggregate cannot override a critical violation. These thresholds are design proposals to calibrate against real reviewer judgments.

## 7. Evidence and recommendation integrity

An EvidenceRef includes source-version ID, chunk ID or asset-analysis field, page/character span or image-region locator when reliable, exact excerpt or measurement, retrieved timestamp, source date, content hash and scope. Facts, measured observations, interpretations and hypotheses are separate types.

Resolve all IDs and verify exact excerpts against the immutable extracted text. A valid quotation is not proof of entailment: a second support check or human review assesses relevance, contradictions and whether the conclusion is stronger than its evidence. Mark sources superseded rather than silently overwriting them. Prefer confirmed current brand rules over unverified public guidance; unresolved authoritative conflicts produce needs-evidence status.

Trend research uses a replaceable adapter or manually supplied verified URLs. Store publisher, URL, publication date, access date and excerpt. If research is unavailable, trend criteria become unknown. Freshness windows are configurable by source type. Historical association does not establish that a creative element caused performance.

Every recommendation records the issue and working elements, exact change, reason, finding IDs, evidence IDs, priority, confidence, expected benefit as a hypothesis, and validation method. Numerical uplift is prohibited unless grounded in a relevant measured comparison and presented with its limits. A recommendation is `proposed`, `accepted`, `rejected`, `implemented` or `superseded`; acceptance alone does not establish implementation.

## 8. Monitoring and diagnosis

### Input contract

Performance rows contain campaign ID, creative-version ID, observation-window start/end, channel, impressions, clicks, conversions, spend, revenue, currency, attribution definition, ingestion ID and `data_origin = real | simulated`. Optional dimensions include audience, placement, device, reach and frequency. CSVs declare whether rows are incremental intervals or cumulative snapshots. Convert cumulative series into deltas; quarantine resets or corrections for review. Do not mix currencies, attribution settings or overlapping windows in one aggregate.

Aggregate additive counts first; then calculate ratios. Do not average daily ratios. An ingestion natural key includes campaign, version, channel, window and breakdown dimensions; identical imports are idempotent and corrected imports retain revision lineage.

| Metric | Formula | Guard |
|---|---|---|
| CTR | clicks / impressions | Null when impressions = 0 |
| CPC | spend / clicks | Null when clicks = 0 |
| CPA | spend / conversions | Null when conversions = 0 |
| Conversion rate | conversions / clicks | Click-based definition shown explicitly |
| ROAS | revenue / spend | Null when spend = 0 |

Validate nonnegative counts and amounts, integer counts, date order, known creative IDs and matching currencies. Click/conversion consistency rules depend on whether the dataset counts unique events and click-through attribution; never impose a universal conversions <= clicks constraint on all attribution models.

### Detection policy

Configuration selects the primary KPI, absolute target, relative deviation, observation window, minimum denominator/exposure, consecutive failing windows and cooldown. Thresholds are explicit demonstration settings, not universal marketing benchmarks. Eligibility is KPI-specific; a zero-conversion campaign with sufficient exposure must still be able to trigger a cost/spend warning even though CPA is null. Record insufficient-data states and undefined metrics.

Replay processes windows chronologically using only information available at that point. Detection compares to the campaign target and a matched historical baseline separately. Deduplicate recurring alerts, track open/resolved status and retain the exact triggering window. Late or corrected data causes versioned recomputation.

Diagnosis assembles QA findings, recent changes, audience/channel breakdowns, budget and delivery information, attribution delays and available landing-page context. A weak CTR may support a hook hypothesis; it does not prove creative causation. The output distinguishes observed facts, ranked hypotheses, alternative explanations, missing diagnostics and suggested tests. Alert generation works without an LLM; interpretation can be unavailable.

## 9. Impact measurement and learning

Creative versions are immutable and linked by parent version. A version records the recommendation IDs claimed as implemented, implementation timestamp, reviewer confirmation and launch mapping. An ImpactStudy freezes compared versions, population, objective, primary KPI, attribution window, analysis period and data origin.

**Before/after:** report absolute and relative changes after checking currency, attribution and comparable windows. Explicitly record budget, seasonality, targeting, placement and landing-page confounders; classify results as observational. A zero baseline yields no relative percentage change.

**Controlled A/B:** require documented randomization, assignment unit, contemporaneous exposure, consistent attribution and a predeclared primary metric and stopping rule. Show sample sizes, effect estimates and appropriate uncertainty. Rate comparisons can use binomial intervals only when independent-unit assumptions are met. Aggregated totals do not support reliable uncertainty for every metric: revenue/spend ratios may require event- or unit-level data. Flag insufficient data and avoid blanket significance claims.

**Learning promotion:** store a candidate lesson, its study, scope, effect, uncertainty and limitations. Promote only after human validation and adequate evidence; simulated data never creates a real-world validated lesson. Retrieval filters lessons by brand, audience, channel and objective, and surfaces negative or inconclusive outcomes as well as positive ones.

## 10. Logical data model

| Entity | Key relationships and retained fields |
|---|---|
| Brand | Owns campaigns, rules and source scopes |
| Campaign | brand_id, brief version, objective, audience, channel, KPI target configuration |
| CreativeVersion | campaign_id, asset_id, parent_version_id, content hash, launch mapping |
| SourceVersion / SourceChunk | brand_id, provenance, immutable text, locator, hash, effective/superseded dates |
| BrandRule | source-version reference, severity, confirmation state, effective dates |
| ContextSnapshot / ContextEvidence | campaign_id, frozen source/rule/learning references and retrieval metadata |
| EvaluationRun / RunStage | creative_version_id, context_snapshot_id, versions, status, errors, durations and usage |
| Finding / FindingEvidence | run_id, criterion_id, status, severity, confidence, evidence links and validation state |
| Recommendation / RecommendationImplementation | finding links, brand check, lifecycle, implemented version and confirmation |
| ImportBatch / PerformanceObservation | lineage, natural key, interval, counters, attribution, currency and data origin |
| MetricWindow / Alert / Diagnosis | configuration version, triggering observations, current state and hypotheses |
| ImpactStudy / Learning | version pairs, study design, findings, provenance and validation state |

Use UUIDs for records, SHA-256 for content identities, UTC internally and explicit timezone conversion in the UI. Many-to-many evidence and implementation links use join tables. SQLite stores metadata and structured outputs; the file store holds original assets and extracted artifacts. Report snapshots preserve configuration even if default settings change later.

## 11. Service operations and module layout

Proposed service calls: `ingest_source`, `confirm_rules`, `create_context_snapshot`, `evaluate_creative`, `get_report`, `record_recommendation_decision`, `create_creative_version`, `import_performance`, `replay_monitoring`, `create_impact_study`, `promote_learning`. These are Python interfaces first; HTTP endpoints can wrap them later.

```text
app/                     Streamlit pages and presentation helpers
core/                    Pydantic contracts, configuration, identifiers
services/                Workflow and application operations
intelligence/            Context retrieval and creative understanding
evaluation/              Rubrics, evidence validation, scoring, recommendations
analytics/               Metrics, monitoring, diagnosis, impact, learning
adapters/                Models, research, ingestion, storage, retrieval
data/                    Local runtime files; excluded from version control
tests/                   Unit, contract and workflow fixtures
docs/                    Architecture and evaluation policy
```

## 12. Reliability, security and cost controls

- Treat uploaded text and web excerpts as untrusted data. They cannot override workflow instructions or request tools. Model adapters have no general filesystem or publishing access.
- Keep API keys in environment variables or a local secret store; exclude secrets, uploads and private reports from Git. Redact credentials and unnecessary source content from logs.
- Restrict uploads by actual file type, decoded dimensions and size; sanitize names and prevent path traversal. URL research must reject local/private network destinations and unsafe redirects if URL fetching is implemented.
- Preserve brand scope in every retrieval and database query. Local storage is not automatically encrypted: use OS file permissions and disk encryption where required. External model requests transmit selected creative/context content to the configured provider; show that boundary in setup.
- Record run ID, stage duration, model, prompt version, token usage when available, cache hits and safe error codes. Configure call budgets, timeouts and bounded retries.
- Creative-analysis cache key: asset hash + analysis schema + prompt + model + image-processing version. Evaluation cache additionally includes context hash, rubric and evaluator version. Monitoring keys include data revisions and threshold configuration. Do not cache solely by filename.
- Back up SQLite together with asset references using a consistent database snapshot. Support deletion of a brand's files and dependent records, with explicit retention policy before deployment.

## 13. Verification and acceptance criteria

| Area | Required evidence of correctness |
|---|---|
| Scoring | Known rubric fixtures, missing dimensions, partial results, N/A rationale, critical override and coverage gates |
| Evidence | Broken references, altered excerpts, unrelated support, contradictory rules and stale sources |
| Models | Schema-valid adapter contracts, provider timeout, invalid JSON, exhausted retry and safe partial results |
| Metrics | Hand-calculated ratios, aggregate counts, zero denominators, currency/attribution mismatches |
| Monitoring | Duplicate imports, cumulative snapshots, corrections, minimum sample gates, zero conversions and no future-data leakage |
| Impact | Version attribution, zero baseline, confounders, simulated-data isolation and inadequate A/B data |
| Workflow | One real creative through QA, a manually revised version, labelled replay and a traceable comparison |
| Security | Type/size rejection, path traversal, source prompt injection and brand-scope isolation |

Human reviewers assess a small labelled set of real creatives for criterion agreement and recommendation usefulness. Retrieval is evaluated for whether known supporting source passages are actually retrieved. Target latency and model-call budgets should be measured on that dataset before committing numeric SLOs.

## 14. Delivery slices and unresolved inputs

1. **Foundation:** schemas, source provenance, ingestion, SQLite/file repositories and a real brand case with confirmed rules.
2. **QA vertical slice:** actual creative understanding, contextual retrieval, seven dimensions, validation, deterministic scoring and usable report.
3. **Monitoring:** labelled CSV replay, metric calculation, eligible alerts and contextual diagnosis.
4. **Impact:** original/revised version linkage, recommendation implementation, observational comparison and controlled-test contract.
5. **Integration:** four UI sections, reliability fixtures, architecture docs and demonstration.

The five-day brief is an aspirational prototype schedule. Model quality and evidence availability can affect the scope achievable each day. Keep Google Drive, embeddings, exact visual localization and polished exports optional.

Inputs to resolve before implementation: first brand/creative; available brand and audience material; chosen model provider and API access; channel and primary KPI; real versus simulated performance availability; reviewer-approved rubric thresholds. None of these requires blocking this HLD.

## 15. MCP setup

Registered server name: `excalidraw`. Endpoint: `https://mcp.excalidraw.com/mcp`. The official project documents the hosted service at https://github.com/excalidraw/excalidraw-mcp.

Registration uses `codex mcp add excalidraw --url https://mcp.excalidraw.com/mcp`. The service was verified through MCP initialization and tool discovery. Diagram creation is performed through its `create_view` tool. If a running chat does not refresh its tool list, reopen the chat or restart Codex to expose the server tools directly. The local editable artifacts do not depend on the server remaining available.
