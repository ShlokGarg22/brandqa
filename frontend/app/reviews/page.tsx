"use client";
import {useEffect,useState} from "react";
import {API,companyUrl,WorkspaceShell} from "../workspace-shell";
import "./reviews.css";

type Review={direct?:boolean;recent?:boolean;source?:number;rating?:number;title:string;topic:string;kind:string;url:string;date?:string;origin:string;quote:string};
type Result={insights?:Record<string,{text:string;sources:number[]}[]>;domain:string;checked:string;pages:number;items:Review[];failures:string[]};

export default function Reviews(){
  const [brand,setBrand]=useState("");
  const [name,setName]=useState("");
  const [site,setSite]=useState("");
  const [report,setReport]=useState<Result|null>(null);
  const [recent,setRecent]=useState(false);
  const [filter,setFilter]=useState("All");
  const [busy,setBusy]=useState(true);
  const [error,setError]=useState("");
  async function load(id:string, refresh:boolean, signal?:AbortSignal){
    setBusy(true);setError("");
    try{
      const base=API+"/api/brands/"+encodeURIComponent(id);
      const profile=await fetch(base,{cache:"no-store",signal});
      if(!profile.ok)throw Error("Open a saved company first.");
      const company=await profile.json();
      setName(company.name);setSite(company.company?.website||"");
      if(!company.company?.website)return;
      const read=async(method:string)=>{
        const response=await fetch(base+"/customer-voice",{method,cache:"no-store",signal});
        const value=await response.json();
        if(!response.ok)throw Error(value.detail||"Could not load reviews.");
        return value;
      };
      const result=refresh?await read("POST"):(await read("GET")??await read("POST"));
      setReport(result);setFilter("All");
    }catch(e){if(!signal?.aborted)setError(e instanceof Error?e.message:"Could not load reviews.");}
    finally{if(!signal?.aborted)setBusy(false);}
  }
  useEffect(()=>{
    const id=new URLSearchParams(location.search).get("brand")||"";
    setBrand(id);
    const controller=new AbortController();
    void load(id,false,controller.signal);
    return ()=>controller.abort();
  },[]);
  const all=report?.items||[];
  const items=all.filter(i=>!recent||i.recent);
  const direct=all.filter(i=>i.direct);
  return <WorkspaceShell brand={brand} name={name} section="context" subsection="reviews">
    <main className="overview-page voice">
      <div className="overview-heading"><div><h1>Customer reviews</h1><p>{site}</p></div>
        {site&&<button className="workspace-primary" disabled={busy} onClick={()=>load(brand,true)}>Refresh reviews</button>}
      </div>
      {busy&&<p role="status">Checking public reviews and Reddit discussions…</p>}
      {error&&<p role="alert">{error}</p>}
      {!busy&&!site&&<a href={companyUrl("/company",brand)}>Save your website in Company &amp; audience</a>}
      {report&&<>
        <p>{direct.length} public reviews and comments within 12 months · {all.length-direct.length} search excerpts · Checked {new Date(report.checked).toLocaleDateString()}</p>
        {report.failures.length>0&&<p>Source notes · {report.failures.join(", ")}</p>}
        {report.insights&&<section className="voice-insights">
          {Object.entries(report.insights).map(([key,points])=><article className="panel" key={key}>
            <h3>{key==="Improve"?"What "+name+" can improve":"What people "+key.toLowerCase()}</h3>
            {points.length?points.map((p,index)=><details key={index}><summary>{p.text}</summary>
              {p.sources.map(id=>{
                const i=all.find(item=>item.source===id);
                return i?<p key={id}>“{i.quote}” <a href={i.url} target="_blank" rel="noopener noreferrer">{i.origin} · {i.date} ↗</a></p>:null;
              })}
            </details>):<small>Too little direct evidence.</small>}
          </article>)}
        </section>}
        <h2>Review evidence</h2>
        <label><input type="checkbox" checked={recent} onChange={e=>{setRecent(e.target.checked);setFilter("All")}}/> Last 90 days with exact dates ({all.filter(i=>i.recent).length})</label>
        {!items.length?<p>No qualifying reviews for this selection.</p>:<>
          <div className="voice-options">{["All","Praise","Concern","Mixed","Question"].map(k=>{
            const count=items.filter(i=>k==="All"||i.kind===k).length;
            return count>0&&<button key={k} aria-pressed={filter===k} onClick={()=>setFilter(k)}>{k} · {count}</button>;
          })}</div>
          {items.filter(i=>filter==="All"||i.kind===filter).map(i=>
            <article className="panel" key={i.url+i.quote}>
              <small>{i.origin} · {i.date||"Date unknown"} · {i.kind}{i.rating?" · "+i.rating+"/5":""}{!i.direct?" · Search excerpt":""}</small>
              <h3>{i.topic}</h3>{i.direct&&<small>{i.title}</small>}
              <blockquote>“{i.quote}”</blockquote>
              <a target="_blank" rel="noopener noreferrer" href={i.url}>{i.origin==="Flipkart"?"Open product reviews":"Read original"} ↗</a>
            </article>)}
        </>}
        <small>Apify samples public Reddit comments and product reviews. Flipkart dates are approximate. Search excerpts may be older. This sample cannot establish purchase authenticity or overall brand sentiment.</small>
      </>}
    </main>
  </WorkspaceShell>;
}


