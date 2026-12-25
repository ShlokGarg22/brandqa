"use client";

import { useEffect, useState } from "react";
import { ArrowRight, ArrowUpRight, FileImage, Plus } from "lucide-react";
import { API, companyUrl, reportViewUrl, WorkspaceShell } from "../workspace-shell";

type Company = {id:string;name:string;rules:Record<string,string>;logo_reference?:string;guideline_documents?:unknown[];company?:{industry?:string;description?:string;audience?:string;audience_needs?:string;website?:string;products?:string}};
type Saved = {id:string;name:string;created_at:string;image_count:number};
type Item = {id:string;status?:string;active?:boolean;capture_count?:number};

export default function OverviewPage() {
  const [profile,setProfile]=useState<Company>();
  const [reports,setReports]=useState<Saved[]>([]);
  const [counts,setCounts]=useState<Partial<Record<'websites'|'trends'|'campaigns'|'history'|'experiments'|'audits',number>>>({});
  const [error,setError]=useState("");
  const [loading,setLoading]=useState(true);
  useEffect(()=>{
    const id=new URLSearchParams(location.search).get("brand");
    if(!id){setError("Select a company to open its workspace.");setLoading(false);return;}
    const read=async(path:string)=>{const r=await fetch(API+path,{cache:"no-store"});if(!r.ok)throw Error("Could not load workspace data.");return r.json();};
    const base=`/api/brands/${encodeURIComponent(id)}`;
    read(base).then(async(p:Company)=>{
      setProfile(p);
      const reads=await Promise.allSettled([
        read(`/api/reports?brand_id=${encodeURIComponent(id)}`),read(`${base}/competitors/websites`),read(`${base}/trends`),read(`/api/monitoring?brand_id=${encodeURIComponent(id)}`),read(`${base}/history`),read(`${base}/impact`),read(`${base}/landing-audits`),
      ]);
      const value=(index:number)=>{const result=reads[index];return result.status==="fulfilled"?result.value:undefined;};
      setReports(value(0)||[]);
      setCounts({websites:value(1)===undefined?undefined:(value(1)?.benchmark?.findings?.length||0),
        trends:value(2)?.filter((x:Item)=>x.status==="ready").length,campaigns:value(3)?.length,
        history:value(4)?.length,experiments:value(5)?.length,audits:value(6)?.length});
      if(reads.some(result=>result.status==="rejected"))setError("Some workspace data could not be loaded. The available sections are below.");
    }).catch(e=>setError(e.message)).finally(()=>setLoading(false));
  },[]);
  if(loading&&!profile)return <div className="directory-loading">Loading your company…</div>;
  if(!profile)return <main className="standalone-error"><h1>Company workspace</h1><p role="alert">{error}</p><a className="secondary-button" href="/">Choose a company</a></main>;
  const id=profile.id;
  const ruleCount=Object.values(profile.rules||{}).filter(Boolean).length;
  const latest=reports[0];
  const status=(count:number|undefined,label:string,empty:string)=>count===undefined?"Status unavailable":count?`${count} ${label}${count===1?"":"s"}`:empty;
  const next=!ruleCount?{title:"Add approved guidelines",text:"Save the rules the next creative should follow.",href:companyUrl("/identity",id)}:
    !latest?{title:"Review your first creative",text:"Upload one asset and add the campaign goal and audience.",href:companyUrl("/",id)}:
    !counts.campaigns?{title:"Continue from the latest review",text:"Choose an evidence-backed change and check the revision before launch.",href:reportViewUrl("recommendations",id,latest.id)}:
    {title:"Check campaign performance",text:"Open alerts and link any flagged creative to its review.",href:companyUrl("/monitoring",id)};
  return <WorkspaceShell brand={id} name={profile.name} section="overview"><main className="overview-page">
    <div className="overview-heading"><div><h1>{profile.name}</h1>{profile.company?.industry&&<p>{profile.company.industry}</p>}</div><a className="workspace-primary" href={companyUrl("/",id)}><Plus size={18}/> New review</a></div>
    {error&&<p role="alert" className="error">{error}</p>}
    <section className="qa-next-step"><div><span>Next step</span><h2>{next.title}</h2><p>{next.text}</p></div><a className="workspace-primary" href={next.href}>Continue <ArrowRight size={16}/></a></section>
    <section className="qa-workflow" aria-label="Workspace workflow">
      {[
        {title:"Before launch",tasks:[["Brand guidelines","/identity",status(ruleCount,"configured rule area","Add approved rules")],["Audience context","/company",profile.company?.audience_needs?"Audience needs saved":"Add needs and source"],["Customer reviews","/reviews",profile.company?.website?"Read public feedback":"Add your website"],["Competitors","/competitors",status(counts.websites,"website finding","Find comparable products")],["Trends","/trends",status(counts.trends,"ready snapshot","Find a timely action")],["Landing audit","/landing-audit",status(counts.audits,"saved audit","Review your website")]]},
        {title:"During and after launch",tasks:[["History","/history",status(counts.history,"saved campaign","Import past results")],["Monitoring","/monitoring",status(counts.campaigns,"tracked campaign","Check results against targets")],["Impact & learning","/impact",status(counts.experiments,"saved experiment","Measure a revision")]]},
      ].map(stage=><div key={stage.title}><h2>{stage.title}</h2>{stage.tasks.map(([label,path,detail])=><a href={companyUrl(path,id)} key={path}><strong>{label}</strong><small>{detail}</small><ArrowRight size={15}/></a>)}</div>)}
    </section>
    <div className="overview-layout">
    <section className="overview-recent"><div className="overview-section-title"><h2>Recent reviews</h2></div>
    {reports.length?<div className="overview-report-grid">{reports.slice(0,4).map(r=><a href={`/?report=${encodeURIComponent(r.id)}`} key={r.id} className="overview-report"><div className="overview-report-art"><img src={`${API}/api/reports/${r.id}/images/0`} alt={r.name||"Saved creative"}/></div><div><strong>{r.name||"Creative review"}</strong><small>{new Date(r.created_at).toLocaleDateString()} · {r.image_count} creative{r.image_count===1?"":"s"}</small></div><ArrowUpRight size={19}/></a>)}</div>:<div className="overview-empty"><FileImage size={32}/><h3>Review your first creative</h3><p>Upload a creative to see brand checks and practical recommendations.</p><a href={companyUrl("/",id)} className="workspace-text-link">Start a review <ArrowRight size={16}/></a></div>}</section>
    <section className="company-info-preview">
      <div className="overview-section-title"><h2>Company information</h2><a className="workspace-text-link" href={companyUrl("/company",id)}>Edit</a></div>
      {profile.company?.description&&<p>{profile.company.description}</p>}
      <dl><div><dt>Website</dt><dd>{profile.company?.website||"Not provided"}</dd></div><div><dt>Products</dt><dd>{profile.company?.products||"Not provided"}</dd></div><div><dt>Audience</dt><dd>{profile.company?.audience||"Not provided"}</dd></div></dl>
      <div className="overview-shortcuts">
        <a href="/quality">Quality checks <ArrowRight size={15}/></a>
      </div>
    </section>
    </div>
  </main></WorkspaceShell>;
}

