"use client";
import { WorkspaceShell } from "../workspace-shell";

import {useEffect, useState} from "react";
import {ArrowUpRight, FileUp, ScanLine} from "lucide-react";

const API = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
const metricInfo = [
  ["ctr", "CTR", "%", "At least"], ["cpc", "CPC", "", "At most"],
  ["conversion_rate", "Conversion rate", "%", "At least"], ["cpa", "CPA", "", "At most"], ["roas", "ROAS", "×", "At least"]
] as const;
type MetricKey = typeof metricInfo[number][0];
type Metrics = {impressions:number|null; clicks:number|null; conversions:number|null; spend:number|null; revenue:number|null} & Record<MetricKey,number|null>;
type Match = {report_id:string; image_index:number};
type Context = {objective:string; audience:string; channel:string; currency:string; sample_data:boolean};
type Config = Context & {meta_account_id?:string; brand_id:string; baseline_id:string; alert_tolerance_pct:number; targets:Partial<Record<MetricKey,number|null>>; min_impressions:number; min_clicks:number; min_conversions:number; matches:Record<string,Match>};
type Alert = {metric:MetricKey; status:string; actual:number|null; target:number; relative_change_pct?:number|null};
type Diagnosis = {metric:MetricKey; alerts:(Alert & {comparison:string})[]; creative_check:string; other_check:string; evidence:{observation:string; evidence_ids:string[]; recommendation:string}[]; validation:string};
type Creative = {name:string; metrics:Metrics; alerts:Alert[]; baseline_alerts:Alert[]; diagnosis:Diagnosis[]; match:Match|null; daily:(Metrics & {date:string})[]};
type Baseline = {id:string; name:string; date_start:string; date_end:string; metrics:Metrics; sample_data:boolean};
type Dataset = {id:string; name:string; created_at:string; config:Config; totals:Metrics; creatives:Creative[]; baseline:Baseline|null; dates:string[]; through:string; daily:(Metrics & {date:string})[]; added_rows?:number};
type DatasetList = {id:string; name:string; created_at:string};
type SavedCreative = Match & {name:string; created_at:string};
type History = {id:string; context:Context & {name:string}; date_start:string; date_end:string};

function format(n:number|null, unit="") {return n == null ? "—" : `${n.toLocaleString(undefined,{maximumFractionDigits:2})}${unit}`;}
function info(key:MetricKey) {return metricInfo.find(m=>m[0]===key)!;}
const alertLabels:Record<string,string> = {below_target:"Underperforming",on_target:"Within threshold",insufficient_data:"Insufficient data",insufficient_baseline:"Insufficient baseline",unavailable:"Unavailable"};
async function jsonResponse(r:Response) {const data=await r.json(); if(!r.ok)throw Error(typeof data.detail==="string"?data.detail:"Check your inputs and try again."); return data;}
function AlertRows({alerts, label}: {alerts:Alert[];label:string}) {
  if(!alerts.length) return null;
  return <div className="alert-list"><h4>{label}</h4>{alerts.map(a=><div key={a.metric} className={`alert-row ${a.status==='below_target'?'under':''}`}><b>{info(a.metric)[1]}</b><span>{alertLabels[a.status] || a.status}</span><small>{format(a.actual,info(a.metric)[2])} vs {format(a.target,info(a.metric)[2])}{a.relative_change_pct != null && ` (${a.relative_change_pct>0?'+':''}${a.relative_change_pct}%)`}</small></div>)}</div>;
}

