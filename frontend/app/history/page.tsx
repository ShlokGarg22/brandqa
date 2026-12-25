"use client";
import { WorkspaceShell } from "../workspace-shell";

import {useEffect,useState} from "react";
import {ArrowLeft,ArrowRight,FileUp,History,ImagePlus,ScanLine} from "lucide-react";
import {historicalMetrics, historicalImage, formatHistoricalMetric, metricName, type HistoricalCampaign, type HistoryContext} from "../historical-review";

const API=process.env.NEXT_PUBLIC_API_URL||"http://127.0.0.1:8000";
const initial:HistoryContext={name:"",objective:"",audience:"",channel:"",currency:"USD",metric:"ctr",sample_data:false};

export default function HistoryPage(){
  const [brand,setBrand]=useState("");
  const [brandName,setBrandName]=useState("");
  const [campaigns,setCampaigns]=useState<HistoricalCampaign[]>([]);
  const [context,setContext]=useState<HistoryContext>(initial);
  const [referenceBrief,setReferenceBrief]=useState<Pick<HistoryContext,"objective"|"audience"|"channel">>();
  const [images,setImages]=useState<File[]>([]);
  const [csv,setCsv]=useState<File|null>(null);
  const [ready,setReady]=useState(false);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [message,setMessage]=useState("");
  async function load(id:string){
    const response=await fetch(`${API}/api/brands/${encodeURIComponent(id)}/history`,{cache:"no-store"});
    if(!response.ok)throw Error("Could not load historical campaigns.");
    setCampaigns(await response.json());
  }
  useEffect(()=>{
    const id=new URLSearchParams(window.location.search).get("brand")||"";
    if(!id){setReady(true);return;}
    setBrand(id);
    (async()=>{try{const res=await fetch(`${API}/api/brands/${encodeURIComponent(id)}`);if(!res.ok)throw Error("Company workspace could not be found.");const company=await res.json();setBrandName(company.name);setContext({...initial,audience:company.company?.audience||""});await load(id);}catch(e){setError(e instanceof Error?e.message:"Could not load company.");}finally{setReady(true);}})();
  },[]);
  useEffect(()=>{
    if(!brand)return;
    let active=true;
    (async()=>{
      const list=await fetch(`${API}/api/reports?brand_id=${encodeURIComponent(brand)}`);
      if(!list.ok)return;
      const [latest]=await list.json();
      if(!latest?.id)return;
      const report=await fetch(`${API}/api/reports/${encodeURIComponent(latest.id)}`);
      if(!report.ok)return;
      const brief=(await report.json()).campaign_brief;
      if(active&&brief?.objective&&brief.audience&&brief.channel)setReferenceBrief({objective:brief.objective,audience:brief.audience,channel:brief.channel});
    })().catch(()=>{});
    return ()=>{active=false;};
  },[brand]);
  async function submit(e:React.FormEvent<HTMLFormElement>){
    e.preventDefault();if(!csv||!images.length)return;
    setBusy(true);setError("");setMessage("");
    try{const body=new FormData();body.append("context",JSON.stringify(context));body.append("csv_file",csv);images.forEach(file=>body.append("files",file));const res=await fetch(`${API}/api/brands/${encodeURIComponent(brand)}/history/import`,{method:"POST",body,signal:AbortSignal.timeout(600000)});const data=await res.json();if(!res.ok)throw Error(typeof data.detail==="string"?data.detail:"Could not import campaign.");await load(brand);setMessage(`${data.creatives.length} creatives saved with performance data.`);setImages([]);setCsv(null);}catch(e){setError(e instanceof Error?e.message:"Import failed.");}finally{setBusy(false);}
  }
  if(!ready)return <div className="directory-loading">Loading historical campaigns…</div>;
  if(!brand||!brandName)return <main className="container"><p>{error||"Choose a company to open its historical campaign library."}</p><a href="/" className="secondary-button">Companies</a></main>;
  return <WorkspaceShell brand={brand} name={brandName} section="history"><div className="app-shell review-app history-app">
    <main className="container history-container" id="library"><section className="review-title"><div><h1>Campaign history</h1><p>Find past creatives that match your campaign goal, audience, and placement.</p></div><a className="secondary-button" href={`/?brand=${encodeURIComponent(brand)}`}>Review creative <ArrowRight size={16}/></a></section>
      <div className="history-layout"><section className="panel history-import"><h2>Import campaign</h2><p>Import one campaign at a time. The CSV creative name must match each image filename.</p>{referenceBrief&&<details><summary>Use the latest review’s campaign context</summary><p>{referenceBrief.objective} · {referenceBrief.audience} · {referenceBrief.channel}</p><button className="secondary-button" type="button" disabled={busy} onClick={()=>setContext(current=>({...current,...referenceBrief}))}>Apply matching context</button></details>}<form onSubmit={submit}>
        <label>Campaign name<input required value={context.name} onChange={e=>setContext({...context,name:e.target.value})} placeholder="Spring launch"/></label>
        <label>Objective<input required value={context.objective} onChange={e=>setContext({...context,objective:e.target.value})} placeholder="Drive collection visits"/></label>
        <label>Audience<input required value={context.audience} onChange={e=>setContext({...context,audience:e.target.value})} placeholder="Weekend hikers"/></label>
        <label>Channel or placement<input required value={context.channel} onChange={e=>setContext({...context,channel:e.target.value})} placeholder="Instagram feed"/></label>
        <div className="history-form-row"><label>Primary KPI<select value={context.metric} onChange={e=>setContext({...context,metric:e.target.value})}>{historicalMetrics.map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></label><label>Currency<input required pattern="[A-Z]{3}" maxLength={3} value={context.currency} onChange={e=>setContext({...context,currency:e.target.value.toUpperCase()})}/></label></div>
        <label className="history-file"><ImagePlus size={21}/><span><b>{images.length?`${images.length} images selected`:"Select historical creatives"}</b><small>PNG, JPEG or WebP · up to 20 images</small></span><input type="file" accept="image/png,image/jpeg,image/webp" multiple onChange={e=>{setImages(Array.from(e.target.files||[])); e.target.value="";}}/></label>
        {images.length>0&&<p className="history-filenames">{images.map(f=>f.name).join(", ")}</p>}
        <label className="history-file"><FileUp size={21}/><span><b>{csv?csv.name:"Select performance CSV"}</b><small>One row per creative per day</small></span><input type="file" accept=".csv,text/csv" onChange={e=>{setCsv(e.target.files?.[0]||null);e.target.value="";}}/></label>
        <a href="/history-sample.csv" download className="link-button">Download sample CSV ↓</a>
        <label className="history-checkbox"><input type="checkbox" checked={context.sample_data} onChange={e=>setContext({...context,sample_data:e.target.checked})}/> This is simulated sample data</label>
        {error&&<p className="error" role="alert">{error}</p>}{message&&<p className="history-success" role="status">{message}</p>}
        <button className="primary history-submit" disabled={busy||!csv||!images.length} type="submit">{busy?"Importing images and calculating performance…":"Save campaign"}</button>
      </form></section>
      <section className="history-library"><h2>Saved campaigns <small>{campaigns.length}</small></h2>{campaigns.length>0&&<p className="score-note">Open a past campaign and choose Review new creative with this context to use its matched results.</p>}{!campaigns.length&&<div className="panel history-empty"><History size={32}/><b>No historical campaigns yet</b><p>Import a set of creatives and their matching performance data to get started.</p></div>}{campaigns.map(c=><article className="panel history-campaign" key={c.id}><div className="history-campaign-head"><div><h3>{c.context.name}</h3><p>{c.context.channel} · {c.context.audience}</p><small>{c.date_start} to {c.date_end} · {c.creatives.length} creatives</small></div>{c.context.sample_data&&<span className="historical-sample">Sample data</span>}</div><div className="history-kpis">{["ctr","cpa","roas"].map(metric=><div key={metric}><span>{metricName(metric)}</span><b>{formatHistoricalMetric(c.totals[metric],metric,c.context.currency)}</b></div>)}</div><details><summary>View {c.creatives.length} creatives and their results</summary><div className="history-campaign-images">{c.creatives.map(creative=><article key={creative.id}><a href={historicalImage(API,brand,c.id,creative.id)} target="_blank" rel="noreferrer"><img src={historicalImage(API,brand,c.id,creative.id)} alt={creative.name}/></a><b>{creative.name}</b><span>{metricName(c.context.metric)} · {formatHistoricalMetric(creative.metrics[c.context.metric],c.context.metric,c.context.currency)}</span><small>{creative.metrics.impressions?.toLocaleString()} impressions · {creative.measurements.detected_words??"Unknown"} detected words</small></article>)}</div></details><a href={`/?brand=${encodeURIComponent(brand)}&historical_campaign=${encodeURIComponent(c.id)}`} className="secondary-button">Review new creative with this context <ArrowRight size={15}/></a></article>)}</section></div>
    </main></div></WorkspaceShell>;
}
