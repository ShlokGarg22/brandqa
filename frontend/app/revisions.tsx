"use client";

import {useState} from "react";
import {API} from "./workspace-shell";
import type {Evidence} from "./review-overview";

export type RevisionPlan={step_index:number;change:string;category:string;reason:string;validation:string;evidence_ids:string[]};
export type RevisionReview={status:"implemented"|"needs_work";note:string};
export type RevisionText={status:"available"|"unavailable";added:string[];removed:string[]};

async function put<T>(url:string,body:unknown):Promise<T> {
  const response=await fetch(`${API}${url}`,{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
  const data=await response.json();
  if(!response.ok)throw Error(typeof data.detail==="string"?data.detail:"Could not save the revision.");
  return data;
}

export function PlanChange({brand,report,image,steps,initial}:{brand:string;report:string;image:number;steps:Evidence[];initial?:RevisionPlan}) {
  const [plan,setPlan]=useState(initial);
  const [selection,setSelection]=useState(initial?.step_index??0);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const choices=steps.map((step,index)=>({step,index})).filter(({step})=>step.change&&step.evidence_ids.length);
  const selected=choices.some(item=>item.index===selection)?selection:choices[0]?.index;
  async function save(event:React.FormEvent){
    event.preventDefault();setBusy(true);setError("");
    try{setPlan(await put<RevisionPlan>(`/api/reports/${encodeURIComponent(report)}/revision-plan`,{image_index:image,step_index:selected}));}
    catch(failure){setError(failure instanceof Error?failure.message:"Could not save the change.");}
    finally{setBusy(false);}
  }
  if(!choices.length&&!plan)return null;
  return <details className="qa-action-panel point-detail"><summary>Plan a revision</summary>
    {choices.length>0&&<form onSubmit={save}>
      <label>Change to test<select value={selected} onChange={event=>setSelection(Number(event.target.value))} disabled={busy}>
        {choices.map(({step,index})=><option value={index} key={index}>{step.change}</option>)}
      </select></label>
      <button type="submit" className="secondary-button" disabled={busy}>{busy?"Saving…":"Save planned change"}</button>
    </form>}
    {error&&<p role="alert">{error}</p>}
    {plan&&<div><strong>Saved change</strong><p>{plan.change}</p><a className="workspace-text-link" href={`/?${new URLSearchParams({brand,revision_of:report,revision_image:String(image)})}`}>Upload revised creative</a></div>}
  </details>;
}

export function VerifyRevision({brand,report,original,originalImage,plan,text,duplicate,initial}:{brand:string;report:string;original:string;originalImage:number;plan:RevisionPlan;text?:RevisionText;duplicate:boolean;initial?:RevisionReview}) {
  const [review,setReview]=useState(initial);
  const [note,setNote]=useState(initial?.note||"");
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  async function save(status:RevisionReview["status"]){
    setError("");setBusy(true);
    try{setReview(await put<RevisionReview>(`/api/reports/${encodeURIComponent(report)}/revision-review`,{status,note}));}
    catch(failure){setError(failure instanceof Error?failure.message:"Could not save the review.");}
    finally{setBusy(false);}
  }
  return <section className="qa-action-panel">
    <h3>Check the planned change</h3><p>{plan.change}</p>
    {plan.validation&&<p><strong>Check</strong> {plan.validation}</p>}
    {duplicate?<p role="status">The uploaded image is identical to the original.</p>:text?.status==="available"?<details><summary>Detected text differences</summary>
      <p><strong>Added</strong> {text.added.length?text.added.join(" · "):"None detected"}</p>
      <p><strong>Removed</strong> {text.removed.length?text.removed.join(" · "):"None detected"}</p>
    </details>:<p>Inspect both images to check the revision. Reliable text comparison is unavailable.</p>}
    <label>Review note<textarea maxLength={1000} value={note} onChange={event=>setNote(event.target.value)} rows={2}/></label>
    <div className="qa-action-buttons"><button className="secondary-button" disabled={busy||duplicate} onClick={()=>void save("implemented")}>Mark implemented</button><button className="secondary-button" disabled={busy} onClick={()=>void save("needs_work")}>Needs more work</button></div>
    {error&&<p role="alert">{error}</p>}
    {review&&<p role="status">{review.status==="implemented"?"Implementation confirmed by reviewer":"Revision needs more work"}</p>}
    {review?.status==="implemented"&&<a className="workspace-text-link" href={`/impact?${new URLSearchParams({brand,control:original,image:String(originalImage),variant:report,variant_image:"0",change:plan.change})}`}>Measure the change in Impact</a>}
  </section>;
}

