# BrandQA — project context and product requirements

**AI handoff, current as of 23 December 2026.** This document is the starting point for an AI joining the project with no prior conversation. Read [02-IMPLEMENTATION-ARCHITECTURE.md](02-IMPLEMENTATION-ARCHITECTURE.md) and [03-RUN-TEST-ROADMAP.md](03-RUN-TEST-ROADMAP.md) before changing the application.

## 1. What we are building

BrandQA, originally called Intelligent Creative QA, is an AI-powered creative evaluation and campaign optimization prototype. It helps a marketing or design team understand a creative asset, review it against the company's rules and campaign objectives, improve it using specific evidence, monitor its actual performance, and learn from the results.

The original project brief specified a decision-support system spanning the entire creative lifecycle. The product should derive meaningful conclusions from images, documents, briefs, trends, competitor examples and historical or live performance. An analyst should be able to inspect the evidence behind an important conclusion and trace learning back to the original creative version.

The user initially requested an HLD with Excalidraw, then deliberately built the product in vertical slices. The application now has a Python/FastAPI backend and a Next.js frontend, with company-scoped local storage. The original proposed Streamlit interface was replaced by Next.js.

## 2. The original seven system features

These seven features remain the product's top-level navigation and demonstration structure.

| Feature | Original requirement | Implemented status |
|---|---|---|
| Context intelligence | Gather brand rules, audience insights, trends, comparable past campaigns and campaign parameters with provenance. | Implemented through company setup, brand guidance, competitor watchlists, trend research, historical uploads and campaign briefs. Context coverage varies with available inputs. |
| Creative understanding | Extract visible copy, objects, colors, typography, composition, hierarchy and creative messaging. | Implemented for images and selected PDF pages using local evidence and multimodal GPT-4.1. Exact raster font identity and actual gaze remain unresolved. |
| Creative evaluation | Evaluate seven weighted dimensions using assessment criteria, explanations, evidence and missing-data states. | Implemented with deterministic weighted scoring, partial assessments and critical-rule overrides. Requires adequate context for a complete score. |
| Evidence validation | Check source references, unsupported claims, contradictions and uncertainty. | Implemented using local measurement checks, typed evidence references, claim review and an optional evidence-agent workflow. Validation coverage has limitations. |
| Recommendation engine | Provide practical changes with rationale, evidence, priorities, confidence and validation. | Implemented with source-backed design retrieval, measured and localized actions, brand-policy review, separate verification steps, historical and trend-backed suggestions. Expected business uplift remains unmeasured unless an appropriate experiment supports it. |
| Campaign monitoring | Aggregate real campaign metrics, track targets and diagnose underperformance. | Implemented via CSV, daily replay, linked creative reports, comparable baselines and read-only Meta Ads snapshot import. Automatic scheduled collection is future work. |
| Impact and learning | Track creative versions, evaluate controlled tests, approve learning and reuse it in future creative reviews. | Implemented with version registration, CSV results, conditional statistical testing and approved company-scoped lessons. Real campaign evidence is still required for real business conclusions. |

The **seven navigation features** differ from the **seven evaluation dimensions**. The evaluation rubric is below. Do not replace one list with the other.

| Evaluation dimension | Weight |
|---|---:|
| Brand consistency | 20% |
| Messaging | 15% |
| Audience alignment | 20% |
| Trend relevance | 10% |
| Creative effectiveness | 15% |
| Historical learning | 10% |
| Campaign alignment | 10% |

The ten-area brand compliance assessment is another independent mechanism. It gives a more detailed breakdown of logo, colors, typography, tone, required wording, prohibited wording, imagery, composition, CTA and other custom guidance.

## 3. Intended user journey

