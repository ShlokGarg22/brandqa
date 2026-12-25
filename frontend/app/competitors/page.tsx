"use client";
import { WorkspaceShell } from "../workspace-shell";

import {useEffect,useState} from "react";
import {ArrowRight,ArrowUpRight,ImagePlus,Plus,ScanLine,Search} from "lucide-react";
import {WebsiteBenchmark} from "./website-benchmark";

const API=process.env.NEXT_PUBLIC_API_URL||"http://127.0.0.1:8000";
type Profile={id:string;name:string;market:string;facebook_handles:string[];instagram_handles:string[];facebook_page_id?:string;active:boolean;capture_count?:number};
type Links={ad_library:string;facebook:string[];instagram:string[]};
type Candidate={url:string;title:string;source_platform:string;identity_status:string;public_id:string;handle?:string};
type Batch={platform:string;status:string;candidates:Candidate[];profile_candidates?:{handle:string;url:string;title:string;source_url?:string;source_kind?:string}[];rejected:{url:string;reason:string}[]};
type Discovery={id:string;searched_at:string;platforms:Batch[];notice:string};
type AnalysisItem={observation:string;status:string;reference_status:string;principle_status?:string;category?:string;principles?:{name:string}[];verification?:{verdict:string}};
type Visual={analysis:{summary:string;findings:AnalysisItem[];design_breakdown?:{areas:{area:string;items:AnalysisItem[]}[]}}|null;analysis_error:string|null;ocr_error:string|null;image:{width:number;height:number};measurements:{text_polygon_coverage_fraction:number};regions:{id:string;text:string;confidence:number}[]};
type Capture={id:string;public_id:string;kind:string;url:string;advertiser_url:string;advertiser_name:string;platforms:string[];caption:string;headline:string;cta:string;started_on:string|null;ad_status:string;multiple_versions:boolean;last_seen:string;market:string;has_image:boolean;copy_signals:{name:string;excerpt:string;field:string}[];analysis:Visual|null;likes:number|null;comments:number|null;shares:number|null;views:number|null};
type Detail={profile:Profile;links:Links;discoveries:Discovery[];captures:Capture[]};
type Pattern={label:string;count:number;evidence:{record_id:string;excerpt:string;source_url:string}[]};
type Overview={brands:{id:string;name:string;market:string;records:number;captured_versions:number;platforms:Record<string,number>;analyzed:number;copy_signals:Pattern[];design_principles:Pattern[];cta_counts?:Record<string,number>;image_formats?:Record<string,number>}[];shared:{label:string;kind:string;market:string;brands:string[]}[];notice:string};
const initialProfile={name:'',market:'IN',facebook:'',instagram:'',page_id:'',active:true};
const initialCapture={source_url:'',advertiser_url:null as string|null,advertiser_name:'',platforms:[] as string[],category:'',caption:'',headline:'',cta:'',started_on:'',ad_status:'unknown',multiple_versions:false,observed:false,likes:'',comments:'',shares:'',views:''};
const platformName=(p:string)=>p==='facebook'?'Facebook':p==='instagram'?'Instagram':p;
type AccountLead={platform:"facebook"|"instagram";handle:string;url:string;sourceUrl:string;title:string;sourceKind:string};
function accountFromUrl(value:string){
  try{
    const u=new URL(value);
    const host=u.hostname.replace(/^(www|m)\./,"");
    if(u.protocol!=="https:"||u.username||u.password||u.port||(host!=="facebook.com"&&host!=="instagram.com"))return null;
    const platform=host==="facebook.com"?"facebook":"instagram";
    const parts=u.pathname.split("/").filter(Boolean);
    let handle=parts[0]?.toLowerCase()||"";
    if(platform==="facebook"&&handle==="profile.php"){
      const ids=u.searchParams.getAll("id");
      if(ids.length!==1||!/^\d{1,30}$/.test(ids[0]))return null;
      handle=ids[0];
    }
    const pattern=platform==="instagram"?/^[a-z0-9._]{1,30}$/i:/^[a-z0-9._-]{1,80}$/i;
    if(parts.length!==1||!pattern.test(handle)||["login","ads","p","reel","reels","posts","share","explore","accounts","business","help","about","watch","stories","groups","events","pages","privacy","terms","search","profile.php","photo.php","story.php","permalink.php","videos","tv"].includes(handle))return null;
    return {platform,handle};
  }catch{return null;}
}
function publicSource(value:string){
  const input=value.trim();
  if(/^\d{1,30}$/.test(input))return {kind:"ad",platform:"facebook",url:`https://www.facebook.com/ads/library/?id=${input}`,handle:""} as const;
  try{
    const url=new URL(input);
    const host=url.hostname.replace(/^(www|m)\./,"");
    if(url.protocol!=="https:"||url.username||url.password||url.port||(host!=="facebook.com"&&host!=="instagram.com"))return null;
    const parts=url.pathname.split("/").filter(Boolean);
    const platform=host==="facebook.com"?"facebook":"instagram";
    const kind=platform==="facebook"&&parts.join("/")==="ads/library"?"ad":"post";
    if(kind==="ad"&&!/^\d{1,30}$/.test(url.searchParams.get("id")||""))return null;
    const named=parts.length>=3&&["posts","videos","reel","reels","p","tv"].includes(parts[1]);
    const opaque=parts.length===2&&["reel","watch","p","tv"].includes(parts[0]);
    const queryPost=platform==="facebook"&&parts.length===1&&["story.php","permalink.php","photo.php","photo","watch"].includes(parts[0]);
    if(kind==="post"&&!named&&!opaque&&!queryPost)return null;
    const handle=named?parts[0]:queryPost&&["story.php","permalink.php"].includes(parts[0])?url.searchParams.get("id")||"":"";
    return {kind,platform,url:url.href,handle};
  }catch{return null;}
}
function profileBody(profile:Profile){
  return {name:profile.name,market:profile.market,facebook_handles:profile.facebook_handles,instagram_handles:profile.instagram_handles,facebook_page_id:profile.facebook_page_id||"",active:profile.active};
}
async function request(url:string,init?:RequestInit){const r=await fetch(url,init);const d=await r.json();if(!r.ok)throw Error(typeof d.detail==='string'?d.detail:'Check the required fields and retry.');return d;}
function profileToForm(p:Profile){return {name:p.name,market:p.market,facebook:p.facebook_handles.join(', '),instagram:p.instagram_handles.join(', '),page_id:p.facebook_page_id||'',active:p.active};}
function safeLinks(links:Links){return [{title:'Open Meta Ad Library',url:links.ad_library},...links.facebook.map(u=>({title:'Facebook profile',url:u})),...links.instagram.map(u=>({title:'Instagram profile',url:u}))];}

