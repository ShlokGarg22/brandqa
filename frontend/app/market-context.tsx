"use client";

import { companyUrl } from "./workspace-shell";
import { useState } from "react";
import {roleLabels, type CreativeRoles} from "./creative-cues";

type Signal = {label:string;count:number;evidence:{source_url:string;excerpt:string}[]};
export type MarketSnapshot = {brands:{id:string;name:string;market:string;records:number;analyzed:number;design_principles:Signal[];copy_signals:Signal[]}[];notice:string};
type Design = {areas:{items:{status:string;reference_status:string;principle_status:string;verification?:{verdict:string};principles:{name:string}[]}[]}[]};
type Match={id:string;competitor_id:string;name:string;url:string;captured_at:string|null;roles:CreativeRoles;matches:string[];missing:string[];different:string[];test_idea:string};
type PairFinding={theme:string;observation:string;verification?:{verdict:string}};

export function ComparableAds({api,brand,reportId,imageIndex,onEvidence}:{api:string;brand:string;reportId:string;imageIndex:number;onEvidence:(ids:string[])=>void}) {
  const [data,setData]=useState<{own_roles:CreativeRoles;matches:Match[]}|null>(null);
  const [error,setError]=useState("");
  const [busy,setBusy]=useState(false);
  const [index,setIndex]=useState(0);
  const [pair,setPair]=useState<{id:string;findings:PairFinding[]}|null>(null);
  const [pairBusy,setPairBusy]=useState(false);
  const [pairError,setPairError]=useState("");
  async function load(){
    setError("");setBusy(true);
    try{
      const response=await fetch(`${api}/api/reports/${encodeURIComponent(reportId)}/competitor-matches?image_index=${imageIndex}`);
      if(!response.ok)throw Error("Could not load competitor comparisons.");
      setData(await response.json());setIndex(0);
    }catch(err){setError(err instanceof Error?err.message:"Could not load competitor comparisons.");}
    finally{setBusy(false);}
  }
  const match=data?.matches[index];
  async function explain(){
    if(!match)return;
    setPairBusy(true);setPairError("");
    try{
      const response=await fetch(`${api}/api/reports/${encodeURIComponent(reportId)}/competitor-matches/${match.competitor_id}/${match.id}/review?image_index=${imageIndex}`,{method:"POST",signal:AbortSignal.timeout(90000)});
      if(!response.ok)throw Error("Visual comparison unavailable.");
      const result:{batches:{differences:PairFinding[]}[]}=await response.json();
      setPair({id:match.id,findings:result.batches.flatMap(b=>b.differences).filter(f=>f.verification?.verdict==="supported")});
    }catch(err){setPairError(err instanceof Error?err.message:"Visual comparison unavailable.");}
    finally{setPairBusy(false);}
  }
  return <section className="comparable-ads"><div className="product-claims-heading"><h3>Compare similar ads</h3>
    <button className="secondary-button" disabled={busy} onClick={()=>void load()}>{busy?"Finding matches…":data?"Refresh matches":"Find matches"}</button></div>
    {error&&<p role="alert" className="error">{error}</p>}
    {data&&!match&&<p>No captured competitor images match the known market and category. <a href={companyUrl("/competitors",brand)}>Open competitor library</a></p>}
    {match&&data&&<>
      <label>Compare with <select value={index} onChange={e=>setIndex(Number(e.target.value))}>{data.matches.map((m,i)=><option key={m.id} value={i}>{m.name} · {m.matches.length} matched fields</option>)}</select></label>
      <p>{match.matches.length?`Matched ${match.matches.join(", ")}.`:"No matching fields confirmed."}{match.missing.length?` Unknown ${match.missing.join(", ")}.`:""}{match.different.length?` Different ${match.different.join(", ")}.`:""}</p>
      <div className="comparable-images">
        <div><b>Your creative</b><img src={`${api}/api/reports/${reportId}/images/${imageIndex}`} alt="Your creative"/></div>
        <div><b>{match.name}</b><img src={`${api}/api/brands/${brand}/competitors/${match.competitor_id}/captures/${match.id}/image`} alt={`${match.name} captured creative`}/><a href={match.url} target="_blank" rel="noreferrer">Public source</a>{match.captured_at&&<small> · Captured {match.captured_at.slice(0,10)}</small>}</div>
      </div>
      <div className="comparable-roles">{(Object.entries(roleLabels) as [keyof CreativeRoles,string][]).map(([role,label])=>{
        const own=data.own_roles[role], other=match.roles[role];
        return <div key={role}><strong>{label}</strong><span>{own?<button className="evidence-button" onClick={()=>onEvidence(own.evidence_ids)}>{own.text}</button>:"Unclear"}</span><span>{other?.text||"Unclear"}{other?.source==="public listing"&&<small> · Public listing</small>}</span></div>;
      })}</div>
      <p><strong>Test idea </strong>{match.test_idea||"No evidence-backed difference across the reviewed fields yet."}</p>
      <button className="secondary-button" disabled={pairBusy} onClick={()=>void explain()}>{pairBusy?"Reviewing both images…":"Explain visual differences"}</button>
      {pairError&&<p role="alert">{pairError}</p>}
      {pair?.id===match.id&&(pair.findings.length?<ul>{pair.findings.slice(0,4).map((f,i)=><li key={i}><b>{f.theme} </b>{f.observation}</li>)}</ul>:<p>No visual differences passed evidence review.</p>)}
    </>}
  </section>;
}

export function MarketContext({snapshot,design,brand}:{snapshot?:MarketSnapshot;design?:Design;brand:string}) {
  const competitors=snapshot?.brands.filter(b=>b.records>0)||[];
  if(!competitors.length)return <div className="studio-context-empty"><p>{snapshot?"No reviewed competitor creatives were available when this report was created.":"This report predates competitor context. Run a new review to use current captures."}</p>{brand&&<a className="workspace-text-link" href={companyUrl("/competitors",brand)}>Open competitor library</a>}</div>;
  const own = new Set((design?.areas||[]).flatMap(a=>a.items.filter(i=>i.status==="observed"&&i.reference_status==="valid_references"&&i.principle_status==="valid_principles"&&i.verification?.verdict==="supported").flatMap(i=>i.principles.map(p=>p.name))));
  return <div className="market-context"><p>{snapshot?.notice}</p>{competitors.map(b=>{
    const shared=b.design_principles.filter(p=>own.has(p.label));
    const observed=b.design_principles.filter(p=>!own.has(p.label));
    return <article key={b.id}><h4>{b.name} · {b.market}</h4><p>{b.records} distinct public records, {b.analyzed} visually analyzed.</p>
      {!!shared.length&&<div><strong>Shared design approaches</strong><p>{shared.map(x=>x.label).join(", ")}</p></div>}
      {!!observed.length&&<div><strong>Approaches to inspect for new concepts</strong>{observed.slice(0,4).map(x=><details key={x.label}><summary>{x.label} ({x.count} records)</summary>{x.evidence.slice(0,2).map((e,i)=><p key={i}>{e.excerpt} <a href={e.source_url} target="_blank" rel="noreferrer">View source</a></p>)}</details>)}</div>}
      {!!b.copy_signals.length&&<p><strong>Observed competitor messaging</strong> {b.copy_signals.map(x=>x.label).join(", ")}</p>}
    </article>;
  })}<a className="workspace-text-link" href={companyUrl("/competitors",brand)}>Open competitor creative evidence</a></div>;
}