1. A user opens the company directory and chooses an existing company or creates a new company. Each company has its own stored profile, guidance, analyses and campaign intelligence. The current access model is a local workspace selector, as explicitly chosen by the user. There are no password-protected accounts.
2. The user enters the company name, website, business description, industry, products and audience information. Optional public company lookup offers an editable starting point. The user reviews the returned information before saving.
3. The user opens the company identity and guidelines page. They enter rules manually or upload a PDF. Extracted candidates show their original page and source excerpt. The user approves or edits rules and adds an approved logo reference. Rules are saved for future reviews.
4. The user may upload historical creatives with daily performance CSV, research trends for their actual campaign, add competitors, and record audience needs and interests. These are additional context sources and can be added gradually.
5. In Creative understanding, they upload one or several images or a PDF. They select the campaign context, intended channel, objectives and audience. Multiple images are uploaded together. A checkbox controls whether to run set comparison. Uploading multiple images should not force comparison or require a separate upload path.
6. The workspace displays the selected creative prominently. The user sees a concise conclusion, main issues and strengths, evidence highlights, and a design breakdown. Detailed measurements and explanations are expandable.
7. Creative evaluation shows scores with evidence coverage and missing inputs. Evidence validation exposes claim support and optional specialist-agent comparison. Recommendations provide concrete revisions and methods to check the result.
8. The user can reopen a prior saved analysis, inspect its original image and historical context, or start a new creative review in the same company. Navigating between sections should preserve the chosen company and report where applicable.
9. Once the creative runs in a campaign, the user imports performance data, matches the relevant saved creatives, sets targets, and inspects alerts and possible causes.
10. After making a change, the user analyzes the revised version, registers a comparison experiment and imports results. Eligible, reviewed learning can inform a later creative.

## 4. Product and UX decisions from the user

These are important design preferences established through repeated feedback.

- **Use Next.js.** Keep a polished, consistent theme, readable typography, sufficient text size, clear contrast, and a minimal visual hierarchy. The initial mockup had an image on the left and its information on the right. The current workspace evolved from that idea.
- Organize the seven original product features as meaningful company navigation. Company setup and saved guidelines need their own clear home. Avoid a collection of overlapping navigation tabs or links that unexpectedly redirect to unrelated pages.
- Provide visible navigation back to the company or earlier steps. Preserve the company, saved reports and current creative selection across visits. Use company-specific data throughout all features.
- Show the image generously and connect conclusions to observable evidence in the image. The default view should be concise. Headings, disclosure controls and clear sections can expose detailed data when needed. Avoid forcing readers to scroll through every metric to discover the conclusion.
- The user values practical creative understanding, including how a visual directs attention, what technique has been used, why hierarchy or contrast works, typography, composition and narrative concept. Explain observations and possible effects concretely. Actual viewer gaze and intent cannot be inferred with certainty without appropriate evidence.
- Focus on end conclusions and actionable recommendations. Do not fill the interface with arbitrary scores, cards, charts, or tabs simply because data exists.
- Use deterministic methods wherever evidence is measurable. The user explicitly requested extracting colors locally, measuring typography where possible, and avoiding unnecessary LLM calls.
- Azure GPT-4.1 is the chosen multimodal deployment for interpretation. Use structured outputs and separate evidence review where it adds value. OCR is supplementary local evidence for text and layout.
- Company and competitor functionality must work generically, including unfamiliar or smaller brands. Microsoft was a test case; no brand-specific branch, fixed handle, or hardcoded demonstration dataset belongs in the core flow.
- Own-brand authorized performance monitoring and public competitor discovery are distinct sources of information and both are needed.
- Keep the monitoring code parked when refining image-analysis UX. A previous explicit decision was to preserve that feature and remove only obsolete or unused image-analysis code.
- The user prefers concrete technical implementation and evidence of real tests over conceptual explanations. When asked to explain a proposed feature first, do not code until given permission. When asked to build and test, finish and verify the working workflow.

## 5. Inputs and intelligence sources

| Source | Current ingestion | Important boundary |
|---|---|---|
| Creative asset | PNG, JPEG, WebP, selected page of original PDF; optional multi-image set | A raster cannot reveal exact embedded font family or every element's semantic identity. |
| Company and identity | Editable local profile, public Wikipedia lookup, approved rules, logo reference and local PDF extraction | Public lookup is discovery material until reviewed by the user. |
| Audience | Brief fields for intended audience, needs, interests and their source | Audience-fit findings are grounded hypotheses; behavior and demographics require suitable external or first-party data. |
| Trend intelligence | Azure Responses API Web Search, source verification, scoped research snapshots | Public web evidence must be dated, relevant and accessible. It cannot establish actual brand-specific impact. |
| Historical intelligence | Previous assets plus daily CSV and matched campaign context | Sample and real evidence are separated. Similarity and observational patterns are different from causal evidence. |
| Competitor intelligence | Public Facebook/Instagram discovery, Wikidata account leads, reviewed public ad/post captures | Account and source verification matter. Competitor spend, conversions and private ROAS are unavailable through the public flow. |
| Campaign brief | Objective, target audience, channel, intended message, desired action and evaluation context | Missing inputs stay unknown. |
| Live/ongoing performance | Manual CSV import and authorized Meta Ads snapshots | Access is restricted to owned or authorized ad accounts. The current system does not automatically poll platforms. |

