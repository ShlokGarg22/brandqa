"use client";

import {takeaway} from "./result-brief";
import {ChevronDown, CheckCircle2, AlertCircle} from "lucide-react";
import type {ReactNode} from "react";
import {RecommendationReview} from "./recommendation";

export type ResearchSource = {id:string; name:string; definition:string; guidance?:string; validation?:string; caution:string; source_title:string; source_url:string};
export type Evidence = {category: string; observation?: string; issue?: string; change?: string; reason?: string; validation?: string; evidence_ids: string[]; priority?:string; method?:string; expected_benefit?:string; principles?:ResearchSource[]};
export type Conclusion = {headline: string; readiness?:string; review_count?: number; blocked_count?:number; strengths: Evidence[]; next_steps: Evidence[]; review_steps?:Evidence[]};
type BrandCheck = {area: string; status: string; rule: string; reason: string; observation?:string; evidence_ids:string[]};
type HeldFinding = {category:string; recommendation:string; brand_recommendation_review?:RecommendationReview; recommendation_review?:{status:string;reason:string}; evidence_ids:string[]};

export function EvidenceLinks({ids, regionIds, onEvidence}: {ids:string[];regionIds:string[];onEvidence:(ids:string[])=>void}) {
  const local = [...new Set(ids)].filter(id=>regionIds.includes(id));
  return <div className="review-evidence">
    {local.length>1&&<button type="button" onClick={()=>onEvidence(local)}>Highlight all</button>}
    {[...new Set(ids)].map(id => regionIds.includes(id)
      ? <button type="button" key={id} onClick={()=>onEvidence([id])}>Highlight {id==="L1"?"logo":id}</button>
      : <span key={id}>{id === "IMAGE" ? "Full creative" : id}</span>)}
  </div>;
}

