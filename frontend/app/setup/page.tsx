"use client";

import {useState} from "react";
import {ArrowLeft,ArrowRight,Search,ScanLine} from "lucide-react";
import {API,companyUrl} from "../workspace-shell";

type Company={description:string;website:string;industry:string;products:string;audience:string;research_source:string};
type SearchHit={page_id?:number;title:string;url:string;publisher?:string;excerpt?:string;website?:string};
type Summary=SearchHit&{excerpt:string};
const initial:Company={description:"",website:"",industry:"",products:"",audience:"",research_source:""};
async function read(r:Response){
  const data=await r.json();
  if(!r.ok)throw Error(typeof data.detail==="string"?data.detail:"Could not complete the request.");
  return data;
}

export default function Setup(){
  const [name,setName]=useState("");
  const [company,setCompany]=useState(initial);
  const [hits,setHits]=useState<SearchHit[]>([]);
  const [summary,setSummary]=useState<Summary|null>(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");

  async function search(){
    if(name.trim().length<2){setError("Enter at least two characters for a company search.");return;}
    setBusy(true);setError("");setHits([]);setSummary(null);setNotice("");
    try{const found:SearchHit[]=await fetch(`${API}/api/company/search?q=${encodeURIComponent(name)}`).then(read);setHits(found);if(!found.length)setNotice("No matches. Enter your company details below.");}
    catch(e){setError(e instanceof Error?e.message:"Search unavailable.");}finally{setBusy(false);}
  }
  async function pick(hit:SearchHit){
    if(hit.excerpt!==undefined){setError("");setSummary({...hit,excerpt:hit.excerpt});return;}
    if(hit.page_id===undefined)return;
    setBusy(true);setError("");
    try{setSummary(await fetch(`${API}/api/company/search/${hit.page_id}`).then(read));}catch(e){setError(e instanceof Error?e.message:"Could not read the result.");}finally{setBusy(false);}
  }
  async function save(e:React.FormEvent){
    e.preventDefault();
    if(!name.trim()){setError("Enter a company name.");return;}
    setBusy(true);setError("");
    try{
      const profile=await fetch(`${API}/api/brands`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({name:name.trim(),company,rules:{}})}).then(read);
      window.location.assign(companyUrl("/identity?onboarding=1",profile.id));
    }catch(e){setError(e instanceof Error?e.message:"Could not save your company.");setBusy(false);}
  }

  return <div className="setup-shell">
    <header className="setup-header"><a href="/" className="workspace-wordmark"><span className="workspace-mark"><ScanLine size={19}/></span>BrandQA</a><a href="/" className="setup-exit"><ArrowLeft size={16}/> All workspaces</a></header>
    <main className="setup-wrap company-setup"><div className="setup-progress" aria-label="Workspace setup steps"><div className="active" aria-current="step"><span>1</span><b>Company</b></div><div><span>2</span><b>Brand guidelines</b></div><div><span>3</span><b>Creatives</b></div></div>
      <h1>Create your company</h1><p className="setup-lead">Save company information first, then add the guidelines used in creative analysis.</p>
      <form className="setup-card" onSubmit={save}>
        <label className="setup-field">Company name<input required maxLength={100} value={name} onChange={e=>setName(e.target.value)} placeholder="e.g. IBM"/></label>
        <div className="setup-lookup"><div><b>Look up public company information</b><p>Search by name and review the source before using it.</p></div><button type="button" disabled={busy} onClick={()=>void search()}><Search size={16}/> Search company</button></div>
        {!!hits.length&&<div className="setup-results"><b>Choose the company</b>{hits.map(hit=><button key={hit.url} type="button" onClick={()=>void pick(hit)} disabled={busy}><span>{hit.title}<small>{hit.publisher||"Wikipedia"}</small></span><ArrowRight size={16}/></button>)}</div>}
        {summary&&<div className="setup-candidate"><h3>{summary.title}</h3><p>{summary.excerpt||"No description available."}</p><a href={summary.url} target="_blank" rel="noreferrer">Open source</a>{summary.excerpt&&<button type="button" onClick={()=>{setCompany({...company,description:summary.excerpt,website:company.website||summary.website||"",research_source:summary.url});setSummary(null);setNotice("Source added. Review and edit the details.");}}>Use this information</button>}</div>}
        <div className="setup-fields"><label className="setup-field wide">Company description<textarea rows={4} maxLength={3000} value={company.description} onChange={e=>setCompany({...company,description:e.target.value})} placeholder="Business, positioning and what makes it distinct"/></label>
          {([['website','Website',500,'https://example.com'],['industry','Industry',500,'e.g. Enterprise technology'],['products','Products or services',1000,'e.g. AI, cloud and consulting'],['audience','Target audience',1000,'e.g. IT decision-makers']] as const).map(([key,label,max,placeholder])=><label className="setup-field" key={key}>{label}<input maxLength={max} value={company[key]} onChange={e=>setCompany({...company,[key]:e.target.value})} placeholder={placeholder}/></label>)}
        </div>
        {company.research_source&&<p className="setup-source">Company information source <a href={company.research_source} target="_blank" rel="noreferrer">View source</a></p>}
        {notice&&<p role="status" className="setup-notice">{notice}</p>}{error&&<p role="alert" className="setup-error">{error}</p>}
        <div className="setup-actions"><a className="setup-back" href="/"><ArrowLeft size={16}/> Back</a><button type="submit" className="setup-next" disabled={busy}>{busy?"Working…":"Save company & continue"}<ArrowRight size={17}/></button></div>
      </form>
    </main>
  </div>;
}
