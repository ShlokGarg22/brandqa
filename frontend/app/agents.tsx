"use client";
import type {BrandResult} from './brand';
import type {AudienceResult} from './audience';

type Verdict = {verdict: string; reason: string};
type ReviewedBrand = Omit<BrandResult, 'checks'> & {checks: (BrandResult['checks'][number] & {draft_status?: string; evidence_review?: Verdict; face_evidence_review?: {status: string; reason: string; visible_details: string}; text_evidence_review?: {status: string; reason: string; evidence_ids: string[]}; color_evidence_review?: {status: string; reason: string; region_id?: string}})[]};
type ReviewedAudience = Omit<AudienceResult, 'findings'> & {findings: (AudienceResult['findings'][number] & {evidence_review?: Verdict; review_required?: boolean})[]};
export type AgentResult = {review_status: string; flagged: string[]; notice: string; brand: ReviewedBrand | null; audience: ReviewedAudience | null};

export function AgentComparison({result}: {result?: AgentResult | null}) {
  if (!result) return <div className="strategy-empty"><b>No workflow comparison in this report</b><p>Enable the evidence-agent comparison before analyzing. Add brand rules or audience needs for it to review.</p></div>;
  const checks = result.brand?.checks.filter(c => c.evidence_review) || [];
  const findings = result.audience?.findings || [];
  return <div className="result-content strategy"><div className="strategy-intro"><span className="small-label">SPECIALISTS + EVIDENCE REVIEW</span><h4>Pipeline comparison</h4><p>{result.flagged.length} findings flagged for review · evidence agent: {result.review_status.replaceAll('_',' ')}</p><p>{result.notice}</p></div>
    <div className="attention-notice">Baseline and agent results use the same original findings. The extra reviewer can flag issues, but it does not establish accuracy or change the original report.</div>
    <div className="section-title"><div><span className="small-label">BRAND SPECIALIST</span><h4>Rule assessments</h4></div></div>
    {checks.length ? checks.map(c => <article className="technique-card" key={c.area}><div className="technique-title"><b>{c.area.replaceAll('_',' ')}</b></div><p><strong>Rule</strong>{c.rule}</p><p><strong>Visible observation</strong>{c.observation}</p><p><strong>Current pipeline</strong>{(c.draft_status || c.status).replaceAll('_',' ')}</p><p><strong>Evidence agent</strong>{c.evidence_review?.verdict.replaceAll('_',' ')} · {c.evidence_review?.reason}</p>{c.face_evidence_review && <p><strong>Focused face review</strong>{c.face_evidence_review.status.replaceAll('_',' ')} · {c.face_evidence_review.reason}</p>}{c.text_evidence_review && <p><strong>Focused text check</strong>{c.text_evidence_review.status.replaceAll("_"," ")} · {c.text_evidence_review.reason} {c.text_evidence_review.evidence_ids.join(", ")}</p>}{c.color_evidence_review && <p><strong>Text-color pixels</strong>{c.color_evidence_review.status} · {c.color_evidence_review.reason} {c.color_evidence_review.region_id}</p>}<p><strong>After coordination</strong>{c.status.replaceAll('_',' ')}</p></article>) : <p className="muted-copy">No scorable brand checks were available for the evidence agent.</p>}
    <div className="section-title"><div><span className="small-label">AUDIENCE SPECIALIST</span><h4>Audience hypotheses</h4></div></div>
    {findings.length ? findings.map((f, i) => <article className="technique-card" key={i}><p><strong>Current pipeline</strong>{f.observation} · {f.interpretation}</p><p><strong>Evidence agent</strong>{f.evidence_review?.verdict.replaceAll('_',' ') || 'unavailable'} · {f.evidence_review?.reason}</p><p><strong>After coordination</strong>{f.review_required ? 'Needs human review' : 'Evidence reviewer found support; still a hypothesis'}</p></article>) : <p className="muted-copy">No audience findings were available. Add an audience and a need or interest.</p>}
  </div>;
}
