"use client";
import {InstagramResults} from "./instagram-results";
import { WorkspaceShell } from "../workspace-shell";

import {useEffect,useRef,useState} from "react";
import {ArrowLeft,ArrowRight,Globe,ScanLine} from "lucide-react";
import {TrendEvidence,type TrendMode,type TrendScope,type TrendSnapshot} from "../trend-review";

const API=process.env.NEXT_PUBLIC_API_URL||"http://127.0.0.1:8000";
const initial:TrendScope={objective:"",audience:"",channel:"",market:"Global",focus:"",category:"",mode:"overall"};
type Monitor={research_id:string;latest_id:string;next_run:string;last_success:string;status:string;message:string};

export default function TrendsPage(){
  const [brand,setBrand]=useState("");
  const [brandName,setBrandName]=useState("");
  const [scope,setScope]=useState<TrendScope>(initial);
  const mode = scope.mode || "campaign";
  const campaign = mode === "campaign";
  const [snapshots,setSnapshots]=useState<TrendSnapshot[]>([]);
  const visibleSnapshots=snapshots.filter(item=>(item.scope.mode||"campaign")===mode);
  const [showOlder,setShowOlder]=useState(false);
  const displayed=showOlder?visibleSnapshots:visibleSnapshots.slice(0,1);
  const [ready,setReady]=useState(false);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [monitor,setMonitor]=useState<Monitor|null>(null);
  const latestMonitorSnapshot=useRef("");
  const monitorUrl=(id:string)=>`${API}/api/brands/${encodeURIComponent(id)}/trends/monitor`;
  async function load(id:string){const r=await fetch(`${API}/api/brands/${encodeURIComponent(id)}/trends`,{cache:"no-store"});if(!r.ok)throw Error("Could not load trend research.");const data:TrendSnapshot[]=await r.json();setSnapshots(data);return data;}
  useEffect(()=>{
    const id=new URLSearchParams(window.location.search).get("brand")||"";
    if(!id){setReady(true);return;}setBrand(id);
    (async()=>{try{const response=await fetch(`${API}/api/brands/${encodeURIComponent(id)}`);if(!response.ok)throw Error("Company could not be found.");const profile=await response.json();setBrandName(profile.name);const reportId=new URLSearchParams(location.search).get("report");const [past,discovery]=await Promise.all([load(id),fetch(`${API}/api/brands/${encodeURIComponent(id)}/competitors/websites`).then(r=>r.ok?r.json():null).catch(()=>null)]);
    const handles=past[0]?.scope.instagram_accounts||discovery?.candidates?.map((c:{instagram?:string})=>c.instagram).filter(Boolean).slice(0,3).join(",")||"";
    if(past.length&&!reportId){setScope({...initial,...past[0].scope,instagram_accounts:handles,mode:past[0].scope.mode||"campaign"});return;}const reports=await fetch(`${API}/api/reports?brand_id=${encodeURIComponent(id)}`);const saved=reports.ok?await reports.json():[];let brief={};if(reportId||saved.length){const latest=await fetch(`${API}/api/reports/${encodeURIComponent(reportId||saved[0].id)}`);if(latest.ok){const payload=await latest.json();const b=payload.brand_profile?.id===id?payload.campaign_brief||{}:{};brief={objective:b.objective||"",audience:b.audience||profile.company?.audience||"",channel:b.channel||"",market:b.market||initial.market,category:b.category||profile.company?.industry||""};}}setScope({...initial,category:profile.company?.industry||"",audience:profile.company?.audience||"",...brief,instagram_accounts:handles,mode:reportId?"campaign":initial.mode});}catch(e){setError(e instanceof Error?e.message:"Could not load company.");}finally{setReady(true);}})();
  },[]);
  useEffect(()=>{
    if(!brand)return;
    let active=true;
    const poll=async()=>{
      try{
        const response=await fetch(monitorUrl(brand),{cache:"no-store"});
        if(!response.ok||!active)return;
        const next:Monitor|null=await response.json();
        if(!active)return;
        setMonitor(next);
        if(next&&next.latest_id!==latestMonitorSnapshot.current){
          await load(brand);
          latestMonitorSnapshot.current=next.latest_id;
        }
      }catch{/* Keep the last visible monitor state while the API is unreachable. */}
    };
    void poll();
    const timer=window.setInterval(poll,30000);
    return ()=>{active=false;window.clearInterval(timer);};
  },[brand]);
  async function updateMonitor(researchId:string|null,refresh=false){
    setBusy(true);setError("");
    try{
      const response=await fetch(monitorUrl(brand)+(refresh?"/refresh":""),{
        method:refresh?"POST":"PUT",
        ...(refresh?{}:{headers:{"Content-Type":"application/json"},body:JSON.stringify({research_id:researchId})}),
        signal:AbortSignal.timeout(300000),
      });
      const result=await response.json();
      if(!response.ok)throw Error(typeof result.detail==="string"?result.detail:"Could not update automatic refresh.");
      setMonitor(result);
      if(refresh)await load(brand);
    }catch(e){setError(e instanceof Error?e.message:"Could not update automatic refresh.");}
    finally{setBusy(false);}
  }
  async function research(e:React.FormEvent<HTMLFormElement>){e.preventDefault();setBusy(true);setError("");try{const response=await fetch(`${API}/api/brands/${encodeURIComponent(brand)}/trends/research?force=true`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(campaign?scope:{...scope,objective:"",audience:"",focus:mode==="category"?scope.focus:"",category:mode==="category"?scope.category:""}),signal:AbortSignal.timeout(300000)});const result=await response.json();if(!response.ok)throw Error(typeof result.detail==="string"?result.detail:"Could not complete research.");await load(brand);}catch(e){setError(e instanceof Error?e.message:"Could not research trends.");}finally{setBusy(false);}}
  async function revalidate(id:string){setBusy(true);setError("");try{const response=await fetch(`${API}/api/brands/${encodeURIComponent(brand)}/trends/${encodeURIComponent(id)}/revalidate`,{method:"POST",signal:AbortSignal.timeout(300000)});const data=await response.json();if(!response.ok)throw Error(typeof data.detail==="string"?data.detail:"Could not verify sources.");await load(brand);}catch(e){setError(e instanceof Error?e.message:"Could not verify sources.");}finally{setBusy(false);}}
  if(!ready)return <div className="directory-loading">Loading trend research…</div>;
  if(!brandName)return <main className="container"><p>{error||"Choose a company workspace for trend research."}</p><a href="/" className="secondary-button">Companies</a></main>;
  return <WorkspaceShell brand={brand} name={brandName} section="context" subsection="trends"><div className="app-shell review-app history-app">
    <main className="container history-container" id="research"><section className="review-title"><div><h1>Trend intelligence</h1><p>Research recent, source-linked signals for a specific audience and campaign.</p></div><a className="secondary-button" href={`/?brand=${encodeURIComponent(brand)}`}>Review creative <ArrowRight size={16}/></a></section>
      {monitor&&<section className="panel history-import" aria-label="Automatic trend refresh"><h2>Daily auto-refresh</h2>
        <p>{snapshots.find(snapshot=>snapshot.id===monitor.research_id)?.scope.objective||"Saved research scope"}</p>
        <p className="review-muted">Last successful snapshot {new Date(monitor.last_success).toLocaleString()}. {monitor.status==="running"?"Refresh running.":`Next check ${new Date(monitor.next_run).toLocaleString()}.`}</p>
        {monitor.message&&<p role="status">{monitor.message}</p>}
        <button className="secondary-button" type="button" disabled={busy||monitor.status==="running"} onClick={()=>void updateMonitor(null,true)}>Refresh now</button>{" "}
        <button className="secondary-button" type="button" disabled={busy} onClick={()=>void updateMonitor(null)}>Turn off</button>
      </section>}
      <div className="history-layout"><section className="panel history-import"><h2>Research scope</h2>
        <form onSubmit={research}>
          <fieldset className="trend-mode-picker"><legend>What to research</legend>
            {([["overall","Overall"],["category","Category or genre"],["campaign","Campaign"]] as [TrendMode,string][]).map(([value,label])=><label key={value}>
              <input type="radio" name="trend-mode" value={value} checked={mode===value} onChange={()=>{setShowOlder(false);setScope({...scope,mode:value});}}/>{label}
            </label>)}
          </fieldset>
          <p className="review-muted">{mode==="overall"?"Explore recent marketing formats and audience shifts across industries.":mode==="category"?"See recent changes in your product category or creative genre.":"Find evidence for a specific campaign and attach it to a creative review."}</p>
          {campaign&&<><label>Campaign objective<input required maxLength={1000} value={scope.objective} onChange={e=>setScope({...scope,objective:e.target.value})}/></label>
          <label>Audience<input required maxLength={1000} value={scope.audience} onChange={e=>setScope({...scope,audience:e.target.value})}/></label></>}
          <label>Market or geography<input required maxLength={120} value={scope.market} onChange={e=>setScope({...scope,market:e.target.value})}/></label>
          {mode!=="overall"&&<label>{campaign?"Product category (optional)":"Product category or creative genre"}<input required={!campaign} maxLength={120} value={scope.category||""} onChange={e=>setScope({...scope,category:e.target.value})}/></label>}
          <label>{campaign?"Channel or placement":"Channel or placement (optional)"}<input required={campaign} maxLength={1000} value={scope.channel} onChange={e=>setScope({...scope,channel:e.target.value})}/></label>
          {mode!=="overall"&&<label>Research focus (optional)<textarea rows={3} maxLength={500} value={scope.focus} onChange={e=>setScope({...scope,focus:e.target.value})}/></label>}
          <p className="review-muted">{campaign?"Campaign research checks up to 12 months of sources.":"Briefings use dated sources from the last 30 days. Single-source examples need more evidence to establish a trend."}</p>
          <label>Competitor Instagram handles (optional)
            <input maxLength={110} placeholder="@brand1, @brand2" value={scope.instagram_accounts||""} onChange={e=>setScope({...scope,instagram_accounts:e.target.value})}/>
            <small>Up to three accounts. Replaces hashtag sampling for this search and its daily refresh.</small>
          </label>
          {error&&<p className="error" role="alert">{error}</p>}
        <button className="primary history-submit" disabled={busy} type="submit">{busy?"Searching and checking source pages…":"Research current trends"}</button>
      </form></section>
      <section className="history-library"><h2>Latest research <small>{visibleSnapshots.length} saved</small></h2>{visibleSnapshots.length>1&&<button className="secondary-button" type="button" onClick={()=>setShowOlder(!showOlder)}>{showOlder?"Show latest only":"Show older snapshots"}</button>}{!visibleSnapshots.length&&<div className="panel history-empty"><Globe size={32}/><b>No snapshots in this view</b><p>Run research for the selected scope to see dated sources and examples.</p></div>}{displayed.map(snapshot=><article className="panel history-campaign trend-snapshot" key={snapshot.id}><div className="history-campaign-head"><div><h3>{snapshot.scope.market}{snapshot.scope.channel?` · ${snapshot.scope.channel}`:""}</h3><p>{snapshot.scope.mode==="overall"?"Overall marketing":snapshot.scope.mode==="category"?snapshot.scope.category:snapshot.scope.audience}</p><small>{snapshot.searched_date} · {snapshot.provider}</small></div><span className="historical-sample">{snapshot.status.replaceAll("_"," ")}</span></div><div className="history-kpis"><div><span>Accepted signals</span><b>{snapshot.trends.length}</b></div><div><span>Multi-source signals</span><b>{snapshot.trends.filter(trend=>trend.support==="multi_source").length}</b></div><div><span>Evidence expires</span><b className="trend-date">{snapshot.expires_date}</b></div></div>
        {snapshot.status==="ready"&&(monitor?.research_id===snapshot.id||monitor?.latest_id===snapshot.id
          ? <p className="review-muted">Daily auto-refresh enabled</p>
          : <button className="secondary-button" type="button" disabled={busy||monitor?.status==="running"} onClick={()=>void updateMonitor(snapshot.id)}>{monitor?"Monitor this scope":"Turn on daily refresh"}</button>)}
        {snapshot.new_source_ids&&<p>{snapshot.new_source_ids.length} new verified sources since the previous snapshot</p>}
        {snapshot.instagram_profiles&&<InstagramResults data={snapshot.instagram_profiles}/>}
        {snapshot.trends.map(trend=><article className="trend-library-record brand-trend-action" key={trend.id}>
          <h4>{trend.name}</h4>
          {trend.interest?.change!=null&&<div className="trend-meter">
            <b>{trend.interest.term} · {trend.interest.direction} {trend.interest.change>0?"+":""}{trend.interest.change}%</b>
          </div>}
          {trend.social?.median!=null&&<span>Instagram · #{trend.social.tag} · {trend.social.median} median interactions · {trend.social.count} global posts</span>}
          {trend.social?.median==null&&trend.social&&<small>Instagram · #{trend.social.tag} · {trend.social.count!=null ? trend.social.count+" qualifying posts · insufficient data" : trend.social.missing}</small>}
          <ul className="trend-brief">
            {trend.brand_action ? <>
              <li><b>Test</b> {trend.brand_action.change.replace(/^./,c=>c.toUpperCase())}</li>
              <li><b>Where</b> {trend.brand_action.placement}</li>
              { /rate|click|conversion|recall|recognition|comprehension|accuracy|share|time|sales|engagement|ctr|roas|purchase|views|lift|orders|traffic|signups|add.to.cart/i.test(trend.brand_action.measure) &&
                <li><b>Track</b> {trend.brand_action.measure}</li>}            </> : <>
              <li><b>For</b> {snapshot.scope.audience || snapshot.scope.category || snapshot.scope.market}</li>
              <li><b>Try</b> {snapshot.scope.audience ? "Ask this audience to explain the main message in their own words." : "Check audience fit before changing the creative."}</li>
            </>}
          </ul>
          <details><summary>{trend.support==="multi_source"?"Multiple publishers":"Single source"} · Details &amp; evidence</summary>
            {trend.social&&<>
              <p><strong>Instagram via Apify · #{trend.social.tag}</strong> · Global top posts from the last 30 days. {trend.social.missing ||
                `${trend.social.commented} of ${trend.social.count} posts had comments. Median interactions include likes and comments. This sample cannot establish growth or local demand.`}</p>
              {trend.social.examples?.map(post=><p key={post.url}><a target="_blank" rel="noreferrer" href={post.url}>View post · {post.date}</a> · {post.likes} likes · {post.comments} comments</p>)}
            </>}
            {trend.interest&&<p><strong>Google Trends via SerpApi</strong> · {trend.interest.term} · {snapshot.scope.market}<br/>
              {trend.interest.missing || `Average relative interest changed from ${trend.interest.prior} to ${trend.interest.recent} out of 100. Last 30 complete days through ${trend.interest.end} versus the previous 30. ±10% marks a change in direction. This measures search interest only.`}
            </p>}
            <p>{trend.observation}</p>
            {trend.applicability&&<p>{trend.applicability}</p>}
            {trend.brand_action&&<p>Research note · {trend.brand_action.measure}</p>}<TrendEvidence trend={trend} sources={snapshot.sources}/>
          </details>        </article>)}
        {snapshot.missing.map((message,i)=><p role="status" key={i}>{message}</p>)}
        <details><summary>Source verification · {snapshot.sources.length} pages</summary><div className="trend-source-list">{snapshot.sources.map(source=><div className="trend-source" key={source.id}><a href={source.url} target="_blank" rel="noreferrer">{source.title||source.domain} ↗</a><small>{snapshot.new_source_ids?.includes(source.id)?"New · ":""}{source.access} · {source.freshness} · {source.published_date||"Date unavailable"}</small><p>{source.reason}</p></div>)}{snapshot.rejected.map((r,i)=><p key={i}>{r.name} · {r.reason}</p>)}</div></details>
        {snapshot.status==="ready"&&(!snapshot.scope.mode||snapshot.scope.mode==="campaign")?<a className="secondary-button" href={`/?brand=${encodeURIComponent(brand)}&trend_snapshot=${encodeURIComponent(snapshot.id)}`}>Review creative with these trends <ArrowRight size={15}/></a>:snapshot.status!=="ready"&&snapshot.sources.length>0&&<button className="secondary-button" disabled={busy} onClick={()=>void revalidate(snapshot.id)}>Retry source verification</button>}<p className="review-muted">{snapshot.notice}</p></article>)}</section></div>
    </main></div></WorkspaceShell>;
}







