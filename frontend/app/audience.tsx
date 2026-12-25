"use client";

import {RecommendationText, type RecommendationReview} from "./recommendation";

import {takeaway} from "./result-brief";
export type AudienceResult = {status: string; summary: string; notice: string; missing_fields: string[]; input: Record<string,string>; unknowns: string[]; findings: {brand_recommendation_review?:RecommendationReview;observation: string; audience_detail: string; interpretation: string; recommendation: string; validation: string; audience_fields: string[]; image_evidence_ids: string[]; reference_status: string}[]};

export function AudienceReview({result, onEvidence}: {result?: AudienceResult | null; onEvidence: (id: string) => void}) {
  if (!result) return <div className="strategy-empty"><b>No audience review in this report</b><p>Enter audience details in the campaign brief and analyze the creative again.</p></div>;
  return <div className="result-content strategy"><details className="point-detail"><summary>Audience context</summary><p>{result.summary}</p><p>{result.notice}</p>
    <div className="set-note"><b>Your audience inputs</b><p>Audience: {result.input.audience || 'Not provided'}</p><p>Needs: {result.input.audience_needs || 'Not provided'}</p><p>Interests: {result.input.audience_interests || 'Not provided'}</p><p>Source: {result.input.audience_source || 'Not provided'}</p></div></details>
    {result.findings.map((f, i) => <details className="point-detail" key={i}><summary>{takeaway(f.interpretation||f.observation)}</summary><span className="assessment-status">{f.reference_status.replaceAll('_',' ')}</span><p><strong>Visible in the creative</strong>{f.observation}</p><p><strong>Supplied audience detail</strong>{f.audience_detail}</p><p><strong>Possible connection · hypothesis</strong>{f.interpretation}</p><RecommendationText text={f.recommendation} review={f.brand_recommendation_review} validation={f.validation}/><div className="evidence">{f.audience_fields.map(id => <span key={id}>{id.replaceAll('_',' ')}</span>)}{f.image_evidence_ids.map(id => id.startsWith('T') ? <button className="evidence-button" key={id} onClick={() => onEvidence(id)}>{id}</button> : <span key={id}>{id}</span>)}</div></details>)}
    {result.unknowns.length > 0 && <div className="set-note"><b>What we don’t know</b>{result.unknowns.map((item,i) => <p key={i}>{item}</p>)}</div>}<p className="disclaimer">Reference checks only confirm that the IDs exist, not that the evidence supports the interpretation. Audience preferences require research or user testing.</p>
  </div>;
}

