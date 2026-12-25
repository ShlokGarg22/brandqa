"use client";

import {useEffect, useState, type FormEvent} from "react";
import {InstagramResults,type ProfileTracking} from "../trends/instagram-results";
import {brief} from "../result-brief";
import {API, companyUrl} from "../workspace-shell";

type Company = {website?:string;industry?:string;products?:string};
type Candidate = {instagram?:string;id:string;name:string;url:string;website:string;relationship:"direct"|"substitute";reason:string;quote:string};
type Evidence = {url:string;quote:string;brand_id:string;page_id:string};
type Benchmark = {
  brands:{id:string;name:string;website:string;url?:string}[];
  pages:{id:string;brand_id:string;url:string;title:string;kind:string}[];
  findings:{brand_id:string;dimension:string;observation:string;evidence:Evidence}[];
  recommendations:{title:string;change:string;validation:string;evidence:Evidence[]}[];
  issues:{brand_id:string;kind:string;url:string}[];
  review_error:string;
};
type Research = {instagram_profiles?:ProfileTracking;id:string;scope:{category:string;market:string};candidates:Candidate[];company_pages?:{url:string;title:string}[];issues:string[];benchmark?:Benchmark};
const dimensions = {positioning:"Positioning",offer:"Product or offer",proof:"Proof",clarity:"Clarity",next_step:"Next step"};

async function request<T>(url:string, body?:unknown):Promise<T> {
  const response=await fetch(url, body===undefined?{cache:"no-store"}:{
    method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body), signal:AbortSignal.timeout(180_000),
  });
  const data=await response.json();
  if(!response.ok)throw Error(typeof data.detail==="string"?data.detail:"Could not complete the request.");
  return data;
}

export function WebsiteBenchmark({brand,company,onUpdate}:{brand:string;company:Company;onUpdate:()=>Promise<void>}) {
  const base=`${API}/api/brands/${encodeURIComponent(brand)}/competitors/websites`;
  const [category,setCategory]=useState(company.products?.split(/[,;\n]/)[0]?.trim()||company.industry||"");
  const [market,setMarket]=useState(/\.in(?:[/:]|$)/i.test(company.website||"")?"India":"Global");
  const [research,setResearch]=useState<Research|null>(null);
  const [selected,setSelected]=useState<string[]>([]);
  const [companyPage,setCompanyPage]=useState("");
  const [busy,setBusy]=useState("Loading website research…");
  const [error,setError]=useState("");
  const benchmark=research?.benchmark;

  useEffect(()=>{
    let active=true;
    request<Research|null>(base).then(saved=>{
      if(!active||!saved)return;
      setResearch(saved);setCategory(saved.scope.category);setMarket(saved.scope.market);
      setCompanyPage(saved.benchmark?.brands.find(item=>item.id==="own")?.url||saved.company_pages?.[0]?.url||"");
      setSelected(saved.benchmark?.brands.filter(item=>item.id!=="own").map(item=>item.id)||saved.candidates.slice(0,2).map(item=>item.id));
    }).catch(failure=>{if(active)setError(failure.message);}).finally(()=>{if(active)setBusy("");});
    return ()=>{active=false;};
  },[base]);

  async function discover(event:FormEvent<HTMLFormElement>) {
    event.preventDefault();setError("");setBusy("Finding competitors and checking recent Instagram posts…");
    try {
      const result=await request<Research>(base,{category,market});
      void onUpdate().catch(()=>setError("Refresh the page to reload the watchlist."));
      setResearch(result);setCategory(result.scope.category);setSelected(result.candidates.slice(0,2).map(item=>item.id));
      setCompanyPage(result.company_pages?.[0]?.url||"");
    } catch(failure) {setError(failure instanceof Error?failure.message:"Could not find competitors.");}
    finally {setBusy("");}
  }

  async function compare() {
    if(!research||!selected.length)return;
    setError("");setBusy("Reading selected websites and checking the evidence…");
    try {setResearch(await request<Research>(`${base}/${research.id}/benchmark`,{candidate_ids:selected,company_page:companyPage}));}
    catch(failure) {setError(failure instanceof Error?failure.message:"Could not compare websites.");}
    finally {setBusy("");}
  }

  return <section className="website-benchmark" aria-label="Website competitor benchmark">
    <div className="panel website-benchmark-panel">
      <h2>Find competitors from your website</h2>
      {company.website?<>
        <p>{company.website}</p>
        <small>Automatically tracks up to three matching Instagram accounts linked from official websites.</small>
        <form className="website-benchmark-form" onSubmit={discover}>
          <label>Product or category<input maxLength={120} placeholder="Infer from website" value={category} onChange={event=>setCategory(event.target.value)}/></label>
          <label>Market<input required maxLength={80} value={market} onChange={event=>setMarket(event.target.value)}/></label>
          <button className="primary" disabled={!!busy}>Find competitors</button>
        </form>
      </>:<p>Save your website under <a href={companyUrl("/company",brand)}>Company information</a> to get started.</p>}
      {busy&&<p role="status">{busy}</p>}{error&&<p role="alert" className="monitor-error">{error}</p>}
    </div>
    {research&&<section className="panel website-benchmark-panel">
      <h2>Comparable brands</h2>
      {research.issues.map(issue=><p key={issue} className="score-note">{issue}</p>)}
      {research.candidates.length?<>
        <p>Select up to three brands for {research.scope.category} in {research.scope.market}.</p>
        {!!research.company_pages?.length&&<label className="qa-select-field">Your comparison page<select value={companyPage} disabled={!!busy} onChange={event=>setCompanyPage(event.target.value)}>{research.company_pages.map(page=><option value={page.url} key={page.url}>{page.title}</option>)}</select></label>}
        <div className="website-candidates">{research.candidates.map(candidate=><article key={candidate.id}>
          <label><input type="checkbox" checked={selected.includes(candidate.id)} disabled={!!busy||(!selected.includes(candidate.id)&&selected.length>=3)} onChange={event=>setSelected(current=>event.target.checked?[...current,candidate.id]:current.filter(id=>id!==candidate.id))}/><strong>{candidate.name}</strong></label>
          <small>{candidate.relationship==="direct"?"Direct competitor":"Substitute"}</small>
          {candidate.instagram&&<a href={`https://www.instagram.com/${candidate.instagram}/`} target="_blank" rel="noreferrer">@{candidate.instagram} ↗</a>}
          <details><summary>Why this brand?</summary><p>{candidate.reason}</p><blockquote>{candidate.quote}</blockquote><a href={candidate.url} target="_blank" rel="noreferrer">Open source</a></details>
        </article>)}</div>
        <button className="primary" type="button" disabled={!!busy||!selected.length} onClick={()=>void compare()}>Compare websites</button>
      </>:<p>No comparable brand-owned page was found. Try a broader product category.</p>}
    </section>}
    {benchmark&&<BenchmarkResults benchmark={benchmark}/>}
    {research?.instagram_profiles&&<div className="panel website-benchmark-panel"><InstagramResults data={research.instagram_profiles}/></div>}
  </section>;
}