export default function Monitoring() {
  const [brand,setBrand]=useState(""); const [ready,setReady]=useState(false); const [company,setCompany]=useState("Unassigned campaigns");
  const [datasets,setDatasets]=useState<DatasetList[]>([]); const [saved,setSaved]=useState<SavedCreative[]>([]); const [history,setHistory]=useState<History[]>([]);
  const [data,setData]=useState<Dataset|null>(null); const [config,setConfig]=useState<Config|null>(null);
  const [busy,setBusy]=useState(false); const [error,setError]=useState(""); const [message,setMessage]=useState("");
  const [metaId,setMetaId]=useState(""); const [metaToken,setMetaToken]=useState(""); const [metaDays,setMetaDays]=useState(30); const [metaResult,setMetaResult]=useState<{account:{id:string;name:string;currency:string;status:number};row_count:number;days:number;dataset:Dataset|null}|null>(null);
  const [sample,setSample]=useState(false); const [chartMetric,setChartMetric]=useState<MetricKey>('ctr');
  const scope=(id:string)=>`brand_id=${encodeURIComponent(id)}`;
  async function refresh(id:string) {
    const [list,creatives]=await Promise.all([fetch(`${API}/api/monitoring?${scope(id)}`).then(jsonResponse),fetch(`${API}/api/monitoring/creatives?${scope(id)}`).then(jsonResponse)]);
    setDatasets(list);setSaved(creatives);
    if(id){const [profile,past]=await Promise.all([fetch(`${API}/api/brands/${encodeURIComponent(id)}`).then(jsonResponse),fetch(`${API}/api/brands/${encodeURIComponent(id)}/history`).then(jsonResponse)]);setCompany(profile.name);setHistory(past);}
    return list;
  }
  useEffect(()=>{const params=new URLSearchParams(window.location.search);const requested=params.get('brand')||'';const id=requested==='unassigned'?'':requested;setBrand(id);setMetaId(params.get('meta_account')||'');setBusy(true);refresh(id).then(async(list:DatasetList[])=>{const dataset=params.get('dataset')||list[0]?.id;if(dataset){const d=await fetch(`${API}/api/monitoring/${encodeURIComponent(dataset)}?${scope(id)}`).then(jsonResponse);setData(d);setConfig(d.config);}}).catch(e=>setError(e.message||'Cannot load monitoring.')).finally(()=>{setBusy(false);setReady(true);});},[]);
  async function open(id:string) {
    if(!id){setData(null);setConfig(null);return;}
    setBusy(true);setError('');setMessage('');
    try{const d=await fetch(`${API}/api/monitoring/${encodeURIComponent(id)}?${scope(brand)}`).then(jsonResponse);setData(d);setConfig(d.config);}catch(e){setError(e instanceof Error?e.message:'Could not open campaign.');}finally{setBusy(false);}
  }
  async function upload(file:File, append=false) {
    setBusy(true);setError('');setMessage('');
    try{const body=new FormData();body.append('file',file);body.append('brand_id',brand);body.append('sample_data',String(sample));
      const url=append&&data?`${API}/api/monitoring/${data.id}/append?${scope(brand)}`:`${API}/api/monitoring/import`;
      const d:Dataset=await fetch(url,{method:'POST',body}).then(jsonResponse);setData(d);if(!append)setConfig(d.config);await refresh(brand);setMessage(append?`${d.added_rows} new daily rows added. Performance refreshed.`:'Campaign imported. Set targets and match saved creatives.');
    }catch(e){setError(e instanceof Error?e.message:'Could not import CSV.');}finally{setBusy(false);}
  }
  async function connectMeta(e:React.FormEvent) {
    e.preventDefault();setBusy(true);setError('');setMessage('');setMetaResult(null);
    try {const result=await fetch(`${API}/api/monitoring/meta`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token:metaToken.trim(),account_id:metaId.trim(),brand_id:brand,days:metaDays})}).then(jsonResponse);setMetaResult(result);if(result.dataset){setData(result.dataset);setConfig(result.dataset.config);await refresh(brand);setMessage('Meta campaign snapshot imported.');}}
    catch(e){setError(e instanceof Error?e.message:'Could not connect to Meta.');}finally{setMetaToken('');setBusy(false);}
  }
  async function save() {
    if(!data||!config)return;setBusy(true);setError('');setMessage('');
    try{const d=await fetch(`${API}/api/monitoring/${data.id}?${scope(brand)}`,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(config)}).then(jsonResponse);setData(d);setConfig(d.config);setMessage('Campaign settings saved.');}catch(e){setError(e instanceof Error?e.message:'Could not save settings.');}finally{setBusy(false);}
  }
  async function replay(date:string) {
    if(!data)return;setBusy(true);setError('');
    try{setData(await fetch(`${API}/api/monitoring/${data.id}?${scope(brand)}&through=${encodeURIComponent(date)}`).then(jsonResponse));}catch(e){setError(e instanceof Error?e.message:'Could not replay campaign.');}finally{setBusy(false);}
  }
  function changeMatch(name:string,value:string) {if(!config)return;const matches={...config.matches};if(!value)delete matches[name];else{const [report_id,index]=value.split('|');matches[name]={report_id,image_index:Number(index)};}setConfig({...config,matches});}
  function selectBaseline(id:string) {if(!config)return;setConfig({...config,baseline_id:id});}
  const alertCount=data?.creatives.filter(c=>[...c.alerts,...c.baseline_alerts].some(a=>a.status==='below_target')).length||0;
  const priorities=(data?.creatives||[]).flatMap((creative,index)=>creative.diagnosis.map(diagnosis=>{
    const item=[...diagnosis.alerts].sort((a,b)=>Math.abs(b.relative_change_pct||0)-Math.abs(a.relative_change_pct||0))[0];
    return {creative,index,item};
  })).filter(row=>row.item).sort((a,b)=>Math.abs(b.item.relative_change_pct||0)-Math.abs(a.item.relative_change_pct||0));
  const peak=Math.max(0,...(data?.daily.map(d=>d[chartMetric]??0)||[]));
  const workspace=brand?`/?brand=${encodeURIComponent(brand)}`:'/?brand=unassigned';
  if(!ready)return <div className="directory-loading">Loading campaign performance…</div>;
  return <WorkspaceShell brand={brand} name={company} section="monitoring"><div className="app-shell review-app monitor-app">
    <main className="container monitor" id="monitoring"><section className="review-title"><div><h1>Campaign monitoring</h1><p>Find which published creative needs attention and check the report behind it.</p></div></section>
      {data&&<section className="panel qa-action-panel" aria-label="Campaign priorities"><h2>What to check first</h2>
        {priorities.length?<ul className="qa-priority-list">{priorities.slice(0,3).map(({creative,index,item})=><li key={`${creative.name}:${item.metric}`}>
          <div><strong>{creative.name}</strong><p>{info(item.metric)[1]} · {format(item.actual,info(item.metric)[2])} vs {format(item.target,info(item.metric)[2])} {item.comparison}</p></div>
          <a href={`#monitor-creative-${index}`}>Inspect alert</a>
        </li>)}</ul>:<p>{!Object.values(data.config.targets).some(value=>value!=null)&&!data.baseline?"Set a target or add a historical baseline to check performance.":
          data.creatives.some(creative=>[...creative.alerts,...creative.baseline_alerts].some(a=>a.status.startsWith('insufficient')))?"There are no below-target alerts. Some checks still need more data.":"No creative is below its configured threshold in this period."}</p>}
      </section>}
      
      <section className="panel monitor-intake"><div><h2>Campaign data</h2><p>Upload daily performance for one campaign and currency, then add new days as results arrive.</p><details><summary>CSV format &amp; example</summary><code>creative,date,impressions,clicks,conversions,spend,revenue</code><p>Use YYYY-MM-DD and one row per creative per date. Include explicit zero values.</p><a href="/campaign-sample.csv" download>Download simulated CSV</a></details></div><div className="monitor-upload"><label>Saved campaigns<select value={data?.id||''} disabled={busy} onChange={e=>void open(e.target.value)}><option value="">Choose a campaign</option>{datasets.map(d=><option key={d.id} value={d.id}>{d.name} · {new Date(d.created_at).toLocaleDateString()}</option>)}</select></label><label className="monitor-checkbox"><input type="checkbox" checked={sample} onChange={e=>setSample(e.target.checked)}/> Simulated sample data</label><label className="brand-save upload-button"><FileUp size={16}/> Import new campaign<input type="file" accept=".csv,text/csv" disabled={busy} onChange={e=>{const f=e.target.files?.[0];if(f)void upload(f);e.target.value='';}}/></label></div></section>
      {error&&<p role="alert" className="monitor-error">{error}</p>}{message&&<p role="status" className="monitor-success">{message}</p>}{busy&&<p role="status" className="score-note">Updating campaign…</p>}
      {data&&config&&<><section className="monitor-overview"><div className="monitor-title"><div><h2>{data.name}</h2><p>{data.config.meta_account_id?'Meta Ads snapshot · ':data.config.sample_data?'Simulated sample data · ':''}{data.dates[0]} to {data.through} · {alertCount} creative{alertCount===1?'':'s'} flagged</p></div>{!data.config.meta_account_id&&<label className="brand-save upload-button"><FileUp size={16}/> Add daily data<input type="file" accept=".csv,text/csv" disabled={busy} onChange={e=>{const f=e.target.files?.[0];if(f)void upload(f,true);e.target.value='';}}/></label>}</div><div className="monitor-stats">{metricInfo.map(([key,label,unit])=><div key={key}><span>{label}</span><b>{format(data.totals[key],unit)}</b></div>)}</div><details className="monitor-raw"><summary>Raw campaign totals</summary><div className="monitor-stats">{(['impressions','clicks','conversions','spend','revenue'] as const).map(k=><div key={k}><span>{k}</span><b>{format(data.totals[k])}</b></div>)}</div></details></section>
      <section className="panel monitor-timeline"><div className="monitor-title"><div><h2>Performance over time</h2><p>Replay results through any imported date. Daily ratios use each day's raw totals.</p></div><div className="monitor-time-controls"><label>Replay through<select disabled={busy} value={data.through} onChange={e=>void replay(e.target.value)}>{data.dates.map(d=><option key={d}>{d}</option>)}</select></label><label>Metric<select value={chartMetric} onChange={e=>setChartMetric(e.target.value as MetricKey)}>{metricInfo.map(([k,l])=><option value={k} key={k}>{l}</option>)}</select></label></div></div><div className="monitor-chart" aria-label={`Daily ${info(chartMetric)[1]}`}>
        {data.daily.slice(-30).map(d=><div className="monitor-chart-row" key={d.date}><span>{d.date.slice(5)}</span><div className="monitor-chart-track"><div style={{width:`${peak&&d[chartMetric]!=null?100*d[chartMetric]!/peak:0}%`}}/></div><b>{format(d[chartMetric],info(chartMetric)[2])}</b></div>)}
      </div>{data.daily.length>30&&<small>Showing the latest 30 days in this replay.</small>}</section>
      <details className="panel monitor-settings" open={!Object.values(data.config.targets).some(v=>v!=null)&&!data.baseline}><summary><h2>Goals, thresholds &amp; historical baseline</h2></summary><p>Configure KPI targets, allowable deviation and minimum exposure. Historical comparisons require matching campaign context.</p><div className="target-grid">{metricInfo.map(([k,l,u,dir])=><label key={k}>{l} <small>{dir} {u}</small><input type="number" min="0" max={u==='%'?100:undefined} step="any" value={config.targets[k]??''} onChange={e=>setConfig({...config,targets:{...config.targets,[k]:e.target.value===''?null:Number(e.target.value)}})} placeholder="No target"/></label>)}</div><div className="threshold-grid">{([['min_impressions','Minimum impressions'],['min_clicks','Minimum clicks'],['min_conversions','Minimum conversions'],['alert_tolerance_pct','Alert tolerance %']] as const).map(([k,l])=><label key={k}>{l}<input type="number" min="0" step={k==='alert_tolerance_pct'?'any':'1'} value={config[k]} onChange={e=>setConfig({...config,[k]:Number(e.target.value)})}/></label>)}</div>
        <div className="monitor-context"><label>Historical baseline<select value={config.baseline_id} onChange={e=>selectBaseline(e.target.value)}><option value="">None</option>{history.map(h=><option key={h.id} value={h.id}>{h.context.name} · {h.date_end}{h.context.sample_data?' · sample':''}</option>)}</select></label>{brand&&!history.length&&<p><a href={`/history?brand=${encodeURIComponent(brand)}`}>Import earlier campaign history</a> to create a performance baseline.</p>}{(['objective','audience','channel','currency'] as const).map(k=><label key={k}>{k==='channel'?'Placement':k[0].toUpperCase()+k.slice(1)}<input value={config[k]} disabled={k==='currency'&&!!config.meta_account_id} maxLength={k==='currency'?3:1000} placeholder={k==='currency'?'USD':''} onChange={e=>setConfig({...config,[k]:k==='currency'?e.target.value.toUpperCase():e.target.value})}/></label>)}{config.baseline_id&&<button className="secondary-button" onClick={()=>{const h=history.find(h=>h.id===config.baseline_id);if(h)setConfig({...config,objective:h.context.objective,audience:h.context.audience,channel:h.context.channel,currency:h.context.currency});}}>Use baseline context if comparable</button>}<label className="monitor-checkbox"><input type="checkbox" checked={config.sample_data} disabled={!!config.meta_account_id} onChange={e=>setConfig({...config,sample_data:e.target.checked})}/> Simulated data</label></div><button className="brand-save" disabled={busy} onClick={()=>void save()}>Save settings</button></details>
      {data.baseline&&<section className="panel monitor-baseline"><h3>Historical baseline · {data.baseline.name}</h3><p>{data.baseline.date_start} – {data.baseline.date_end}{data.baseline.sample_data?' · simulated':''}. Observational reference from a prior matching campaign.</p><div className="monitor-stats">{metricInfo.map(([k,l,u])=><div key={k}><span>{l}</span><b>{format(data.baseline!.metrics[k],u)}</b></div>)}</div></section>}
      <section className="monitor-results"><div className="monitor-title"><div><h2>Creative performance</h2><p>Open a flagged metric to see evidence and suggested investigations.</p></div><button className="brand-save" disabled={busy} onClick={()=>void save()}>Save matches</button></div>{data.creatives.map((c,index)=>{const match=config.matches[c.name];return <article className="panel performance-card" id={`monitor-creative-${index}`} key={c.name}><div className="performance-head"><div><h3>{c.name}</h3><p>{c.diagnosis.length?`${c.diagnosis.length} KPI${c.diagnosis.length===1?'':'s'} flagged`:'No flagged KPI in this period'}</p></div><span className={`monitor-badge ${c.diagnosis.length?'warning':''}`}>{c.diagnosis.length?'Review':'No alert'}</span></div><div className="creative-metrics">{metricInfo.map(([k,l,u])=><div key={k}><span>{l}</span><b>{format(c.metrics[k],u)}</b></div>)}</div><label className="match-label">Linked creative report<select value={match?`${match.report_id}|${match.image_index}`:''} onChange={e=>changeMatch(c.name,e.target.value)}><option value="">Unmatched</option>{saved.map(s=><option key={`${s.report_id}|${s.image_index}`} value={`${s.report_id}|${s.image_index}`}>{s.name} · {new Date(s.created_at).toLocaleDateString()}</option>)}</select></label>{c.match&&<a className="report-link" href={`/?report=${encodeURIComponent(c.match.report_id)}&image=${c.match.image_index}`}>Open creative analysis <ArrowUpRight size={13}/></a>}
        {c.diagnosis.map(d=><details className="diagnosis-card" key={d.metric}><summary><b>{info(d.metric)[1]} needs review</b><span>{d.alerts.map(a=>`${format(a.actual,info(d.metric)[2])} vs ${format(a.target,info(d.metric)[2])} ${a.comparison}`).join(' · ')}</span></summary><div><h4>Creative checks</h4><p>{d.creative_check}</p>{d.evidence.length?d.evidence.map((e,i)=><div className="diagnosis-evidence" key={i}><b>{e.observation}</b><p>Evidence {e.evidence_ids.join(', ')}</p>{e.recommendation&&<p>{e.recommendation}</p>}</div>):<p className="score-note">No supported matching creative concern is available. Inspect the linked report or add a match.</p>}<h4>Campaign checks</h4><p>{d.other_check}</p><h4>Validate improvement</h4><p>{d.validation}</p></div></details>)}
        <details className="daily-table"><summary>All metric checks</summary><AlertRows alerts={c.alerts} label="Targets"/><AlertRows alerts={c.baseline_alerts} label="Historical baseline"/>{!c.alerts.length&&!c.baseline_alerts.length&&<p>Add a target or baseline to enable alerts.</p>}</details><details className="daily-table"><summary>Daily breakdown · {c.daily.length} days</summary><div className="table-scroll"><table><thead><tr><th>Date</th><th>Impressions</th><th>Clicks</th><th>Conversions</th><th>Spend</th>{metricInfo.map(([k,l])=><th key={k}>{l}</th>)}</tr></thead><tbody>{c.daily.map(d=><tr key={d.date}><td>{d.date}</td><td>{format(d.impressions)}</td><td>{format(d.clicks)}</td><td>{format(d.conversions)}</td><td>{format(d.spend)}</td>{metricInfo.map(([k,,u])=><td key={k}>{format(d[k],u)}</td>)}</tr>)}</tbody></table></div></details></article>;})}<p className="monitor-footnote">Alerts use saved targets, minimum exposure and available historical comparisons. Investigations are hypotheses and should be tested before changing a campaign.</p></section></>}
    </main></div></WorkspaceShell>;
}