export function ReviewOverview({summary, conclusion, checks, held, onEvidence, regionIds, actions}: {
  summary?:string; conclusion?:Conclusion; checks?:BrandCheck[]; held:HeldFinding[]; onEvidence:(ids:string[])=>void; regionIds:string[]; actions?:ReactNode;
}) {
  const steps = conclusion?.next_steps || [];
  const strengths = conclusion?.strengths || [];
  const failed = checks?.filter(check=>check.status==="fail") || [];
  const pending = checks?.filter(check=>check.status==="needs_review") || [];
  const needsChanges = failed.length>0 || steps.length>0;
  const headline = conclusion?.headline || (failed.length ? "Resolve brand guideline violations"
    : steps.length ? "Review " + steps[0].category.toLowerCase()
    : pending.length || conclusion?.review_count || held.length ? "Resolve the remaining review items"
    : summary ? "Complete the final review" : "Creative measurements available");
  const focus = (ids:string[]) => {const local=ids.filter(id=>regionIds.includes(id));if(local.length)onEvidence(local);};
  return <div className="review-overview">
    <section className="review-verdict">
      <span className="review-verdict-label">{needsChanges?"Changes recommended":conclusion?.readiness==="review_complete"?"Final review required":"Needs review"}</span>
      <h2>{headline}</h2>
      {summary&&<details className="point-detail"><summary>{takeaway(summary)}</summary><p>{summary}</p></details>}
      <div className="review-counts">
        <span>{steps.length} suggested changes</span><span>{strengths.length} strengths</span>
        {failed.length>0&&<span className="review-warn">{failed.length} brand rule failures</span>}
        {pending.length>0&&<span>{pending.length} brand checks need review</span>}
      </div>
    </section>
    {actions}
    <section className="review-section">
      <h3>What to improve</h3>
      {steps.length ? steps.map((step,index)=><details className="review-accordion" key={index}>
        <summary onClick={()=>focus(step.evidence_ids)}><AlertCircle size={20}/><span>{takeaway(step.change)||step.category}<small>{step.priority&&step.priority!=="Creative improvement"?step.priority+" · ":""}{step.category}</small></span><ChevronDown size={18}/></summary>
        <div className="review-expanded">{step.change&&<p><b>Change</b>{step.change}</p>}{step.issue&&<p><b>Issue</b>{step.issue}</p>}
          {step.reason&&<p><b>Why it matters</b>{step.reason}</p>}{step.expected_benefit&&<p><b>Expected benefit to test</b>{step.expected_benefit}</p>}{step.validation&&<p><b>How to check the revision</b>{step.validation}</p>}
          {!!step.principles?.length&&<div className="recommendation-research"><b>Research behind this change</b>{step.principles.map(source=><details className="principle-source" key={source.id}><summary>{source.name}</summary><p>{source.guidance||source.definition}</p><p>{source.caution}</p><a href={source.source_url} target="_blank" rel="noreferrer">{source.source_title} ↗</a></details>)}</div>}
          {step.method&&<small>Evidence method · {step.method}</small>}
          <EvidenceLinks ids={step.evidence_ids} regionIds={regionIds} onEvidence={onEvidence}/>
        </div>
      </details>) : <p className="review-muted">{summary?"No actionable changes with usable evidence and brand checks were returned.":"Suggested changes appear after analysis."}</p>}
      {!!conclusion?.review_steps?.length&&<div className="review-section"><h3>Verify before revising</h3>{conclusion.review_steps.map((step,index)=><details className="review-accordion" key={index}>
        <summary onClick={()=>focus(step.evidence_ids)}><AlertCircle size={20}/><span>{step.category}<small>{takeaway(step.change||step.issue)||"Needs approval"}</small></span><ChevronDown size={18}/></summary>
        <div className="review-expanded"><p><b>Measured observation</b>{step.issue}</p><p><b>Next check</b>{step.change}</p><p><b>Reason for review</b>{step.reason}</p>
          {!!step.principles?.length&&step.principles.map(source=><a key={source.id} href={source.source_url} target="_blank" rel="noreferrer">{source.name} · {source.source_title} ↗</a>)}
          <EvidenceLinks ids={step.evidence_ids} regionIds={regionIds} onEvidence={onEvidence}/></div>
      </details>)}</div>}
      {failed.map(check=><details className="review-accordion" key={check.area}><summary onClick={()=>focus(check.evidence_ids)}><AlertCircle size={20}/><span>Review {check.area.replaceAll("_"," ")} rule<small>{takeaway(check.observation||check.reason)}</small></span><ChevronDown size={18}/></summary><div className="review-expanded"><p><b>Rule</b>{check.rule}</p><p><b>Finding</b>{check.observation||check.reason}</p>{check.observation&&<p><b>Next check</b>{check.reason}</p>}<EvidenceLinks ids={check.evidence_ids} regionIds={regionIds} onEvidence={onEvidence}/></div></details>)}
      {pending.map(check=><details className="review-accordion" key={`pending-${check.area}`}><summary><AlertCircle size={20}/><span>Verify {check.area.replaceAll("_"," ")}<small>{takeaway(check.reason)}</small></span><ChevronDown size={18}/></summary><div className="review-expanded"><p><b>Rule</b>{check.rule}</p><p><b>Reason for review</b>{check.reason}</p><EvidenceLinks ids={check.evidence_ids} regionIds={regionIds} onEvidence={onEvidence}/></div></details>)}
      {held.length>0&&<details className="review-accordion held-recommendation"><summary><AlertCircle size={20}/><span>{held.length} recommendations held for review</span><ChevronDown size={18}/></summary><div className="review-expanded">{held.map((finding,i)=><div key={i}><p><b>{finding.category}</b>{finding.brand_recommendation_review?.reason || finding.recommendation_review?.reason}</p><EvidenceLinks ids={finding.evidence_ids} regionIds={regionIds} onEvidence={onEvidence}/></div>)}</div></details>}
    </section>
    <section className="review-section review-strengths"><h3>What works</h3>
      {strengths.length ? strengths.map((item,index)=><details className="review-accordion" key={index}><summary><CheckCircle2 size={20}/><span>{item.category}<small>{takeaway(item.observation)}</small></span><ChevronDown size={18}/></summary><div className="review-expanded"><p>{item.observation}</p><EvidenceLinks ids={item.evidence_ids} regionIds={regionIds} onEvidence={onEvidence}/></div></details>) : <p className="review-muted">No evidence-linked strengths were returned.</p>}
    </section>
  </div>;
}