export default function CompetitorsPage(){
  const [brand,setBrand]=useState('');const [company,setCompany]=useState('');const [profiles,setProfiles]=useState<Profile[]>([]);const [detail,setDetail]=useState<Detail|null>(null);const [overview,setOverview]=useState<Overview|null>(null);const [view,setView]=useState<'library'|'comparison'>('library');
  const [companyDetails,setCompanyDetails]=useState<{website?:string;industry?:string;products?:string}>();
  const [socialOpen,setSocialOpen]=useState(false);
  const [form,setForm]=useState(initialProfile);const [editId,setEditId]=useState('');const [profileOpen,setProfileOpen]=useState(false);const [capture,setCapture]=useState(initialCapture);const [captureOpen,setCaptureOpen]=useState(false);const [discoveryOpen,setDiscoveryOpen]=useState(true);const [file,setFile]=useState<File|null>(null);const [busy,setBusy]=useState('');const [error,setError]=useState('');const [message,setMessage]=useState('');
  const base=(id=brand)=>`${API}/api/brands/${encodeURIComponent(id)}/competitors`;
  const workspace=`/?brand=${encodeURIComponent(brand)}`;
  async function load(id:string,selected?:string){const [list,compare]=await Promise.all([request(base(id)),request(`${base(id)}/comparison`)]);setProfiles(list);setOverview(compare);const first=selected||list.find((p:Profile)=>p.active)?.id||list[0]?.id;if(first){const d=await request(`${base(id)}/${encodeURIComponent(first)}`);setDetail(d);setDiscoveryOpen(!d.captures.length);}else setDetail(null);}
  useEffect(()=>{const params=new URLSearchParams(window.location.search);const id=params.get('brand')||'';setBrand(id);setSocialOpen(params.has('competitor'));if(!id){setError('Choose a company workspace first.');return;}setBusy('Loading watchlist');(async()=>{try{const p=await request(`${API}/api/brands/${encodeURIComponent(id)}`);setCompany(p.name);setCompanyDetails(p.company||{});await load(id,params.get('competitor')||undefined);}catch(e){setError(e instanceof Error?e.message:'Could not load competitor intelligence.');}finally{setBusy('');}})();},[]);
  async function open(id:string){setBusy('Loading competitor');setError('');setMessage('');setCaptureOpen(false);setCapture(initialCapture);setFile(null);try{const d:Detail=await request(`${base()}/${encodeURIComponent(id)}`);setDetail(d);setDiscoveryOpen(!d.captures.length);setView('library');}catch(e){setError(e instanceof Error?e.message:'Could not open competitor.');}finally{setBusy('');}}
  async function runDiscovery(id:string){
    setBusy("Finding public accounts and posts…");setError("");setMessage("");
    try{
      const d:Discovery=await request(`${base()}/${id}/discover`,{method:"POST",signal:AbortSignal.timeout(180000)});
      await load(brand,id);setDiscoveryOpen(true);setCaptureOpen(false);
      const posts=d.platforms.reduce((sum,batch)=>sum+batch.candidates.length,0);
      const accounts=d.platforms.reduce((sum,batch)=>sum+(batch.profile_candidates?.length||0),0);
      setMessage(posts||accounts?`${accounts} account suggestions · ${posts} public post links. Confirm the official accounts and review the original content.`:"No indexed account or post was returned. You can verify a public profile or ad manually.");
    }catch(e){setError(e instanceof Error?e.message:"Discovery unavailable. You can still open the Ad Library.");}
    finally{setBusy("");}
  }
  async function saveProfile(e:React.FormEvent){
    e.preventDefault();setBusy("Saving watchlist");setError("");
    try{
      const body={name:form.name,market:form.market,facebook_handles:form.facebook.split(",").map(v=>v.trim()).filter(Boolean),instagram_handles:form.instagram.split(",").map(v=>v.trim()).filter(Boolean),facebook_page_id:form.page_id,active:form.active};
      const saved:Profile=await request(editId?`${base()}/${editId}`:base(),{method:editId?"PUT":"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
      setProfileOpen(false);setEditId("");setForm(initialProfile);await load(brand,saved.id);setView("library");setCaptureOpen(false);setCapture(initialCapture);setFile(null);
      setMessage("Competitor saved. Open Meta Ad Library or find public posts.");
    }catch(e){setError(e instanceof Error?e.message:"Could not save competitor.");}
    finally{setBusy("");}
  }
  async function discover(){if(detail)await runDiscovery(detail.profile.id);}
  async function addVerifiedAccount(platform:"facebook"|"instagram",handle:string){
    if(!detail)return;
    setBusy("Saving confirmed account");setError("");
    try{
      const p=detail.profile;const body=profileBody(p);const key=platform==="facebook"?"facebook_handles":"instagram_handles";
      body[key]=Array.from(new Set([...body[key],handle]));
      await request(`${base()}/${p.id}`,{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
      await load(brand,p.id);setDiscoveryOpen(true);setMessage(`@${handle} confirmed for ${platformName(platform)}.`);
    }catch(e){setError(e instanceof Error?e.message:"Could not save account.");}finally{setBusy("");}
  }
  function editAccounts(){
    if(!detail)return;
    setForm(profileToForm(detail.profile));setEditId(detail.profile.id);setProfileOpen(true);setError("");
  }
  function beginCapture(candidate?:Candidate){
    if(!detail)return;
    const p=detail.profile;
    const platform=candidate?.source_platform==="instagram"?"instagram":"facebook";
    const handles=platform==="instagram"?p.instagram_handles:p.facebook_handles;
    const account=candidate?.handle||(candidate&&handles.length===1?handles[0]:undefined);
    setFile(null);
    setCapture({...initialCapture,source_url:candidate?.url||"",advertiser_name:p.name,advertiser_url:account?`https://www.${platform}.com/${account}/`:null,platforms:candidate?[platform]:[]});
    setDiscoveryOpen(false);setCaptureOpen(true);setError("");
  }
  async function saveCapture(e:React.FormEvent){
    e.preventDefault();if(!detail)return;
    const id=detail.profile.id;
    setBusy("Saving public evidence");setError("");setMessage("");
    let savedId="";
    try{
      if(!source)throw Error("Paste a direct Facebook or Instagram post URL, a Meta Ad Library link, or a Library ID.");
      if(!capture.observed)throw Error("Confirm you checked the original record and advertiser.");
      if(!file&&!capture.caption.trim()&&!capture.headline.trim())throw Error("Add a screenshot or paste visible copy from the source.");
      const account=accountFromUrl(advertiserUrl);
      if(!account)throw Error("Enter a direct Facebook or Instagram profile URL.");
      if(account.platform!==source.platform||(source.handle&&source.handle.toLowerCase()!==account.handle))throw Error("Choose the advertiser shown on this source.");
      const profile=detail.profile;const key=account.platform==="facebook"?"facebook_handles":"instagram_handles";
      if(!profile[key].includes(account.handle)){
        const body=profileBody(profile);body[key]=Array.from(new Set([...body[key],account.handle]));
        await request(`${base()}/${id}`,{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});
        await load(brand,id);
      }
      const metadata={...capture,source_url:source.url,advertiser_url:advertiserUrl,platforms:source.kind==="ad"?capture.platforms:[source.platform],started_on:capture.started_on||null,likes:capture.likes===""?null:Number(capture.likes),comments:capture.comments===""?null:Number(capture.comments),shares:capture.shares===""?null:Number(capture.shares),views:capture.views===""?null:Number(capture.views)};
      const body=new FormData();body.append("metadata",JSON.stringify(metadata));if(file)body.append("file",file);
      const saved:Capture=await request(`${base()}/${id}/captures`,{method:"POST",body});savedId=saved.id;
      setCapture(initialCapture);setFile(null);setCaptureOpen(false);
      await load(brand,id);
      if(file&&!saved.analysis?.analysis){
        setBusy("Analyzing saved creative…");
        const analyzed:Capture=await request(`${base()}/${id}/captures/${saved.id}/analyze`,{method:"POST",signal:AbortSignal.timeout(240000)});
        await load(brand,id);
        setMessage(analyzed.analysis?.analysis_error?"Creative saved. Visual analysis unavailable; retry from the creative library.":"Creative saved and analyzed.");
      }else setMessage("Source-linked creative saved.");
    }catch(e){setError(savedId?"Creative saved. Could not complete visual analysis; retry from the creative library.":e instanceof Error?e.message:"Could not save capture.");if(savedId)await load(brand,id).catch(()=>{});}
    finally{setBusy("");}
  }
  async function analyze(record:Capture){if(!detail)return;setBusy('Analyzing public creative…');setError('');setMessage('');try{const updated:Capture=await request(`${base()}/${detail.profile.id}/captures/${record.id}/analyze`,{method:'POST',signal:AbortSignal.timeout(240000)});await load(brand,detail.profile.id);setMessage(updated.analysis?.analysis_error||'Creative analysis saved.');}catch(e){setError(e instanceof Error?e.message:'Creative analysis failed.');}finally{setBusy('');}}
  useEffect(()=>{if(profileOpen)document.querySelector(".competitor-form")?.scrollIntoView({block:"nearest",behavior:"smooth"});},[profileOpen]);
  useEffect(()=>{if(captureOpen)document.querySelector(".competitor-capture")?.scrollIntoView({block:"nearest",behavior:"smooth"});},[captureOpen]);
  const latest=detail?.discoveries[0];
  const candidateCount=latest?.platforms.reduce((total,batch)=>total+batch.candidates.length,0)||0;
  const recordCount=overview?.brands.reduce((n,b)=>n+b.records,0)||0;
  const accountLeads:AccountLead[]=[];
  if(detail&&latest){
    for(const batch of latest.platforms){
      if(batch.platform!=="facebook"&&batch.platform!=="instagram")continue;
      const platform=batch.platform;
      const known=platform==="facebook"?detail.profile.facebook_handles:detail.profile.instagram_handles;
      const leads=new Map<string,AccountLead>();
      for(const a of batch.profile_candidates||[]){
        const handle=a.handle.toLowerCase();leads.set(handle,{platform,handle,url:a.url,sourceUrl:a.source_url||a.url,sourceKind:a.source_kind||"profile",title:a.title});
      }
      accountLeads.push(...Array.from(leads.values()).filter(a=>!known.includes(a.handle)));
    }
  }
  const source=publicSource(capture.source_url);
  const accountLinks=source&&detail?(source.platform==="facebook"?detail.links.facebook:detail.links.instagram):[];
  const inferredAccount=source?.handle?`https://www.${source.platform}.com/${source.handle}/`:accountLinks.length===1?accountLinks[0]:"";
  const advertiserUrl=capture.advertiser_url?.trim()??inferredAccount;
  const captureAccount=accountFromUrl(advertiserUrl);
  const accountApproved=!!(captureAccount&&detail&&(captureAccount.platform==="facebook"?detail.profile.facebook_handles:detail.profile.instagram_handles).includes(captureAccount.handle));
  const updateCapture=(key:string,value:string|boolean|string[]|null)=>setCapture(p=>({...p,[key]:value,...(key==="source_url"?{advertiser_url:null,observed:false,platforms:[],likes:"",comments:"",shares:"",views:""}:key==="advertiser_url"?{observed:false}:{})}));
  return <WorkspaceShell brand={brand} name={company} section="context" subsection="competitors"><div className="review-app history-app competitor-app"><main className="container history-container" id="competitors"><header className="review-title"><div><h1>Competitors</h1><p>Compare how companies in your market position, explain, and sell comparable products.</p></div></header>
  {brand&&companyDetails&&<WebsiteBenchmark key={brand} brand={brand} company={companyDetails} onUpdate={()=>load(brand)}/>}
  {!companyDetails&&error&&<p role="alert">{error}</p>}
  <details className="panel website-benchmark-panel" open={socialOpen} onToggle={event=>setSocialOpen(event.currentTarget.open)}>
  <summary>Public ads and social posts</summary>
  <button className="secondary-button" onClick={()=>{setForm(initialProfile);setEditId('');setProfileOpen(!profileOpen);}}><Plus size={16}/> Add competitor</button>
  {error&&<p className="monitor-error" role="alert">{error}</p>}{message&&<p className="monitor-success" role="status">{message}</p>}{busy&&<p className="score-note" role="status">{busy}</p>}
  <div className="competitor-stats"><div><span>Brands tracked</span><b>{profiles.filter(p=>p.active).length}</b></div><div><span>Saved public records</span><b>{recordCount}</b></div><div><span>Visual analyses</span><b>{overview?.brands.reduce((n,b)=>n+b.analyzed,0)||0}</b></div><div><span>{detail?.profile.name||"Selected brand"} post links</span><b>{candidateCount}</b></div></div>
  <div className="competitor-tabs"><button className={view==='library'?'active':''} onClick={()=>setView('library')}>Watchlist</button><button className={view==='comparison'?'active':''} onClick={()=>setView('comparison')}>Compare brands</button></div>
  {view==='library'&&<div className="competitor-layout"><aside className="competitor-sidebar"><h2>Watchlist</h2>{!profiles.length&&<p className="score-note">Add a brand name to discover public accounts.</p>}{profiles.map(p=><button key={p.id} className={`competitor-select ${detail?.profile.id===p.id?'active':''}`} disabled={!!busy} onClick={()=>void open(p.id)}><span className="competitor-avatar">{p.name.slice(0,2).toUpperCase()}</span><span><b>{p.name}</b><small>{p.market} · {p.capture_count||0} capture{p.capture_count===1?'':'s'}{p.active?'':' · Paused'}</small></span><ArrowRight size={15}/></button>)}
  {profileOpen&&<form className="panel history-import competitor-form" onSubmit={saveProfile}><h3>{editId?'Edit competitor':'New competitor'}</h3><label>Competitor name<input required value={form.name} onChange={e=>setForm({...form,name:e.target.value})} maxLength={100}/></label><label>Search market<input required pattern="[A-Z]{2}" maxLength={2} value={form.market} onChange={e=>setForm({...form,market:e.target.value.toUpperCase()})}/></label><details className="competitor-advanced" open={editId?true:undefined}><summary>Official accounts (optional)</summary><label>Facebook page handles<input value={form.facebook} onChange={e=>setForm({...form,facebook:e.target.value})} placeholder="adidas, adidasIN"/></label><label>Instagram handles<input value={form.instagram} onChange={e=>setForm({...form,instagram:e.target.value})} placeholder="adidas"/></label><label>Meta Page ID (optional)<input pattern="[0-9]*" maxLength={30} value={form.page_id} onChange={e=>setForm({...form,page_id:e.target.value})} placeholder="From the Ad Library advertiser link"/></label><p>Add known accounts, or discover suggestions using the competitor name.</p></details><label className="history-checkbox"><input type="checkbox" checked={form.active} onChange={e=>setForm({...form,active:e.target.checked})}/> Active watchlist</label><button className="primary history-submit" disabled={!!busy||!brand}>{editId?"Save competitor":"Save competitor"}</button></form>}</aside>
  <section className="competitor-library">{!detail?<div className="panel history-empty"><Search size={28}/><b>Choose a competitor to research</b><p>Public evidence stays within your company workspace.</p></div>:<><div className="panel competitor-heading"><div><h2>{detail.profile.name}</h2><p>{detail.profile.market} · {detail.profile.active?'Active watchlist':'Paused'}</p></div><button className="secondary-button" onClick={()=>editAccounts()}>Edit accounts</button><div className="competitor-links">{safeLinks(detail.links).map(l=><a className="link-button" key={l.url} target="_blank" rel="noreferrer" href={l.url}>{l.title} <ArrowUpRight size={13}/></a>)}</div><div className="competitor-actions"><button className="brand-save" disabled={!!busy||!detail.profile.active} onClick={()=>void discover()}><Search size={16}/> Find public posts</button><button className="secondary-button" disabled={!!busy||!detail.profile.active} onClick={()=>beginCapture()}><Plus size={15}/> Capture ad or post</button></div><p className="score-note">For paid ads, open Meta Ad Library. For organic posts, search here or paste a public link you already have.</p>{!detail.profile.facebook_handles.length&&!detail.profile.instagram_handles.length&&<div className="competitor-account-notice"><strong>Verify an account to capture creatives</strong><p>Add a suggested account below, or confirm the advertiser when capturing a public ad or post.</p><button className="secondary-button" onClick={()=>editAccounts()}>Set official accounts</button></div>}</div>
  {!!accountLeads.length&&<section className="panel competitor-account-leads"><div className="competitor-section-head"><div><h3>Suggested public accounts</h3><p>Open a profile to confirm it belongs to {detail.profile.name} before adding it.</p></div><span>{accountLeads.length} suggestions</span></div>{accountLeads.map(account=><article className="competitor-account-lead" key={`${account.platform}-${account.handle}`}><div><strong>{platformName(account.platform)} · @{account.handle}</strong><small>{account.sourceKind==="directory"?`Public directory · ${account.title}`:account.sourceKind==="post"?"Handle identified from an indexed post":"Direct profile returned by search"}</small><div className="competitor-account-sources"><a href={account.url} target="_blank" rel="noreferrer">Open profile <ArrowUpRight size={14}/></a>{account.sourceUrl!==account.url&&<a href={account.sourceUrl} target="_blank" rel="noreferrer">{account.sourceKind==="directory"?"Directory record":"Original search source"} <ArrowUpRight size={14}/></a>}</div></div><button type="button" className="secondary-button" disabled={!!busy} onClick={()=>void addVerifiedAccount(account.platform,account.handle)}>Confirm account</button></article>)}</section>}
  {captureOpen&&<section className="panel competitor-capture history-import">
    <div className="competitor-section-head"><h3>Capture public creative</h3><button type="button" className="link-button" onClick={()=>setCaptureOpen(false)}>Close</button></div>
    <form onSubmit={saveCapture}>
      <label>Public link or Ad Library ID<input required value={capture.source_url} onChange={e=>updateCapture("source_url",e.target.value)} placeholder="Paste an ad link, Library ID, post or reel URL"/></label>
      {source?<a className="link-button" href={source.url} target="_blank" rel="noreferrer">Open original {source.kind} <ArrowUpRight size={14}/></a>:<a className="link-button" href={detail.links.ad_library} target="_blank" rel="noreferrer">Find a paid ad in Meta Ad Library <ArrowUpRight size={14}/></a>}
      {!!accountLinks.length&&<label>Saved advertiser account<select value={accountLinks.includes(advertiserUrl)?advertiserUrl:""} onChange={e=>updateCapture("advertiser_url",e.target.value)}><option value="">Enter a profile link</option>{accountLinks.map(url=><option key={url} value={url}>@{accountFromUrl(url)?.handle}</option>)}</select></label>}
      <label>{source?.kind==="ad"?"Facebook advertiser page shown on the ad":"Advertiser profile URL"}<input type="url" required value={advertiserUrl} onChange={e=>updateCapture("advertiser_url",e.target.value)} placeholder="Paste the profile link shown on the original"/></label>
      <label className="history-file"><ImagePlus size={20}/><span><b>{file?.name||"Upload a screenshot or still image"}</b><small>PNG, JPEG or WebP. Include the creative so we can analyze its design.</small></span><input type="file" accept="image/png,image/jpeg,image/webp" onChange={e=>{setFile(e.target.files?.[0]||null);e.target.value="";}}/></label>
      <label>Visible copy {file?"(optional)":"(or upload an image)"}<textarea rows={3} value={capture.caption} maxLength={2500} onChange={e=>updateCapture("caption",e.target.value)}/></label>
      <details><summary>More details (optional)</summary>
        <label>Displayed advertiser name<input required value={capture.advertiser_name} onChange={e=>updateCapture("advertiser_name",e.target.value)}/></label>
        <div className="history-form-row"><label>Headline<input value={capture.headline} onChange={e=>updateCapture("headline",e.target.value)}/></label><label>CTA<input value={capture.cta} onChange={e=>updateCapture("cta",e.target.value)}/></label></div>
        <label>Product category<input maxLength={120} placeholder="e.g. Sports nutrition" value={capture.category} onChange={e=>updateCapture("category",e.target.value)}/></label>
        <label>Start or publication date<input type="date" value={capture.started_on} onChange={e=>updateCapture("started_on",e.target.value)}/></label>
        {source?.kind==="ad"?<><label>Ad status<select value={capture.ad_status} onChange={e=>updateCapture("ad_status",e.target.value)}><option value="unknown">Unknown</option><option value="active">Active</option><option value="inactive">Inactive</option></select></label><label className="history-checkbox"><input type="checkbox" checked={capture.multiple_versions} onChange={e=>updateCapture("multiple_versions",e.target.checked)}/> Library shows multiple versions</label><div className="competitor-checks">{["facebook","instagram"].map(p=><label className="history-checkbox" key={p}><input type="checkbox" checked={capture.platforms.includes(p)} onChange={e=>updateCapture("platforms",e.target.checked?[...capture.platforms,p]:capture.platforms.filter(v=>v!==p))}/>{platformName(p)} placement</label>)}</div></>:<div className="competitor-engagement">{(["likes","comments","shares","views"] as const).map(k=><label key={k}>{k}<input type="number" step="1" min="0" value={capture[k]} onChange={e=>updateCapture(k,e.target.value)} placeholder="Unknown"/></label>)}</div>}
      </details>
      <label className="history-checkbox competitor-confirm-account"><input type="checkbox" checked={capture.observed} onChange={e=>updateCapture("observed",e.target.checked)}/><span>I opened the source and checked the creative and advertiser.{captureAccount&&!accountApproved&&<> Add @{captureAccount.handle} to this competitor&apos;s accounts.</>}</span></label>
      <button className="primary history-submit" disabled={!!busy}>{file?"Save & analyze creative":"Save public creative"}</button>
    </form>
  </section>}
  {latest&&<details className="panel competitor-discovery" open={discoveryOpen} onToggle={e=>setDiscoveryOpen(e.currentTarget.open)}><summary className="competitor-section-head"><h3>Discovered public posts · {candidateCount}</h3><small>{new Date(latest.searched_at).toLocaleDateString()}</small></summary><p className="score-note">These links are discovery candidates. Captured records appear in the creative library after review.</p>{latest.platforms.map(batch=><div className="competitor-platform-group" key={batch.platform}><h4>{platformName(batch.platform)} · {batch.candidates.length} candidates</h4>{!batch.candidates.length&&<p className="score-note">{batch.status==='unavailable'?'Search unavailable. Use the official profile or Ad Library link.':'No matching indexed post candidate was returned.'}</p>}{batch.candidates.map(c=>{const handles=c.source_platform==="instagram"?detail.profile.instagram_handles:detail.profile.facebook_handles;const approved=!!c.handle&&handles.includes(c.handle);return <div className="competitor-source" key={c.public_id}><div><a href={c.url} target="_blank" rel="noreferrer">{c.title&&c.title!=="Instagram"?c.title:`${platformName(c.source_platform)} post · ${c.public_id}`} <ArrowUpRight size={12}/></a><small>{approved?`@${c.handle} · approved account`:c.handle?`@${c.handle} · verify official account`:"Author requires verification"}</small></div><button className="secondary-button" onClick={()=>beginCapture(c)}>Review & capture</button></div>})}{batch.rejected.length>0&&<details><summary>{batch.rejected.length} excluded search result{batch.rejected.length===1?'':'s'}</summary>{batch.rejected.map((r,i)=><p className="score-note" key={i}>{r.reason} · <a href={r.url} target="_blank" rel="noreferrer">View source</a></p>)}</details>}</div>)}</details>}
  <div className="competitor-section-head"><h2>Creative library</h2><span>{detail.captures.length} captures</span></div>{!detail.captures.length&&<div className="panel history-empty"><b>No public creatives captured yet</b><p>Search the Ad Library or review a discovered post, then capture its source and visible creative.</p></div>}{detail.captures.map(r=>{const visual=r.analysis?.analysis;const verified=(visual?.findings||[]).filter(f=>f.reference_status==='valid_references'&&f.verification?.verdict==='supported');const design=(visual?.design_breakdown?.areas||[]).flatMap(a=>a.items.filter(i=>i.status==='observed'&&i.principle_status==='valid_principles'&&i.reference_status==='valid_references'&&i.verification?.verdict==='supported').map(i=>({...i,area:a.area})));return <article className="panel competitor-creative" key={r.id}><div className="competitor-media">{r.has_image?<img src={`${base()}/${detail.profile.id}/captures/${r.id}/image`} alt={`Selected public ${r.advertiser_name} creative`}/>:<div className="competitor-noimage">Public copy capture</div>}</div><div className="competitor-record"><div className="competitor-section-head"><div><h3>{r.headline||r.advertiser_name}</h3><p>{r.kind==='ad'?'Paid ad':'Public post'} · {r.started_on||'Date unavailable'} · {r.market} search market</p></div><span className="competitor-status">{r.kind==='ad'?r.ad_status:'Public'}</span></div><div className="competitor-chips">{r.platforms.length?r.platforms.map(p=><span key={p}>{platformName(p)}</span>):<span>Placement unknown</span>}{r.multiple_versions&&<span>One of multiple versions</span>}</div><p className="competitor-copy">{r.caption||'No caption captured.'}</p>{r.cta&&<p><strong>CTA</strong> · {r.cta}</p>}{!!r.copy_signals.length&&<div className="competitor-chips cues">{r.copy_signals.map(s=><span key={s.name} title={s.excerpt}>{s.name}</span>)}</div>}<a className="link-button" href={r.url} target="_blank" rel="noreferrer">Open original source · {r.public_id} <ArrowUpRight size={13}/></a><small className="competitor-observed">Reviewed public capture · {new Date(r.last_seen).toLocaleDateString()}</small>{r.kind==='post'&&<div className="competitor-engagement">{(['likes','comments','shares','views'] as const).map(k=><div key={k}><span>{k}</span><b>{r[k]?.toLocaleString()??'—'}</b></div>)}</div>}
    {r.has_image&&<button className="secondary-button" disabled={!!busy} onClick={()=>void analyze(r)}>{visual?'Reanalyze creative':'Analyze creative'} <ArrowRight size={14}/></button>}{r.analysis?.analysis_error&&<p className="score-note">{r.analysis.analysis_error}</p>}{visual&&<details className="review-accordion competitor-analysis"><summary><b>Visual strategy</b><small>{design.length} verified design observations</small></summary><div className="review-expanded">{verified.slice(0,3).map((f,i)=><div key={i}><b>{f.category}</b><p>{f.observation}</p></div>)}{design.map((f,i)=><div key={i}><strong>{f.principles?.map(p=>p.name).join(' · ')||f.area.replaceAll('_',' ')}</strong><p>{f.observation}</p></div>)}{!verified.length&&!design.length&&<p>Visual claims require review.</p>}</div></details>}</div></article>;})}</> }</section></div>}
  {view==='comparison'&&<section className="competitor-comparison"><div className="panel competitor-discovery"><h2>Shared approaches</h2>{overview?.shared.length?<div className="competitor-chips cues">{overview.shared.map(x=><span key={`${x.market}-${x.kind}-${x.label}`}>{x.label} · {x.market}</span>)}</div>:<p className="score-note">Capture creatives from two competitors in the same market to look for shared patterns.</p>}<p>{overview?.notice}</p></div><div className="competitor-compare-grid">{overview?.brands.map(b=><article key={b.id} className="panel competitor-compare-card"><h2>{b.name}</h2><p>{b.market} · {b.records} distinct source records · {b.analyzed} analyzed</p><div className="competitor-chips">{Object.entries(b.platforms).map(([p,n])=><span key={p}>{platformName(p)} {n}</span>)}</div><h3>Formats &amp; calls to action</h3><div className="competitor-chips">{Object.entries(b.image_formats||{}).map(([k,v])=><span key={k}>{k} · {v}</span>)}{Object.entries(b.cta_counts||{}).map(([k,v])=><span key={k}>{k} · {v}</span>)}</div><h3>Messaging patterns</h3>{b.copy_signals.map(s=><details key={s.label}><summary>{s.label} · {s.count}</summary>{s.evidence.map(e=><p key={e.record_id}><a className="link-button" href={e.source_url} target="_blank" rel="noreferrer">{e.excerpt}</a></p>)}</details>)}<h3>Verified design principles</h3>{b.design_principles.map(s=><details key={s.label}><summary>{s.label} · {s.count}</summary>{s.evidence.map(e=><p key={e.record_id}><a className="link-button" href={e.source_url} target="_blank" rel="noreferrer">{e.excerpt}</a></p>)}</details>)}<button className="secondary-button" onClick={()=>void open(b.id)}>Open creative evidence <ArrowRight size={14}/></button></article>)}</div></section>}
  </details></main></div></WorkspaceShell>;
}
