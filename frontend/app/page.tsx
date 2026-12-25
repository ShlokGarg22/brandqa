"use client";

import {CreativeBrief,takeaway} from "./result-brief";
import {VisualReview} from "./visual-review";
import {ProductClaimPanel, type ProductClaimReview} from "./claim-review";
import {PlanChange, VerifyRevision, type RevisionPlan, type RevisionReview, type RevisionText} from "./revisions";
import {CreativeCues, type CreativeReview} from "./creative-cues";

import { useEffect, useRef, useState, type ReactNode } from "react";
import {ComparisonBrief} from "./comparison-brief";
import {CreativePrompt} from "./creative-prompt";
import { WorkspaceShell, companyUrl, reportViewUrl, type ReportView } from "./workspace-shell";
import { ComparableAds, MarketContext, type MarketSnapshot } from "./market-context";
import {CompanyDirectory} from "./company-directory";
import {ReviewOverview, EvidenceLinks, type Conclusion} from "./review-overview";
import {RecommendationText, type RecommendationReview} from "./recommendation";
import {MeasuredDetails, type LocalMeasurements} from "./measured-details";
import {BrandConsistency, type BrandResult} from "./brand";
import {AudienceReview, type AudienceResult} from "./audience";
import {EvaluationDashboard, type Evaluation} from "./evaluation";
import {AgentComparison, type AgentResult} from "./agents";
import {HistoricalReview, historicalMetrics, type HistoricalResult, type HistoricalCampaign} from "./historical-review";
import {TrendReview, type TrendResult, type TrendSnapshot} from "./trend-review";
import { ArrowDownToLine, ArrowRight, ArrowUpRight, ChevronDown, CircleAlert, Clock3, FileImage, ImagePlus, LoaderCircle, Plus, ScanLine, ShieldCheck, Sparkles, Trash2, X } from "lucide-react";

const API = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

type ColorReview = {status:string; reason:string; region_id?:string; measurement?: {text_tone?:string; background_tone?:string; text_rgb_estimate?:number[]; background_rgb_estimate?:number[]}};
type Finding = { brand_recommendation_review?: RecommendationReview; verification?:Verification; recommendation_review?: {status:string; reason:string}; color_evidence_review?: ColorReview; category: string; status: string; observation: string; interpretation: string; recommendation: string; evidence_ids: string[]; reference_status: string; uncertainty: string };
type Cue = {element: string; visible_cues: string; why_it_stands_out: string; evidence_ids: string[]; uncertainty: string; reference_status: string};
type Technique = {brand_recommendation_review?:RecommendationReview; name: string; observation: string; mechanism: string; creative_effect: string; recommendation: string; validation: string; evidence_ids: string[]; uncertainty: string; reference_status: string};
type Principle = {id: string; name: string; definition: string; guidance?:string; validation?:string; caution: string; source_title: string; source_url: string};
type Verification = {verdict: string; reason: string};
type DesignItem = {brand_recommendation_review?:RecommendationReview; verification?: Verification; status: string; observation: string; application: string; possible_reason: string; strength: string; tradeoff: string; recommendation: string; validation: string; evidence_ids: string[]; reference_status: string; principle_status: string; principles: Principle[]; uncertainty: string};
type Analysis = {design_knowledge?: {version:string; method:string; catalog_size:number; retrieved_ids:string[]; retrieved?:Principle[]}; summary: string; elements: string[]; findings: Finding[]; design_breakdown?: {library_version: string; notice: string; areas: {area: string; status: string; items: DesignItem[]}[]}; visual_strategy?: {attention_hypotheses: Cue[]; techniques: Technique[]; notice: string}; conclusion?: Conclusion};
type ImageResult = {revision_plan?:RevisionPlan; revision_review?:RevisionReview; creative_review?:CreativeReview; claim_review?:ProductClaimReview; text_source?:"azure_document_intelligence"|"local_fallback"|"local"|"pdf"|null; trends?:TrendResult|null; historical?: HistoricalResult | null; local_conclusion?: Conclusion | null; evaluation?: Evaluation | null; multi_agent?: AgentResult | null; audience_review?: AudienceResult | null; brand_consistency?: BrandResult | null; image_id: string; name: string; image: {width: number; height: number; format: string; palette: {hex: string; fraction: number}[]}; regions: {id: string; text: string; confidence: number; box: number[]}[]; analysis: Analysis | null; analysis_error: string | null; ocr_error: string | null; measurements: LocalMeasurements};
type ComparisonFinding = {verification?: Verification; theme: string; observation: string; image_ids: string[]; evidence: string; uncertainty: string; reference_status: string};
type Brief = {objective: string; audience: string; audience_needs: string; audience_interests: string; audience_source: string; channel: string; market:string; category:string; key_message: string; desired_action: string};
const emptyBrief: Brief = {objective: "", audience: "", audience_needs: "", audience_interests: "", audience_source: "", channel: "", market:"", category:"", key_message: "", desired_action: ""};
const briefFields: {key: keyof Brief; label: string; placeholder: string}[] = [{key:"objective",label:"Campaign objective",placeholder:"e.g. Introduce a new running shoe"},{key:"audience",label:"Intended audience",placeholder:"e.g. Recreational runners"},{key:"audience_needs",label:"Audience needs or pain points",placeholder:"e.g. Comfortable shoes for long daily runs"},{key:"audience_interests",label:"Audience interests",placeholder:"e.g. Recreational running and fitness"},{key:"audience_source",label:"Source of audience insight",placeholder:"e.g. Customer interviews, March 2026"},{key:"channel",label:"Placement or channel",placeholder:"e.g. Instagram feed"},{key:"market",label:"Market",placeholder:"e.g. India"},{key:"category",label:"Product category",placeholder:"e.g. Sports nutrition"},{key:"key_message",label:"Key message",placeholder:"e.g. Lightweight cushioning for daily runs"},{key:"desired_action",label:"Desired action",placeholder:"e.g. Visit the product page"}];
type VisualComparison = {method?:string; batches: {summary: string; similarities: ComparisonFinding[]; differences: ComparisonFinding[]; batch_image_ids: string[]}[]; limitation: string};
type PreviousComparison = {planned_change?:RevisionPlan; text_changes?:RevisionText; report_id:string; image_index:number; name:string; visual_review:VisualComparison|null; exact_matches:string[]; dimensions:{width:number;height:number;palette:{hex:string;fraction:number}[]}[]};
export type Report = {previous_comparison?:PreviousComparison; id?: string; compare_set?:boolean; competitor_context?: MarketSnapshot; impact_experiment_id?:string; trend_snapshot_id?:string; historical_metric?:string; brand_profile?: {id: string; name: string; logo_reference?: string; approved_rules?: {area:string;text:string;source:{filename:string;sha256:string;page:number;excerpt:string}}[]; sources?: Record<string,{filename:string; sha256:string; page:number; excerpt:string}>} | null; context?: string; campaign_brief?: Brief; images: ImageResult[]; comparison: {exact_duplicates: number[][]; near_duplicate_candidates: {images: number[]}[]}; semantic_comparison?: VisualComparison | null; semantic_error?: string | null};
type Saved = {id: string; created_at: string; image_count: number; image_names?: (string|null)[]; name?: string; brand_id?: string | null};
type Upload = {file: File; url: string};
const isPdf = (file:File) => file.type === "application/pdf" || /\.pdf$/i.test(file.name);