export function BenchmarkResults({benchmark}:{benchmark:Benchmark}){
  return <section className="panel website-benchmark-panel" aria-label="Website comparison results">
      <h2>Website comparison</h2>
      {benchmark.review_error&&<p role="status">{benchmark.review_error}</p>}
      {Object.entries(dimensions).map(([key,label])=>{
        const rows=benchmark.brands.map(brand=>({brand,finding:benchmark.findings.find(f=>f.dimension===key&&f.brand_id===brand.id)}));
        return <details key={key} className="compare-point">
          <summary><strong>{label}</strong>
            {rows.map(({brand,finding})=><span key={brand.id}>
              <b>{brand.name}</b> · {finding?brief(finding.observation):"Insufficient evidence"}
            </span>)}
          </summary>
          {rows.map(({brand,finding})=>finding&&<div key={brand.id}>
            <p><b>{brand.name}</b> · {finding.observation}</p>
            <blockquote>{finding.evidence.quote}</blockquote>
            <a href={finding.evidence.url} target="_blank" rel="noreferrer">Open source</a>
          </div>)}
        </details>
      })}
      <details className="result-more"><summary>Changes to test</summary>      
      {benchmark.recommendations.length?benchmark.recommendations.map(item=><article key={item.title} className="brand-trend-test">
        <h4>{item.title}</h4><ul className="result-points">{brief(item.change).length<=115 ? <li><b>Test</b> · {brief(item.change)}</li> : <li><b>Compare with</b> · {benchmark.brands.filter(b=>b.id!=="own"&&item.evidence.some(e=>e.brand_id===b.id)).map(b=>b.name).join(", ")||"Reviewed websites"}</li>}<li><b>Track</b> · {brief(item.validation)}</li></ul>
        <details><summary>Details &amp; evidence</summary>{(brief(item.change).length>115||brief(item.change)!==item.change)&&<p>{item.change}</p>}{brief(item.validation)!==item.validation&&<p>{item.validation}</p>}{item.evidence.map(source=><p key={`${source.page_id}:${source.quote}`}><a href={source.url} target="_blank" rel="noreferrer">{benchmark.brands.find(brand=>brand.id===source.brand_id)?.name}</a> · {source.quote}</p>)}</details>
      </article>):<p>No change had enough evidence from both websites.</p>}
</details>
<details><summary>Pages reviewed</summary><ul>{benchmark.pages.map(page=><li key={page.id}><a href={page.url} target="_blank" rel="noreferrer">{page.title}</a> · {page.kind}</li>)}</ul></details>
      {benchmark.issues.length>0&&<details><summary>Pages that could not be read</summary>{benchmark.issues.map(issue=><p key={issue.url}><a href={issue.url} target="_blank" rel="noreferrer">{issue.url}</a></p>)}</details>}
    </section>;
}