## 6. Evolution of the implementation

The order below preserves major decisions and previous debugging context.

1. **Architecture first.** The original project requirements were translated into a detailed HLD and four architecture views. Excalidraw editable boards and exported PNG/SVG diagrams were created. See [HLD.md](HLD.md), [system architecture](01-system-architecture.excalidraw), [pre-publication QA](02-prepublication-qa.excalidraw), [monitoring/learning](03-monitoring-impact-learning.excalidraw), and [data lineage](04-data-model-lineage.excalidraw).
2. **Core creative analyzer.** Implemented decoding, preprocessing, OCR and region geometry, crops, image properties, color and contrast evidence, GPT-4.1 interpretation, multi-image semantic comparison, duplicate detection and report persistence. [The original detailed technical flow](image-analysis-technical-flow.md) preserves the earlier design.
3. **First working UI and real images.** Replaced a rudimentary UI with Next.js. Fixed local fetch and long-running-analysis problems. Added visual strategy and more useful conclusions based on actual image evidence.
4. **Design-principles analysis.** Added a curated design-principles catalog, structured analysis of typography, hierarchy, contrast, composition and creative concept, evidence identifiers and cross-image principle comparisons. Tested real brand examples and introduced a repeatable claim-verification set.
5. **Brand rules and scoring.** Added rule categories, user-approved logo references, PDF extraction, source page review, typography and color checks, conservative brand scoring, and company setup. Fixed OCR and typography failures rather than counting unverified claims as passes.
6. **Audience and specialist agents.** Added audience needs/interests/source, parallel general/brand/audience review and optional evidence reviewer, with deterministic coordination. Improved face-presence review after a Coca-Cola silhouette was confused with an actual face. The pipeline must downgrade unsupported positive findings.
7. **Deterministic evidence improvements.** Added text-color consistency checks, logo template localization and clearance evidence, embedded PDF font evidence, local RGB guideline extraction and protected brand-policy recommendation checks. Tested HPM, Glaston, IBM and RTS public assets and recorded shortcomings.
8. **Seven-dimensional evaluation.** First displayed evidence coverage, then implemented weighted scoring based on explicit criteria. Separate the assessed weight and provisional score from a final fully assessed score.
9. **Company-oriented UX.** Completely reorganized the frontend around saved company workspaces, company information and guidelines, creative review and the seven original product features. Improved readability, collapsible details and multi-image comparison control.
10. **Historical and trend intelligence.** Implemented daily-performance CSV and asset import, local similarity, comparable cohorts and performance-linked test suggestions. Implemented Azure Web Search, exact article passages and bounded trend snapshot retrieval.
11. **Monitoring and impact.** Added metric import and replay, thresholds, matched creative alerts, historical baseline comparison, read-only own-brand Meta snapshots, versioned A/B and before/after evidence, and approved future learning.
12. **Public competitor intelligence.** Added a company-scoped watchlist, public Meta Ad Library workflow, indexed Facebook and Instagram search, reviewed creative capture and comparison. Tested real Nike and adidas advertisements, then Microsoft Copilot. Improved difficult social-preview OCR and guarded exact transcriptions.
13. **Generic competitor discovery.** Competitor setup now accepts name and market alone, uses a deterministic public directory lookup alongside Azure search, rejects clearly irrelevant account leads, and supports explicit account confirmation or manual source capture. Oracle and Patagonia were tested live. Patagonia was added to the sportswear demonstration, both actual profiles were inspected and confirmed, a public Instagram image was captured and analyzed, and its results appeared in the comparison page. At that checkpoint 124 automated tests passed, with optional real OCR enabled, and the TypeScript check passed.
14. **Research-backed design knowledge and recommendation engine (latest completed scope).** The catalog grew from 10 to 22 principles across the existing five design areas. A curated JSON supplement records explanations, observable cues, actionable guidance, examples, validation steps, limitations and authoritative source links. Local Sentence Transformers (MiniLM) and ChromaDB rank relevant principles alongside lexical retrieval; the real system retrieved 16 of 22 principles per review. A lexical fallback supports installations without the embedding model. New reports snapshot the retrieved knowledge and link recommendations to applicable principles. Recommendation ranking puts verifiable brand-rule corrections and measured issues first, with up to five distinct proposals. The system separates confirmed measurements from changes that need brand approval, checks continuous PDF title lines before assigning text roles, and makes contrast treatments conditional where local estimates are unavailable. The two real-brand retests used IBM's AI report cover and RTS's NOMAD product flyer, with their existing brand profiles and source PDFs. IBM's false hierarchy suggestion was withheld; RTS's source font mismatch and small supporting text were explicitly retained as a correction and a separate verification action. Both final reports were saved and inspected in the application. Latest baseline: **130 passing automated tests**, real OCR enabled, TypeScript check passed.