function ClaimReview({verification}: {verification?: Verification}) {
  return <p className="design-uncertainty"><strong>AI claim review · {verification ? verification.verdict.replaceAll("_", " ") : "not reviewed"}</strong>{verification?.reason || "This saved claim has no separate review."} Model review is not proof; check the image.</p>;
}

function ReportSection({title,hint,expanded,onToggle,children}:{title:string;hint?:string;expanded:boolean;onToggle:()=>void;children:ReactNode}) {
  return <section className="studio-report-section"><button type="button" className="studio-report-toggle" aria-expanded={expanded} onClick={onToggle}><span>{title}{hint&&<small className="report-hint">{takeaway(hint)}</small>}</span><ChevronDown size={19} className={expanded?"rotated":""}/></button>{expanded&&<div className="studio-report-body">{children}</div>}</section>;
}

export default function Home() {
  const [view,setView]=useState<ReportView>("studio");
  const [compareSet,setCompareSet]=useState(false);
  const [uploads, setUploads] = useState<Upload[]>([]);
  const [pdfPage, setPdfPage] = useState(1);
  const [historicalMetric, setHistoricalMetric] = useState("");
  const [trendSnapshotId,setTrendSnapshotId]=useState("");
  const [impactExperimentId,setImpactExperimentId]=useState("");
  const [report, setReport] = useState<Report | null>(null);
  const [selected, setSelected] = useState(0);
  const [activeTab, setActiveTab] = useState<"overview" | "evaluation" | "breakdown" | "brand" | "audience" | "historical" | "trends" | "agents" | "strategy" | "previous" | "ocr" | "findings" | "details" | "market">("overview");
  const [selectedEvidence, setSelectedEvidence] = useState<string[]>([]);
  const [context, setContext] = useState("");
  const [brief, setBrief] = useState<Brief>(emptyBrief);
  const [brandId, setBrandId] = useState("");
  const [companyName, setCompanyName] = useState("");
  const [mode, setMode] = useState<"loading" | "directory" | "workspace">("loading");
  const [evidenceRequest,setEvidenceRequest]=useState(0);
  const [showRegions, setShowRegions] = useState(false);
  const [mobilePreview,setMobilePreview] = useState(false);
  const [compareAgents, setCompareAgents] = useState(false);
  const [busy, setBusy] = useState(false);
  const [jobId, setJobId] = useState("");
  const [progress, setProgress] = useState<{stage:string; image:number; total:number} | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState<Saved[]>([]);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [historySelection,setHistorySelection]=useState("");
  const [revisionPlan,setRevisionPlan]=useState<RevisionPlan>();
  const [contextCounts,setContextCounts]=useState<{rules:number;competitors:number;trends:number;history:number}|null>(null);
  const [savedImage, setSavedImage] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const reportPane=useRef<HTMLDivElement>(null);
  const previewPane=useRef<HTMLDivElement>(null);

  async function refreshHistory(scope = brandId) {
    try {
      const response = await fetch(`${API}/api/reports?brand_id=${encodeURIComponent(scope)}`, {cache:"no-store"});
      if (response.ok) setSaved(await response.json());
    } catch { /* Reopening the workspace retries the history. */ }
  }
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const requested=params.get("view");
    const requestedView:ReportView=requested==="evaluation"||requested==="evidence"||requested==="recommendations"||requested==="prompt"?requested:"studio";
    setView(requestedView);
    const reportId = params.get("report");
    const companyId = params.get("brand");
    const historicalCampaignId = params.get("historical_campaign");
    const trendId = params.get("trend_snapshot");
    const impactId = params.get("impact_experiment");
    async function enter() {
      if (reportId) {
        const index = Number(params.get("image") || "0");
        await openReport(reportId, Number.isInteger(index) && index >= 0 ? index : 0, requestedView);
        setMode("workspace");
      } else if (companyId) {
        if (companyId === "unassigned") {setCompanyName("Unassigned");setBrandId("");}
        if (companyId !== "unassigned") {
          try {
            const response = await fetch(`${API}/api/brands/${encodeURIComponent(companyId)}`);
            if (!response.ok) throw Error();
            const profile = await response.json();
            setBrandId(profile.id);
            setCompanyName(profile.name);
            const history = await fetch(`${API}/api/reports?brand_id=${encodeURIComponent(profile.id)}`);
            const reports: Saved[] = history.ok ? await history.json() : [];
            setSaved(reports);
            if(requestedView!=="studio"&&reports.length){await openReport(reports[0].id,0,requestedView);setMode("workspace");return;}
            let previous: Partial<Brief> = {};
            const revisionOf=params.get("revision_of");
            const originalIndex=Number(params.get("revision_image")||0);
            const reference=reports.find(item=>item.id===revisionOf);
            if (reports.length) {
              const latest = await fetch(`${API}/api/reports/${(reference||reports[0]).id}`);
              if (latest.ok) {const last=await latest.json();previous=last.campaign_brief||{};setContext(last.context||"");setHistoricalMetric(last.historical_metric||"");
                if(reference&&last.images?.[originalIndex]?.revision_plan){setRevisionPlan(last.images[originalIndex].revision_plan);setHistorySelection(`${reference.id}|${originalIndex}`);}}
            }
            try {
              const draft = JSON.parse(localStorage.getItem(`brandqa:campaign-draft:${profile.id}`) || "null");
              if(draft&&!reference) {
                previous={...previous,...draft.brief};
                if(typeof draft.context==="string")setContext(draft.context);
                if(typeof draft.historicalMetric==="string")setHistoricalMetric(draft.historicalMetric);
              }
            } catch { /* An invalid local draft should not block the workspace. */ }
            if (historicalCampaignId) {
              const past = await fetch(`${API}/api/brands/${encodeURIComponent(profile.id)}/history`);
              if (past.ok) {
                const campaigns:HistoricalCampaign[] = await past.json();
                const cohort = campaigns.find(item=>item.id===historicalCampaignId);
                if(cohort) {previous={...previous,objective:cohort.context.objective,audience:cohort.context.audience,channel:cohort.context.channel};setHistoricalMetric(cohort.context.metric);}
              }
            }
            if(impactId){const r=await fetch(`${API}/api/brands/${encodeURIComponent(profile.id)}/impact/${encodeURIComponent(impactId)}`);if(r.ok){const e=await r.json();if(e.review?.status==="approved"){previous={...previous,objective:e.context.objective,audience:e.context.audience,channel:e.context.channel};setHistoricalMetric(e.context.metric);setImpactExperimentId(e.id);}}}
            if(trendId){const r=await fetch(`${API}/api/brands/${encodeURIComponent(profile.id)}/trends`);if(r.ok){const snapshots:TrendSnapshot[]=await r.json();const trend=snapshots.find(s=>s.id===trendId);if(trend){previous={...previous,objective:trend.scope.objective,audience:trend.scope.audience,channel:trend.scope.channel};setTrendSnapshotId(trend.id);}}}
            const audienceSources = [...new Set<string>(['audience_needs','audience_interests','audience'].flatMap(field=>{
              const source=profile.company_sources?.[field];
              return source?[`${source.note?`${source.note} · `:""}${source.filename}`]:[];
            }))].join("; ");
            setBrief({...emptyBrief, ...previous,
              audience:previous.audience || profile.company?.audience || "",
              audience_needs:previous.audience_needs || profile.company?.audience_needs || "",
              audience_interests:previous.audience_interests || profile.company?.audience_interests || "",
              audience_source:previous.audience_source || audienceSources.slice(0,1000),
            });
          } catch { setError("The company could not be loaded. Return to companies and try again."); }
        }
        setMode("workspace");
      } else {
        setMode("directory");
      }
    }
    void enter();
  }, []);
  useEffect(() => { if (mode === "workspace") void refreshHistory(brandId); }, [brandId, mode]);
  useEffect(()=>{
    if(!brandId)return;
    const root=`${API}/api/brands/${encodeURIComponent(brandId)}`;
    Promise.all([fetch(root),fetch(root+"/competitors"),fetch(root+"/trends"),fetch(root+"/history")])
      .then(async responses=>{if(responses.some(r=>!r.ok))return;const [p,c,t,h]=await Promise.all(responses.map(r=>r.json()));setContextCounts({rules:Object.values(p.rules||{}).filter(Boolean).length,competitors:c.filter((x:{active:boolean;capture_count:number})=>x.active&&x.capture_count).length,trends:t.filter((x:{status:string})=>x.status==="ready").length,history:h.length});}).catch(()=>{});
  },[brandId]);
  useEffect(()=>{reportPane.current?.scrollTo({top:0});},[report]);
  useEffect(()=>{previewPane.current?.scrollTo({top:0});},[uploads.length,selected,report?.id]);
  useEffect(()=>{if(report?.id)window.history.replaceState(null,"",reportViewUrl(view,brandId,report.id,selected));},[report?.id,selected,view,brandId]);
  useEffect(()=>{
    if(mode!=="workspace"||!brandId||report||busy)return;
    try {localStorage.setItem(`brandqa:campaign-draft:${brandId}`,JSON.stringify({brief,context,historicalMetric}));}
    catch { /* Saved reports still retain campaign context. */ }
  },[mode,brandId,report,busy,brief,context,historicalMetric]);


  useEffect(() => { setSelectedEvidence([]); setShowRegions(false); }, [selected, report]);
  useEffect(() => {
    if (!busy) return;
    const started = Date.now();
    setElapsed(0);
    const timer = window.setInterval(() => setElapsed(Math.floor((Date.now() - started) / 1000)), 1000);
    return () => window.clearInterval(timer);
  }, [busy]);
  useEffect(() => {
    if (!busy || !jobId) return;
    let active = true;
    async function poll() { try { const r = await fetch(`${API}/api/progress/${jobId}`, {cache:"no-store"}); if (r.ok && active) setProgress(await r.json()); } catch { /* Analysis request reports connection errors. */ } }
    void poll(); const timer = window.setInterval(poll, 2000);
    return () => {active = false; window.clearInterval(timer);};
  }, [busy, jobId]);
  function addFiles(list: FileList | File[]) {
    const next = Array.from(list).filter(f => ["image/png", "image/jpeg", "image/webp"].includes(f.type) || isPdf(f));
    if (next.length !== list.length) setError("Only PNG, JPG, WebP and PDF files are supported."); else setError("");
    if (!next.length) return;
    if(revisionPlan&&uploads.length+next.length>1){setError("Upload one revised version for this planned change.");return;}
    if(uploads.length + next.length > 20){setError("A review supports up to 20 creatives.");return;}
    setUploads(prev => [...prev, ...next.map(file => ({file, url: URL.createObjectURL(file)}))]);
    setReport(null); setSelected(0); setSavedImage(false);
    window.history.replaceState(null,"",companyUrl("/",brandId));
  }
  function removeFile(index: number) { setUploads(prev => { URL.revokeObjectURL(prev[index].url); return prev.filter((_, i) => i !== index); }); setReport(null); setSelected(0); }
  async function analyze() {
    if (!uploads.length) return;
    const nextJob = crypto.randomUUID(); setJobId(nextJob); setProgress(null); setBusy(true); setError(""); setReport(null); setSelected(0); setActiveTab("overview"); setSavedImage(false);
    try {
      const body = new FormData(); uploads.forEach(x => body.append("files", x.file)); body.append("width", "360"); body.append("historical_metric", historicalMetric); body.append("trend_snapshot_id",trendSnapshotId); body.append("impact_experiment_id",impactExperimentId); body.append("pdf_page", String(pdfPage)); body.append("job_id", nextJob); body.append("context", context); body.append("campaign_brief", JSON.stringify(brief)); body.append("brand_id", brandId); body.append("compare_agents", String(compareAgents)); body.append("compare_set",String(compareSet && uploads.length>1)); body.append("use_azure", "true");
      if(revisionPlan)body.append("verify_plan","true");
      if(referenceId){body.append("reference_report_id",referenceId);body.append("reference_image_index",referenceIndex);}
      const response = await fetch(`${API}/api/analyze`, {method: "POST", body, signal: AbortSignal.timeout(Math.min(1_200_000, 180_000 + uploads.length * (compareAgents ? 120_000 : 60_000)))});
      const data = await response.json(); if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Could not analyze your images.");
      setReport(data); if(data.previous_comparison)setActiveTab("previous");else setActiveTab("overview"); if(data.id) window.history.replaceState(null,"",reportViewUrl("studio",brandId,data.id)); void refreshHistory(brandId);
    } catch (e) { setError(e instanceof Error && e.name === "TimeoutError" ? "The analysis took too long. It may still be finishing in the background; check Saved reports before retrying." : e instanceof TypeError ? "Cannot reach the analysis service. Check that the local API is running, then retry." : e instanceof Error ? e.message : "Could not reach the analysis service."); } finally { setBusy(false); setJobId(""); }
  }
  async function openReport(id: string, imageIndex = 0, targetView:ReportView=view) {
    setBusy(true); setError("");
    try {
      const response = await fetch(`${API}/api/reports/${id}`);
      if (!response.ok) throw Error("Could not open this report.");
      const savedReport: Report = await response.json();
      setBrandId(savedReport.brand_profile?.id || "");
      setCompanyName(savedReport.brand_profile?.name || "Unassigned");
      setReport(savedReport);
      setView(targetView);
      window.history.replaceState(null,"",reportViewUrl(targetView,savedReport.brand_profile?.id||"",id,imageIndex));
      setContext(savedReport.context || "");
      setBrief({...emptyBrief, ...savedReport.campaign_brief});
      setHistoricalMetric(savedReport.historical_metric||"");
      setImpactExperimentId(savedReport.impact_experiment_id||"");
      setTrendSnapshotId(savedReport.trend_snapshot_id||"");
      setUploads(prev => { prev.forEach(file => URL.revokeObjectURL(file.url)); return []; });
      setSelected(imageIndex < savedReport.images.length ? imageIndex : 0);
      setSavedImage(true); setHistoryOpen(false); setActiveTab(targetView==="evaluation"?"evaluation":targetView==="evidence"?"findings":savedReport.previous_comparison?"previous":"overview");
    } catch (e) {setError(e instanceof Error ? e.message : "Could not open report.");}
    finally {setBusy(false);}
  }
  function newReview() {
    setUploads(prev => {prev.forEach(file => URL.revokeObjectURL(file.url)); return [];});
    setReport(null); setSavedImage(false); setSelected(0); setActiveTab("overview"); setError("");setHistoryOpen(false);setCompareSet(false);setHistorySelection("");setRevisionPlan(undefined);setView("studio");setTrendSnapshotId("");setImpactExperimentId("");
    window.history.replaceState(null,"",companyUrl("/",brandId));
  }
  const [referenceId, referenceIndex] = historySelection.split("|");
  const previous = report?.previous_comparison;

  const title={studio:"Creative review",evaluation:"Evaluation",evidence:"Evidence",recommendations:"Recommendations",prompt:"Prompt"}[view];
  const current = report?.images?.[selected];
  const pendingPdf = !!uploads[selected] && isPdf(uploads[selected].file) && !report;
  const currentImage = report?.id && (savedImage || (!!uploads[selected] && isPdf(uploads[selected].file))) ? `${API}/api/reports/${report.id}/images/${selected}` : uploads[selected]?.url;
  const evaluation = current?.evaluation;
  const decision = evaluation?.critical_violations?.length ? "Critical issues to review"
    : !evaluation || evaluation.decision === "incomplete" || evaluation.score == null ? "Needs review" : "Evaluation ready";
  const textSource = current?.text_source ? {azure_document_intelligence:"Azure Document Intelligence", local_fallback:"Local OCR fallback", local:"Local OCR", pdf:"PDF text"}[current.text_source] : undefined;
  const findings = current?.analysis?.findings || [];

  const focal=current?.analysis?.visual_strategy?.attention_hypotheses||[];
  const supported=findings.filter(f=>f.verification?.verdict==="supported").length;
  const conclusion = current?.analysis?.conclusion ?? current?.local_conclusion ?? undefined;
  const logo = current?.measurements?.logo_match;
  const overlayRegions = [...(current?.regions || []), ...(logo?.status === "candidate" && logo.id && logo.box ? [{id:logo.id,box:logo.box,text:"Matched logo candidate",confidence:0}] : [])];
  const regionIds = overlayRegions.map(region=>region.id);
  const originalBrand = current?.brand_consistency;
  const claimHold = current?.claim_review && current.claim_review.status!=="verified";
  const brandChecks = originalBrand?.checks.map(check=>claimHold && check.area==="required_wording" && check.status==="pass" &&
    /\b(numeric|nutrition|quantity|serving|units?)\b/i.test(check.rule)
    ? {...check,status:"needs_review",observation:"Product claim evidence requires review.",reason:"See Product claims for the source comparison."}
    :check);
  const brandPassed = brandChecks?.filter(check=>check.status==="pass").length ?? 0;
  const brandAssessed = brandChecks?.filter(check=>check.status==="pass"||check.status==="fail").length ?? 0;
  const brandDisplay = originalBrand&&brandChecks?{...originalBrand,checks:brandChecks,passed:brandPassed,assessed:brandAssessed,
    score:brandAssessed===originalBrand.total?brandPassed:null}:originalBrand;
  function focusEvidence(ids:string[]) {
    const matches = ids.filter(id=>regionIds.includes(id));
    setEvidenceRequest(n=>n+1); setSelectedEvidence(matches);

  }
  const selectEvidence = (id:string) => focusEvidence([id]);
  async function checkProductClaims(sourceUrl:string) {
    if(!report?.id)return;
    const id=report.id;
    const index=selected;
    const response=await fetch(`${API}/api/reports/${encodeURIComponent(id)}/claims`, {
      method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify({image_index:index,source_url:sourceUrl}), signal:AbortSignal.timeout(45000),
    });
    const data=await response.json();
    if(!response.ok)throw Error(typeof data.detail==="string"?data.detail:"Enter a public product page URL.");
    setReport(previous=>previous?.id===id?{...previous,images:previous.images.map((item,i)=>i===index?{...item,claim_review:data.claim_review,evaluation:data.evaluation}:item)}:previous);
  }

  const held = findings.filter(item=>item.recommendation_review || (item.brand_recommendation_review && item.brand_recommendation_review.status!=="compatible"));
  const designLabels: Record<string,string> = {typography:"Typography", hierarchy:"Visual hierarchy", contrast:"Contrast", composition:"Composition", creative_concept:"Creative concept"};
  function download() { if (!report) return; const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], {type: "application/json"})); const a = document.createElement("a"); a.href = url; a.download = "brandqa-report.json"; a.click(); URL.revokeObjectURL(url); }

  if (mode === "loading") return <div className="directory-loading">Loading workspace…</div>;
  if (mode === "directory") return <CompanyDirectory api={API}/>;

  return <WorkspaceShell brand={brandId} name={companyName} section={view} reportId={report?.id} imageIndex={selected}><main id="workspace" className="studio-page review-app">
    <section className="studio-heading">
      <div><h1>{view==="studio"&&report&&current?.name?current.name:title}</h1>
        {view==="studio"&&!report&&<p>Upload your creative or open a saved review.</p>}
        {view!=="studio"&&current&&<p>{current.name}</p>}
      </div>
      <div className="studio-heading-actions"><button className="secondary-button" disabled={busy} onClick={()=>setHistoryOpen(!historyOpen)} aria-expanded={historyOpen}><Clock3 size={17}/> Saved reports <span className="subtle-count">{saved.length}</span></button>{report&&view==="studio"&&<button className="workspace-primary" onClick={newReview}><Plus size={16}/> New review</button>}</div>
    </section>
    {historyOpen&&<section className="studio-history"><div className="studio-history-head"><div><h2>Saved reports</h2></div><button className="secondary-button" aria-label="Close history" onClick={()=>setHistoryOpen(false)}><X size={18}/></button></div><div className="studio-history-list">{saved.map(item=><button key={item.id} onClick={()=>openReport(item.id)} disabled={busy}><img src={`${API}/api/reports/${item.id}/images/0`} alt=""/><span><b>{item.name||"Creative review"}</b><small>{new Date(item.created_at).toLocaleString([], {dateStyle:"short",timeStyle:"short"})} · {item.image_count} creative{item.image_count===1?"":"s"}</small></span><ArrowUpRight size={16}/></button>)}{!saved.length&&<p>No reports saved yet.</p>}</div></section>}
      {view!=="studio"&&!report?<section className="panel studio-feature-empty"><ScanLine size={32}/><h2>No reviewed creative yet</h2><p>Analyze a creative first. Its report will be available here.</p><a className="workspace-primary" href={companyUrl("/",brandId)}>Start a review <ArrowRight size={16}/></a>{error&&<p role="alert">{error}</p>}</section>:<div className="workspace-grid"><section className="panel upload-panel"><div className="panel-header"><div className="panel-head-left"><div><h2>Creative</h2></div></div></div>
        <div className="upload-content studio-preview-scroll" ref={previewPane}>{uploads.length || (savedImage && currentImage) ? <div className="preview-wrap"><div className="preview-top"><span>{savedImage || report ? "Saved original" : "Draft preview"}</span><span>{selected + 1} / {savedImage ? report?.images.length : uploads.length}</span></div>{current && report?.id && currentImage && !pendingPdf ?
 <VisualReview key={[report.id,selected,evidenceRequest].join("-")}
    source={`${API}/api/reports/${report.id}/images/${selected}`}
    measurements={current.measurements} image={current.image} regions={current.regions}
    mobile={mobilePreview}
    onClear={()=>{setShowRegions(false);setSelectedEvidence([])}}><img src={currentImage} alt={current?.name || uploads[selected]?.file.name || "Uploaded creative"}/>{(showRegions || selectedEvidence.length>0) && current && overlayRegions.filter(region => selectedEvidence.length===0 || selectedEvidence.includes(region.id)).map(region => <span key={region.id} className="region-marker" title={`${region.id}: ${region.text}`} style={{left:`${region.box[0]/current.image.width*100}%`,top:`${region.box[1]/current.image.height*100}%`,width:`${(region.box[2]-region.box[0])/current.image.width*100}%`,height:`${(region.box[3]-region.box[1])/current.image.height*100}%`}}><span>{region.id==="L1"?"Logo":region.id}</span></span>)}</VisualReview> : <div className={`image-stage ${mobilePreview?"image-stage-mobile":""}`}>{pendingPdf ? <div className="preview-meta"><FileImage size={36}/><div><b>PDF creative</b><p>Page {pdfPage} will be rendered with source text and font evidence.</p></div></div> : currentImage && <div className="image-canvas"><img src={currentImage} alt={current?.name || uploads[selected]?.file.name || "Uploaded creative"}/></div>}</div>}<div className="preview-meta"><div><FileImage size={16}/><span>{current?.name || uploads[selected]?.file.name}</span></div>{current?.measurements.creative_source&&report?.id&&<a className="link-button" href={`${API}/api/reports/${report.id}/source/${selected}#page=${current.measurements.creative_source.page}`} target="_blank" rel="noreferrer">Original PDF</a>}{report&&currentImage&&<button className="region-toggle" aria-pressed={mobilePreview} onClick={()=>setMobilePreview(!mobilePreview)}>{mobilePreview?"Fit preview":"Mobile preview"}</button>}{overlayRegions.length ? <button className="region-toggle" onClick={()=>{setEvidenceRequest(n=>n+1);setShowRegions(!(showRegions || selectedEvidence.length));setSelectedEvidence([]);}}>{showRegions || selectedEvidence.length ? "Hide highlights" : "Show available evidence"}</button> : null}{!report && !savedImage && <button aria-label="Remove image" onClick={() => removeFile(selected)}><Trash2 size={16}/></button>}</div></div> : <div className={`dropzone ${dragging ? "dragging" : ""}`} onDragOver={e => {e.preventDefault(); setDragging(true);}} onDragLeave={() => setDragging(false)} onDrop={e => {e.preventDefault(); setDragging(false); addFiles(e.dataTransfer.files);}}><div className="upload-symbol"><ImagePlus size={24} strokeWidth={1.6}/></div><h3>Drop your creative</h3><p>PNG, JPG, WebP or PDF · up to 20 MB each</p><button type="button" className="workspace-primary" onClick={()=>input.current?.click()}>Choose files</button></div>}
          {uploads.some(item=>isPdf(item.file))&& !report && <label className="brand-label">PDF page to analyze (applies to each PDF)<input type="number" min={1} max={10000} value={pdfPage} onChange={e=>setPdfPage(Math.max(1,Math.min(10000,Number(e.target.value)||1)))}/></label>}
          <input ref={input} type="file" accept="image/png,image/jpeg,image/webp,application/pdf,.pdf" multiple hidden onChange={e => {if(e.target.files) addFiles(e.target.files); e.target.value="";}}/>
          {(uploads.length > 0 || (savedImage && report && report.images.length > 1)) && <div className="thumb-row">{(savedImage && report ? report.images : uploads).map((item, i) => <button key={i} className={`thumb ${selected === i ? "selected" : ""}`} onClick={() => setSelected(i)} aria-label={`View creative ${i+1}`}>{!savedImage && isPdf((item as Upload).file) && !report?.id ? <FileImage size={20}/> : <img src={report?.id && (savedImage || isPdf((item as Upload).file)) ? `${API}/api/reports/${report.id}/images/${i}` : (item as Upload).url} alt=""/>}</button>)}</div>}
          {!report&&<><div className="studio-draft-actions">{uploads.length>0&&<button className="secondary-button" disabled={busy} onClick={()=>input.current?.click()}><ImagePlus size={17}/> Add files</button>}</div>

          {brandId&&<div className="studio-context"><div><ShieldCheck size={18}/><strong>Saved company context</strong><a href={companyUrl("/identity",brandId)}>Manage</a></div><p>{contextCounts? `${contextCounts.rules} brand rule areas · ${contextCounts.competitors} competitors with captures · ${contextCounts.trends} ready trend snapshots · ${contextCounts.history} past campaigns`:"Loading saved context…"}</p><small>Eligible saved evidence is considered during analysis.</small></div>}
          <details className="review-settings"><summary>Campaign context <ChevronDown size={16}/></summary>
          <div className="brief-form"><p>Give the review a goal and audience. Leave anything you don’t know blank.</p><div className="brief-fields">{briefFields.map(field => <label key={field.key} htmlFor={`brief-${field.key}`}>{field.label}<input id={`brief-${field.key}`} maxLength={1000} value={brief[field.key]} placeholder={field.placeholder} onChange={e => setBrief({...brief, [field.key]: e.target.value})}/></label>)}{impactExperimentId&&<div className="impact-context-pill"><span>Selected approved experiment learning</span><button type="button" className="link-button" onClick={()=>setImpactExperimentId("")}>Clear</button></div>}<label>Historical KPI<select value={historicalMetric} onChange={e=>setHistoricalMetric(e.target.value)}><option value="">Match saved campaign</option>{historicalMetrics.map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label></div></div>
          <label className="agent-toggle"><input type="checkbox" checked={compareAgents} onChange={e => setCompareAgents(e.target.checked)}/><span><b>Extra evidence review</b><small>Run additional evidence review (slower).</small></span></label>
          <div className="context-block"><label htmlFor="context">Additional context <span>OPTIONAL</span></label><textarea id="context" placeholder="What’s the goal of this creative? Who is it for?" value={context} onChange={e => setContext(e.target.value)} rows={2}/></div>
</details>
          </>}
        </div>{!report&&<div className="studio-footer">
          {!report&&uploads.length>0&&<div className="studio-reference">
            {revisionPlan&&<p className="score-note"><strong>Planned change</strong> {revisionPlan.change}</p>}
            <label>Compare with a previous creative (optional)
              <select value={historySelection} disabled={busy||!saved.length||!!revisionPlan} onChange={e=>setHistorySelection(e.target.value)}>
                <option value="">{saved.length?"Skip comparison with history":"No previous creatives yet"}</option>
                {saved.flatMap(item=>Array.from({length:item.image_count},(_,index)=><option key={`${item.id}|${index}`} value={`${item.id}|${index}`}>{item.image_names?.[index]||item.name||"Creative review"} · image {index+1} · {new Date(item.created_at).toLocaleString([], {dateStyle:"short",timeStyle:"short"})}</option>))}
              </select>
            </label>
            {referenceId?<img src={`${API}/api/reports/${referenceId}/images/${referenceIndex}`} alt="Selected previous creative"/>:<small>{saved.length?"Choose a creative this company has already reviewed.":"Analyze and save a creative first, then select it here for your next review."}</small>}
          </div>}
          {!report&&uploads.length>1&&<label className="studio-compare-option"><input type="checkbox" checked={compareSet} disabled={busy} onChange={e=>setCompareSet(e.target.checked)}/><span><strong>Compare creatives</strong><small>Run a set comparison after individual reviews.</small></span></label>}
                    {error && <div role="alert" className="error"><CircleAlert size={16}/>{error}</div>}
          <button className="primary" disabled={!uploads.length || busy || (!brandId && companyName !== "Unassigned")} onClick={analyze}>{busy ? <><LoaderCircle className="spin" size={17}/> Analyzing creatives… {elapsed}s</> : <>{uploads.length>1?"Analyze creatives":"Analyze creative"} <ArrowRight className="button-arrow" size={17}/></>}</button>{busy && <p className="privacy" role="status">{progress ? `${progress.stage}${progress.image ? ` · image ${progress.image} of ${progress.total}` : ""}` : "Starting analysis…"}</p>}
        </div>}</section>

        <section className="panel insights-panel"><div className="panel-header"><div className="panel-head-left"><div><h2>{view==="studio"?"Analysis":title}</h2></div></div>{report && <button className="download" onClick={download} title="Download JSON report"><ArrowDownToLine size={17}/><span>Export</span></button>}</div>
          {!report ? <div className="review-empty"><ScanLine size={24} strokeWidth={1.65}/><h3>No analysis yet</h3><p>Add a creative to start a review.</p></div> : <div className="results" ref={reportPane}><div className="report-top"><span className="report-state-label">{evaluation?`${evaluation.assessed_weight}% of rubric assessed`:"Review status"}</span><span className="status-pill">{decision}</span></div>{(current?.analysis_error || current?.ocr_error) && <div className="notice"><CircleAlert size={16}/><span>{current?.analysis_error ? `AI analysis unavailable: ${current.analysis_error}` : `Text detection unavailable: ${current?.ocr_error}`}</span></div>}
          {view==="prompt"&&current&&<CreativePrompt key={`${report.id}:${selected}`} name={current.name} width={current.image.width} height={current.image.height} brand={report.brand_profile?.name} brief={report.campaign_brief} conclusion={conclusion}/>}
          {report.id&&current&&view!=="studio"&&view!=="prompt"&&<ProductClaimPanel key={`${report.id}-${selected}`} review={current.claim_review}
            onCheck={view==="evidence"?checkProductClaims:undefined} onEvidence={focusEvidence}
            evidenceUrl={reportViewUrl("evidence",brandId,report.id,selected)}/>}
          {view==="studio"&&previous?.planned_change&&report.id&&<VerifyRevision key={report.id} brand={brandId} report={report.id} original={previous.report_id} originalImage={previous.image_index} plan={previous.planned_change} text={previous.text_changes} duplicate={previous.exact_matches.length>0} initial={current?.revision_review}/>}
          {view==="recommendations"&&<><ReviewOverview summary={current?.analysis?.summary} conclusion={conclusion} checks={brandDisplay?.checks} held={held} regionIds={regionIds} onEvidence={focusEvidence} actions={brandId&&report.id&&<PlanChange key={`${report.id}:${selected}`} brand={brandId} report={report.id} image={selected} steps={conclusion?.next_steps||[]} initial={current?.revision_plan}/>}/>{current?.historical?.cohort&&<div className="historical-overview-link"><b>Historical campaign evidence</b><p>{current.historical.cohort.eligible_count} comparable creatives · {current.historical.recommendations.length} performance-backed test ideas{current.historical.cohort.sample_data?" · Sample data":""}</p></div>}{!!current?.historical?.learned?.length&&<div className="historical-overview-link"><b>Approved experiment learning</b><p>{current.historical.learned.length} matching controlled test{current.historical.learned.length===1?"":"s"}{current.historical.learned.some(l=>l.sample_data)?" · Simulated sample":""}</p></div>}{current?.trends?.research_id&&<div className="historical-overview-link"><b>Current trend evidence</b><p>{current.trends.trends.length} source-linked signals · {current.trends.recommendations.length} test ideas</p></div>}</>}
          {view==="studio"&&(current?.analysis?.summary||conclusion)&&<section className="creative-summary"><h3>{conclusion?.headline||"Creative summary"}</h3><CreativeBrief onEvidence={focusEvidence} conclusion={conclusion} summary={current?.analysis?.summary}/>{report.id&&<a className="workspace-text-link" href={reportViewUrl("recommendations",brandId,report.id,selected)}>See recommended changes <ArrowRight size={16}/></a>}</section>}

          {view==="evaluation"&&report.campaign_brief && Object.values(report.campaign_brief).some(Boolean) && <details className="brief-report"><summary>Campaign brief used in this report</summary><dl>{briefFields.map(field => <div key={field.key}><dt>{field.label}</dt><dd>{report.campaign_brief?.[field.key] || "Not provided"}</dd></div>)}</dl><p>Brief details are supplied by you. Alignment findings are interpretations, not proof of audience response.</p></details>}
          {view==="studio"&&previous&&<section className="studio-report-group"><h3>Previous creative</h3>
            <ReportSection title="What changed from the previous creative?" expanded={activeTab==="previous"} onToggle={()=>setActiveTab(activeTab==="previous"?"overview":"previous")}>
              <div className="result-content strategy">
                <div className="studio-reference-results">{[{id:"Previous",name:previous.name,reportId:previous.report_id,index:previous.image_index}, ...report.images.map((item,i)=>({id:item.image_id,name:item.name,reportId:report.id,index:i}))].map((item,i)=><article key={item.id}>
                  <a href={reportViewUrl("studio",brandId,item.reportId,item.index)} target="_blank" rel="noreferrer"><img src={`${API}/api/reports/${item.reportId}/images/${item.index}`} alt={item.name}/><strong>{item.id==="Previous"?"Previous":"New · "+item.id}</strong> {item.name}</a>
                  <small>{previous.dimensions[i].width} × {previous.dimensions[i].height}</small>
                  <div className="studio-reference-swatches">{previous.dimensions[i].palette.slice(0,3).map(color=><span key={color.hex} title={color.hex} style={{background:color.hex}}/>)}</div>
                </article>)}</div>
                {!!previous.exact_matches.length&&<p><strong>Exact duplicate of reference</strong> {previous.exact_matches.join(", ")}</p>}
                {previous.visual_review?.batches.map((batch,i)=><div key={i}>
                  <p className="comparison-summary">{batch.summary}</p>
                  {(["differences","similarities"] as const).map(kind=>batch[kind].length>0&&<section key={kind}><h4>{kind==="differences"?"What changed":"What stayed similar"}</h4>{batch[kind].filter(item=>item.reference_status==="valid_references"&&item.image_ids.includes("Previous")).map((item,j)=><article className="technique-card" key={j}>
                    <strong>{item.theme}</strong><p>{item.observation}</p><ClaimReview verification={item.verification}/>
                    <p><strong>Evidence </strong>{item.evidence}</p><small>{item.image_ids.join(" · ")} · {item.uncertainty}</small>
                  </article>)}</section>)}
                </div>)}
                {!previous.visual_review&&<p>Visual interpretation is unavailable. You can still review the images, dimensions, colors and exact matches above.</p>}
              </div>
            </ReportSection></section>}
          {view==="studio"&&report.compare_set!==false&&report.images.length>1&&<section className="studio-report-group"><h3>Creative comparison</h3>
            <ComparisonBrief report={report} select={setSelected}/>
          </section>}
          {view==="evaluation"&&<section className="studio-report-group"><h3>Weighted evaluation</h3>
          <ReportSection title="Seven-dimension evaluation" hint={current?.evaluation?.decision?.replaceAll("_"," ")} expanded={activeTab==="evaluation"} onToggle={()=>setActiveTab(activeTab==="evaluation"?"overview":"evaluation")}><EvaluationDashboard data={current?.evaluation} regions={regionIds} onEvidence={selectEvidence}/></ReportSection>
          </section>}
          {view==="studio"&&current?.creative_review&&<CreativeCues review={current.creative_review} onEvidence={focusEvidence}/>}
          {view==="studio"&&<section className="studio-report-group" key={current?.image_id}><h3>Visual understanding</h3>
          <VisualBrief cues={focal} techniques={current?.analysis?.visual_strategy?.techniques||[]} onEvidence={focusEvidence}/>
          <details className="visual-more"><summary>Full design analysis</summary>
          <ReportSection title="Design principles" expanded={activeTab==="breakdown"} onToggle={()=>setActiveTab(activeTab==="breakdown"?"overview":"breakdown")}><div className="result-content strategy">{current?.analysis?.design_breakdown ? <><div className="attention-notice"><Sparkles size={16}/><span>Design interpretations are hypotheses. Sources explain principles, not the designer’s intent or measured attention.</span></div>{current.analysis.design_knowledge&&<details className="principle-source"><summary>Research used · {current.analysis.design_knowledge.retrieved_ids.length} of {current.analysis.design_knowledge.catalog_size} principles</summary><p>Retrieval: {current.analysis.design_knowledge.method}</p>{current.analysis.design_knowledge.retrieved?.map(p=><div key={p.id}><b>{p.name}</b><p>{p.guidance||p.definition}</p><a href={p.source_url} target="_blank" rel="noreferrer">{p.source_title} ↗</a></div>)}</details>}{selectedEvidence.length>0 && <button className="clear-evidence" onClick={()=>{setSelectedEvidence([]);setShowRegions(true);}}>Showing {selectedEvidence.join(", ")} · Show all evidence</button>}{current.analysis.design_breakdown.areas.map(area => <section key={area.area}><div className="section-title"><div><h4>{designLabels[area.area] || area.area}</h4></div><span className="light-badge">{area.status === "reported" ? "ANALYZED" : "NOT AVAILABLE"}</span></div>{area.items.length ? area.items.map((item,index) => <details className="technique-card design-card report-detail" key={index}><summary className="technique-title" onClick={()=>focusEvidence(item.evidence_ids)}><span><ScanLine size={15}/></span><b>{item.principles.map(p => p.name).join(" · ") || (item.principle_status === "not_evident" ? "No principle evident" : "Principle not verified")}</b><span className="assessment-status">{item.status.replaceAll("_"," ")}</span><small className="report-hint">{takeaway(item.observation)}</small></summary><p><strong>What is visible</strong>{item.observation}</p><ClaimReview verification={item.verification}/><p><strong>How the principle is used</strong>{item.application}</p><p><strong>Possible reason or effect · interpretation</strong>{item.possible_reason}</p><p><strong>What works</strong>{item.strength}</p><p><strong>Trade-off to consider</strong>{item.tradeoff}</p><RecommendationText text={item.recommendation} review={item.brand_recommendation_review} validation={item.validation}/><div className="evidence">{item.evidence_ids.map(id => regionIds.includes(id) ? <button className="evidence-button" key={id} onClick={() => selectEvidence(id)} aria-label={`Highlight ${id} on creative`}>{id}</button> : <span key={id}>{id}</span>)}<i>{item.reference_status.replaceAll("_"," ")} · {item.principle_status.replaceAll("_"," ")}</i></div><p className="design-uncertainty">{item.uncertainty}</p>{item.principles.map(p => <details className="principle-source" key={p.id}><summary>About {p.name}</summary><p>{p.definition}</p>{p.guidance&&<p><b>Practical guidance</b> {p.guidance}</p>}<p>{p.caution}</p><a href={p.source_url} target="_blank" rel="noreferrer">{p.source_title} ↗</a></details>)}</details>) : <p className="muted-copy">This area was not returned in the analysis. Reanalyze or review it manually.</p>}</section>)}<p className="disclaimer">{current.analysis.design_breakdown.notice} Click a text-region ID to highlight it on the image. Image-wide references do not indicate a precise location.</p></> : <div className="strategy-empty"><Sparkles size={20}/><b>Analyze this creative again</b><p>Design breakdown is available in new analyses. Earlier saved reports keep their original results.</p></div>}</div></ReportSection>
          <ReportSection title="Attention and visual strategy" expanded={activeTab==="strategy"} onToggle={()=>setActiveTab(activeTab==="strategy"?"overview":"strategy")}><div className="result-content strategy">{current?.analysis?.visual_strategy ? <><div className="attention-notice"><Sparkles size={16}/><span>These are visual hypotheses, not eye-tracking results. Actual attention can differ.</span></div><div className="section-title"><div><span className="small-label">POSSIBLE FOCAL POINTS</span><h4>What might stand out</h4></div></div>{current.analysis.visual_strategy.attention_hypotheses.length ? current.analysis.visual_strategy.attention_hypotheses.map((cue,i) => <details className="strategy-card point-detail" key={i}><summary onClick={()=>focusEvidence(cue.evidence_ids)}><span className="strategy-index">{String(i+1).padStart(2,"0")}</span><b>{cue.element}</b><small className="report-hint">{takeaway(cue.visible_cues)}</small></summary><p><strong>Visible cues</strong> {cue.visible_cues}</p><p><strong>Why it may stand out</strong> {cue.why_it_stands_out}</p><EvidenceLinks ids={cue.evidence_ids} regionIds={regionIds} onEvidence={focusEvidence}/><p className="design-uncertainty">{cue.uncertainty}</p></details>) : <p className="muted-copy">No supported focal-point hypotheses were returned.</p>}<div className="section-title"><div><span className="small-label">THE DESIGN PLAYBOOK</span><h4>Techniques at work</h4></div></div>{current.analysis.visual_strategy.techniques.length ? current.analysis.visual_strategy.techniques.map((technique,i) => <details className="technique-card point-detail" key={i}><summary onClick={()=>focusEvidence(technique.evidence_ids)}><b>{technique.name}</b><small className="report-hint">{takeaway(technique.observation)}</small></summary><p><strong>What’s visible</strong> {technique.observation}</p><p><strong>How it works</strong> {technique.mechanism}</p><p><strong>Possible effect</strong> {technique.creative_effect}</p><RecommendationText text={technique.recommendation} review={technique.brand_recommendation_review} validation={technique.validation}/><EvidenceLinks ids={technique.evidence_ids} regionIds={regionIds} onEvidence={focusEvidence}/><p className="design-uncertainty">{technique.uncertainty}</p></details>) : <p className="muted-copy">No specific techniques were identified.</p>}<p className="disclaimer">{current.analysis.visual_strategy.notice} Evidence IDs indicate available sources, not proof that an interpretation is correct.</p></> : <div className="strategy-empty"><Sparkles size={20}/><b>Analyze this creative again</b><p>Visual strategy is available for new analyses. Earlier saved reports retain their original results.</p></div>}</div></ReportSection>
          </details>
          </section>}
          {view==="evaluation"&&<section className="studio-report-group"><h3>Brand & audience</h3>
          <ReportSection title="Brand consistency" hint={brandDisplay?brandPassed+" of "+brandAssessed+" assessed checks passed":undefined} expanded={activeTab==="brand"} onToggle={()=>setActiveTab(activeTab==="brand"?"overview":"brand")}><BrandConsistency result={brandDisplay} name={report.brand_profile?.name} sources={report.brand_profile?.sources} logoReference={report.brand_profile?.logo_reference} approvedRules={report.brand_profile?.approved_rules} api={API} onEvidence={selectEvidence}/></ReportSection>
          <ReportSection title="Audience alignment" hint={current?.audience_review?.summary} expanded={activeTab==="audience"} onToggle={()=>setActiveTab(activeTab==="audience"?"overview":"audience")}><AudienceReview result={current?.audience_review} onEvidence={selectEvidence}/></ReportSection>
          </section>}
          {(view==="evaluation"||view==="recommendations")&&<section className="studio-report-group"><h3>Market & performance</h3>
          <ReportSection title="Competitor context" expanded={activeTab==="market"} onToggle={()=>setActiveTab(activeTab==="market"?"overview":"market")}>{report.id&&brandId&&<ComparableAds key={`${report.id}:${selected}`} api={API} brand={brandId} reportId={report.id} imageIndex={selected} onEvidence={focusEvidence}/>}<MarketContext snapshot={report.competitor_context} design={current?.analysis?.design_breakdown} brand={brandId}/></ReportSection>
          <ReportSection title="Trend relevance" hint={current?.trends?.research_id?current.trends.trends.length+" signals · "+current.trends.recommendations.length+" test ideas":"No trend research linked"} expanded={activeTab==="trends"} onToggle={()=>setActiveTab(activeTab==="trends"?"overview":"trends")}><TrendReview result={current?.trends} brand={brandId} reportId={report.id} regionIds={regionIds} onEvidence={selectEvidence}/></ReportSection>
          <ReportSection title="Historical learning" hint={current?.historical?.cohort?current.historical.cohort.eligible_count+" comparable creatives":"No comparable history linked"} expanded={activeTab==="historical"} onToggle={()=>setActiveTab(activeTab==="historical"?"overview":"historical")}><HistoricalReview result={current?.historical} api={API} brand={brandId}/></ReportSection>
          </section>}
          {(view==="evidence"||view==="studio")&&<section className="studio-report-group"><h3>Evidence</h3>
          <ReportSection title={textSource?`Detected text · ${textSource}`:"Detected text"} hint={current?.regions?.length?current.regions.length+" regions · "+current.regions.filter(r=>r.text.trim().length>2).sort((a,b)=>(b.box[3]-b.box[1])-(a.box[3]-a.box[1])).slice(0,3).map(r=>r.text).join(" · "):"No text regions"} expanded={activeTab==="ocr"} onToggle={()=>setActiveTab(activeTab==="ocr"?"overview":"ocr")}>
            <div className="result-content studio-ocr">
              {current?.regions?.length?<><p>Select a line to highlight it on the image.</p><ul>{current.regions.map(region=><li key={region.id}><button onClick={()=>selectEvidence(region.id)} aria-pressed={selectedEvidence.includes(region.id)}><span>{region.text}</span>{current.text_source!=="pdf"&&<small>{Math.round(region.confidence*100)}% confidence</small>}</button></li>)}</ul></>:<p>{current?.ocr_error||"No text regions found."}</p>}
            </div>
          </ReportSection>
          {view==="evidence"&&<ReportSection title="All findings" hint={findings.length?supported+" supported · "+(findings.length-supported)+" to review":"No findings available"} expanded={activeTab==="findings"} onToggle={()=>setActiveTab(activeTab==="findings"?"overview":"findings")}><div className="result-content">{findings.length ? findings.map((f,i) => <details className="finding report-detail" key={i}><summary className="finding-head" onClick={()=>focusEvidence(f.evidence_ids)}><span className={`finding-status ${f.status}`}>{f.status.replaceAll("_"," ")}</span><b>{f.category}</b><small className="report-hint">{takeaway(f.observation)}</small></summary><p>{f.observation}</p>{f.color_evidence_review && <p><strong>Text-color evidence:</strong> {f.color_evidence_review.status.replaceAll("_"," ")} · {f.color_evidence_review.reason}</p>}{f.recommendation_review && <p><strong>Recommendation needs review:</strong> {f.recommendation_review.reason}</p>}<small>{f.interpretation}</small><ClaimReview verification={f.verification}/><RecommendationText text={f.recommendation} review={f.brand_recommendation_review} evidenceReview={f.recommendation_review}/><EvidenceLinks ids={f.evidence_ids} regionIds={regionIds} onEvidence={focusEvidence}/></details>) : <p className="muted-copy">No AI findings are available for this image.</p>}</div></ReportSection>}
          <ReportSection title="Image measurements" hint={current&&[current.image.width+" × "+current.image.height+" px",current.image.format,current.measurements.layout?.small_preview_regions?.length?current.measurements.layout.small_preview_regions.length+" key text regions to check":""].filter(Boolean).join(" · ")} expanded={activeTab==="details"} onToggle={()=>setActiveTab(activeTab==="details"?"overview":"details")}>{current&&<MeasuredDetails image={current.image} regions={current.regions} measurements={current.measurements} onEvidence={selectEvidence}/>}</ReportSection>
          {view==="evidence"&&<ReportSection title="Evidence-agent review" hint={current?.multi_agent?.review_status?.replaceAll("_"," ")} expanded={activeTab==="agents"} onToggle={()=>setActiveTab(activeTab==="agents"?"overview":"agents")}><AgentComparison result={current?.multi_agent}/></ReportSection>}
          </section>}
        </div>}</section></div>}

    </main></WorkspaceShell>;
}








function VisualBrief({cues,techniques,onEvidence}:{
  cues:Cue[]; techniques:Technique[]; onEvidence:(ids:string[])=>void;
}){
  const points=cues.slice(0,2).map((cue,i)=>({
    label:i===0?"Likely focus":"Also stands out",
    title:takeaway(cue.element).replace(/^headline:?[ ]*/i,"").replace(/^'(.+)'$/,"$1")||cue.element,
    detail:cue.visible_cues,
    ids:cue.evidence_ids,
  }));
  const technique=techniques.find(t=>t.name && t.observation);
  if(technique) points.push({
    label:"Technique",title:takeaway(technique.name),detail:technique.observation,ids:technique.evidence_ids
  });
  return <>{points.map(({label,title,detail,ids})=>
    <details className="point-detail" key={label}>
      <summary onClick={event=>{if(!event.currentTarget.parentElement?.hasAttribute("open")) onEvidence(ids);}}>
        <b>{label}</b> {title}
      </summary>
      <p>{detail}</p>
    </details>
  )}</>;
}
