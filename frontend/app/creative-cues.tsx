"use client";

export const roleLabels = {hook:"Hook", product:"Product", proof:"Supporting claim", cta:"Call to action"};
export type CreativeRole = {text:string; evidence_ids:string[]; source:string};
export type CreativeRoles = Partial<Record<keyof typeof roleLabels,CreativeRole>>;
export type CreativeReview = {roles:CreativeRoles; preview_width:number;
  largest_text?:{text:string;evidence_ids:string[];preview_px:number}|null;
  readability?:{text:string;evidence_ids:string[];reason:string;edit:string}|null};

export function CreativeCues({review,onEvidence}:{review:CreativeReview;onEvidence:(ids:string[])=>void}) {
  const rows=Object.entries(roleLabels) as [keyof typeof roleLabels,string][];
  return <details className="creative-cues">
    <summary>Visual evidence · Inspect text and layout</summary>
    {review.largest_text&&<p><button className="evidence-button" onClick={()=>onEvidence(review.largest_text!.evidence_ids)}>Largest detected text</button> {review.largest_text.text}</p>}
    <dl>{rows.map(([role,label])=>{const item=review.roles[role];return <div key={role}>
      <dt>{label}</dt><dd>{item?<button className="evidence-button" onClick={()=>onEvidence(item.evidence_ids)}>{item.text}</button>:"Unclear"}</dd>
    </div>})}</dl>
    {review.readability&&<div className="creative-cue-edit"><strong>First edit to check</strong>
      <p><button className="evidence-button" onClick={()=>onEvidence(review.readability!.evidence_ids)}>{review.readability.text}</button> {review.readability.reason}</p>
      <p>{review.readability.edit}</p>
    </div>}
  </details>;
}