### Expanded product requirements and agreed next work

After the original seven-feature prototype, the user supplied a broader assignment brief with design knowledge retrieval, stronger creative optimization, website intelligence, continuous trends, competitor changes, monitoring and impact learning. The project still targets a focused prototype for a 3–5 day evaluation assignment. Reuse the existing Azure GPT-4.1, Next.js, Python and SQLite implementation. Proposed alternate libraries or APIs are candidates to evaluate according to value, compatibility and access, not an instruction to migrate the working stack.

The agreed development sequence is:

1. Research-backed design knowledge base — implemented and verified (version 2).
2. More actionable, source-backed creative recommendations — implemented and verified at the current prototype level. Improve accuracy and response consistency through further labeled tests.
3. **Website and landing-page audit — next new feature.** Accept a company website or landing-page URL. Collect desktop and mobile evidence, assess visual design, typography, layout, messaging, accessibility, technical SEO and performance, and identify conversion friction. Use proven tools for browser screenshots, content extraction and standard audits.
4. **Advertisement-to-landing-page consistency — next integration.** Compare an existing saved creative with a captured destination page. Match observable offers, positioning, product claims, messaging and CTA against both evidence sources and the saved company rules. Show mismatches and actionable corrections with verification steps. Keep unknown or unavailable source details explicit.
5. **Continuous trend and competitor intelligence — planned.** Refresh public research at configured intervals, track website and messaging changes, record timestamped snapshots and meaningful differences, avoid repeated analysis of unchanged content, and produce concise company-specific intelligence briefings. The current trend and competitor discovery workflows are manual or user-triggered; the automated refresh and website monitoring extensions remain unimplemented.

The broader brief also calls for optional visual before-and-after examples, additional audience and marketing knowledge, and deeper monitoring diagnosis that can use landing-page evidence. Maintain the concise company workspace and existing seven functional areas as these extensions are added. Retain impact and learning in navigation. Real campaign monitoring and impact measurement remain mandatory parts of the assignment, and their existing implementations should be preserved and improved.

## 7. Quality and scope boundaries

The original brief called for a functional prototype with reliable core intelligence, reproducible checks and a complete demonstration. Production authentication, billing, ad publication, creative generation, video processing, custom model training and complex infrastructure were outside the initial scope.

The product has broad functional coverage, but automated accuracy is still a work in progress. A source reference confirms an evidence identifier or URL exists. A separate claim review increases scrutiny and may downgrade a finding, but specialist agents share the same model deployment and may make correlated errors. Treat model-supported claims as reviewable assessments.

Sample CSVs and fictional designs are intentionally used when real performance is unavailable. They demonstrate computations and integration. Keep their sample labels, avoid mixing them with real cohorts, and never present simulated improvement or competitor design patterns as real performance.

The code and persisted reports are the authoritative implementation record. Existing README/HLD material sometimes describes an earlier workflow. Prefer code and the dated handoff for current behavior, and inspect any disputed feature before modifying it.

## 8. How to hand this to another AI

Start a fresh AI session in the repository and attach these three Markdown files. Give it the actual project directory and specify the next feature or problem. It should inspect the current files, identify the normal UI/API entry points, preserve existing contracts, run the relevant tests, and verify real workflows when authorized.

Suggested initial prompt:

> Continue the BrandQA project in this repository. Read docs/01-PROJECT-CONTEXT.md, docs/02-IMPLEMENTATION-ARCHITECTURE.md, and docs/03-RUN-TEST-ROADMAP.md first. Understand the seven product features, current implementation, saved-company workflow and evidence requirements. Inspect current code and test state before making changes. Keep the UX minimal and company-scoped; use deterministic evidence before AI interpretation. Do not fabricate data or replace existing functionality unnecessarily. Follow my next request and verify it end to end.

The original local repository was at `C:\Users\sayantan\Desktop\BrandQA`. Paths in these documents are repository-relative where possible. The documents contain no API keys; configure credentials independently in the new environment.
