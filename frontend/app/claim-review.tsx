"use client";

import {useState, type FormEvent} from "react";

type Claim = {text:string; status:"verified"|"mismatch"|"needs_review"; reason:string; source_quote:string; evidence_ids:string[]};
export type ProductClaimReview = {status:Claim["status"]; claims:Claim[]; source_url:string; source_variant:string; reason:string};
const labels = {verified:"Verified",mismatch:"Mismatch",needs_review:"Needs review"};

export function ProductClaimPanel({review, onCheck, onEvidence, evidenceUrl}:{
  review?:ProductClaimReview;
  onCheck?:(url:string)=>Promise<void>;
  onEvidence:(ids:string[])=>void;
  evidenceUrl?:string;
}) {
  const [source,setSource]=useState(review?.source_url||"");
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  async function submit(event:FormEvent) {
    event.preventDefault();
    if(!onCheck)return;
    setBusy(true);
    setError("");
    try { await onCheck(source.trim()); }
    catch(err){setError(err instanceof Error?err.message:"Could not check the product claims.");}
    finally {setBusy(false);}
  }
  return <section className="product-claims">
    <div className="product-claims-heading"><h3>Product claims</h3>{review&&<span className="status-pill">{labels[review.status]}</span>}</div>
    {onCheck?<form onSubmit={submit}>
      <label>Official product URL<input type="url" placeholder="https://…/products/…?variant=…" value={source} onChange={e=>setSource(e.target.value)} disabled={busy}/></label>
      <button type="submit" className="secondary-button" disabled={busy}>{busy?"Checking product page…":"Check claims"}</button>
    </form>:evidenceUrl&&<a className="workspace-text-link" href={evidenceUrl}>{review?"Open claim evidence":"Check claims in Evidence"}</a>}
    {error&&<p className="error" role="alert">{error}</p>}
    {!review&&onCheck&&<p>Choose the exact size and flavor on the official product page, then paste its URL.</p>}
    {review?.reason&&<p>{review.reason}</p>}
    {review?.source_variant&&<p>Source variant <strong>{review.source_variant}</strong></p>}
    {review?.claims.map((claim,i)=><details key={i} open={claim.status==="mismatch"||undefined}>
      <summary><strong>{claim.text}</strong> <span>{labels[claim.status]}</span></summary>
      <p>{claim.reason}</p>
      {claim.source_quote&&<blockquote>{claim.source_quote}</blockquote>}
      <div className="product-claims-actions"><button className="evidence-button" onClick={()=>onEvidence(claim.evidence_ids)}>Highlight artwork text</button>
      {claim.source_quote&&review.source_url&&<a className="workspace-text-link" href={review.source_url} target="_blank" rel="noreferrer">Open source</a>}</div>
    </details>)}
  </section>;
}
