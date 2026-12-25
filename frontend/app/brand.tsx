"use client";
import {useEffect, useState} from "react";
import type {LogoMatch} from "./measured-details";
import {DocumentRuleReview,contextLabels,sourceLink,sourceLocation,type ApprovedRule,type Candidate,type ContextCandidate,type ContextField,type Extraction,type RuleSource} from "./pdf-review";

export const areas = [
  ["logo", "Logo use"], ["colors", "Brand colors"], ["typography", "Typography"],
  ["tone", "Voice and tone"], ["required_wording", "Required wording"],
  ["prohibited_wording", "Prohibited wording"], ["imagery", "Imagery style"],
  ["composition", "Layout and composition"], ["cta", "Call to action"], ["other", "Other brand rule"]
] as const;
type Source = RuleSource;
type Company = Record<ContextField,string> & {research_source:string};
const emptyCompany:Company={description:'',website:'',industry:'',products:'',audience:'',audience_needs:'',audience_interests:'',research_source:''};
type GuidelineDocument={filename:string;sha256:string;page_count:number};
type Profile = {guideline_documents?:GuidelineDocument[];id: string; name: string; rules: Record<string,string>; sources?: Record<string,Source>; company?: Company; company_sources?:Partial<Record<ContextField,Source>>; logo_reference?: string; approved_rules?: ApprovedRule[]};
export function readLogo(file: File): Promise<string> { return new Promise((resolve,reject)=>{ if (!['image/png','image/jpeg'].includes(file.type) || file.size > 1000000) {reject(Error('Choose a PNG or JPEG under 1 MB.'));return;} const r=new FileReader(); r.onload=()=>resolve(String(r.result)); r.onerror=()=>reject(Error('Could not read image.')); r.readAsDataURL(file); }); }
export type BrandResult = {review_status?: string; score: number | null; passed: number; assessed: number; total: number; notice: string; checks: {area: string; rule: string; status: string; evidence_ids: string[]; observation: string; reason: string; method?:string; typography_measurement?:{fonts:Record<string,number>;method:string}; logo_measurement?:LogoMatch; color_measurement?: {palette:{hex:string;fraction:number}[];specified_colors:{hex:string;near_pixel_fraction:number}[];logo_foreground_palette?:{hex:string;fraction:number}[];method:string;limitation:string}}[]};

export function BrandEditor({api, selected, onSelect, locked=false, expanded=false, mode="all", saveLabel}: {api: string; selected: string; onSelect: (id: string) => void; locked?: boolean; expanded?:boolean; mode?:"all"|"company"|"guidelines"; saveLabel?:string}) {
  const [profiles, setProfiles] = useState<Profile[]>([]);
  const [name, setName] = useState("");
  const [company, setCompany] = useState<Company>(emptyCompany);
  const [companySources,setCompanySources] = useState<Partial<Record<ContextField,Source>>>({});
  const [logoReference, setLogoReference] = useState('');
  const [rules, setRules] = useState<Record<string,string>>({});
  const [sources, setSources] = useState<Record<string,Source>>({});
  const [approvedRules, setApprovedRules] = useState<ApprovedRule[]>([]);
  const [documents,setDocuments]=useState<GuidelineDocument[]>([]);
  const [extracted, setExtracted] = useState<Extraction | null>(null);
  const [extracting, setExtracting] = useState(false);
  const [editing, setEditing] = useState("");
  const [message, setMessage] = useState("");
  const [saving,setSaving]=useState(false);
  async function load() { try { const r = await fetch(`${api}/api/brands`); if (!r.ok) throw Error(); setProfiles(await r.json()); } catch { setMessage("Could not load brand profiles."); } }
  useEffect(() => { void load(); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (selected && !editing) { const p = profiles.find(x => x.id === selected); if (p) {setEditing(p.id); setName(p.name); setRules(p.rules); setSources(p.sources || {}); setCompany({...emptyCompany,...p.company}); setCompanySources(p.company_sources||{}); setLogoReference(p.logo_reference || ''); setApprovedRules(p.approved_rules || []);setDocuments(p.guideline_documents||[]);} } }, [selected, profiles, editing]);
  function select(id: string) { onSelect(id); const p = profiles.find(x => x.id === id); setEditing(p?.id || ""); setName(p?.name || ""); setCompany({...emptyCompany,...p?.company}); setCompanySources(p?.company_sources||{}); setRules(p?.rules || {}); setSources(p?.sources || {}); setLogoReference(p?.logo_reference || ''); setApprovedRules(p?.approved_rules || []);setDocuments(p?.guideline_documents||[]); setExtracted(null); setMessage(""); }
  async function extract(file: File) {
    setExtracting(true); setMessage(""); setExtracted(null);
    try { const body = new FormData(); body.append("file", file); const r = await fetch(`${api}/api/brands/extract-document`, {method: "POST", body}); const data = await r.json(); if (!r.ok) throw Error(typeof data.detail === "string" ? data.detail : "Could not read the document."); setExtracted(data);setDocuments(previous=>previous.some(doc=>doc.sha256===data.sha256)?previous:[...previous,{filename:data.filename,sha256:data.sha256,page_count:data.page_count}]); }
    catch (e) { setMessage(e instanceof Error ? e.message : "Could not read the document."); } finally { setExtracting(false); }
  }
  async function reviewDocument(filename:string,sha256:string){
    setExtracting(true);setMessage("");
    try{
      const response=await fetch(`${api}/api/brands/guidelines/${sha256}`);
      if(!response.ok)throw Error("This document could not be reopened.");
      await extract(new File([await response.blob()],filename));
    }catch(e){setMessage(e instanceof Error?e.message:"Could not reopen the document.");setExtracting(false);}
  }
  function apply(candidate: Candidate, text: string) {
    if (!extracted || !text) return;
    const next = [rules[candidate.area]?.trim(), text].filter(Boolean).join('\n');
    if (next.length > 1000) { setMessage('This area exceeds 1,000 characters. Shorten it before adding another rule.'); return; }
    if (approvedRules.some(x=>x.area===candidate.area && x.text===text)) { setMessage('This rule is already added.'); return; }
    setRules({...rules, [candidate.area]: next});
    setApprovedRules([...approvedRules, {area:candidate.area,text,source:{filename:extracted.filename,sha256:extracted.sha256,page:candidate.page,locator:candidate.locator,excerpt:candidate.excerpt??candidate.text}}]);
    setMessage('Rule added. Save the brand to keep it.');
  }
  function useContext(candidate:ContextCandidate) {
    if(!extracted)return;
    setCompany(previous=>({...previous,[candidate.field]:candidate.text}));
    setCompanySources(previous=>({...previous,[candidate.field]:{filename:extracted.filename,sha256:extracted.sha256,
      page:candidate.page,locator:candidate.locator,excerpt:candidate.text.slice(0,1000),note:candidate.note}}));
    setMessage(`${contextLabels[candidate.field]} added. Save the workspace to keep it.`);
  }
  function editCompanyField(key:ContextField,value:string) {
    setCompany(previous=>({...previous,[key]:value}));
    setCompanySources(previous=>({...previous,[key]:undefined}));
  }
  function updateApproved(index:number, text:string) {
    if (!text.trim()) return;
    const item=approvedRules[index]; const current=rules[item.area] || ''; const pos=current.indexOf(item.text);
    if(pos<0 || current.length-item.text.length+text.length>1000) {setMessage('Could not update this rule; check the area length.');return;}
    setRules({...rules,[item.area]:current.slice(0,pos)+text+current.slice(pos+item.text.length)});
    setApprovedRules(approvedRules.map((x,i)=>i===index?{...x,text}:x));
  }
  async function save() {
    if (locked && !editing) { setMessage("Company profile is still loading."); return; }
    if (!name.trim()) { setMessage("Enter a brand name first."); return; }
    if (approvedRules.some(x=>!x.text.trim())) {setMessage("Approved rules cannot be empty.");return;}
    setSaving(true);
    try {
      const r = await fetch(`${api}/api/brands${editing ? `/${editing}` : ""}`, {method: editing ? "PUT" : "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({name, rules, sources, company, company_sources:companySources, logo_reference:logoReference, approved_rules:approvedRules,guideline_documents:documents})});
      if (!r.ok) {const data=await r.json();throw Error(typeof data.detail==="string"?data.detail:"Could not save the profile. Check your entries and try again.");}
      const p: Profile = await r.json(); await load(); setEditing(p.id); onSelect(p.id); setMessage("Brand profile saved and selected.");
    } catch (e) { setMessage(e instanceof Error ? e.message : "Could not save the profile."); } finally {setSaving(false);}
  }
  const documentSources=new Map<string,{filename:string;sha256:string;page_count?:number}>();
  for(const doc of documents)documentSources.set(doc.sha256,doc);
  for(const source of [...Object.values(sources),...approvedRules.map(rule=>rule.source)])
    if(!documentSources.has(source.sha256))documentSources.set(source.sha256,{filename:source.filename,sha256:source.sha256});
  return <details className="brief-form brand-form" open={expanded || undefined}><summary>{mode==="company"?"Company information":"Brand guidelines"} <small>{editing && name ? name : "Loading company…"}</small></summary>
    <p>{mode==="company"?"Update the company context used in future analysis.":locked?"Save approved rules and logo references for every new creative.":"Choose a saved brand or create one."}</p>
    {!locked && <label className="brand-label">Selected brand<select value={selected} onChange={e => select(e.target.value)}><option value="">No brand selected / create new</option>{profiles.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select></label>}
    {mode!=="guidelines"&&<><label className="brand-label">Brand name<input value={name} maxLength={100} onChange={e => setName(e.target.value)} placeholder="e.g. Acme" /></label>
    <div className="company-details"><p>Edit your company context. Changes apply after you update the brand.</p>{([['description','Description',3000],['website','Website',500],['industry','Industry',500],['products','Products or services',1000],['audience','Audience',1000],['audience_needs','Audience needs',1000],['audience_interests','Audience interests',1000]] as const).map(([key,label,max])=><label className="brand-label" key={key}>{label}<textarea rows={key==='description'?3:2} maxLength={max} value={company[key]} onChange={e=>editCompanyField(key,e.target.value)}/>{companySources[key]&&<small><a href={sourceLink(api,companySources[key])} target="_blank" rel="noreferrer">{companySources[key].filename} · {sourceLocation(companySources[key])}</a>{companySources[key].note?` · ${companySources[key].note}`:""}</small>}</label>)}{company.research_source&&<p>Starting source: <a href={company.research_source} target="_blank" rel="noreferrer">Public source ↗</a></p>}</div>
    </>}
    {mode!=="company"&&<>
    <label className="brand-label">Approved logo reference (PNG or JPEG, up to 1 MB)<input type="file" accept="image/png,image/jpeg" onChange={e=>{const f=e.target.files?.[0]; if(f) void readLogo(f).then(setLogoReference).catch(x=>setMessage(x.message)); e.target.value='';}}/></label><p>Upload a tightly cropped approved logo. It is stored with the profile and sent to Azure for visual comparison. Logo checks without a reference require review.</p>{logoReference && <div><img src={logoReference} alt="Approved logo reference" style={{maxWidth:180,maxHeight:100,objectFit:'contain'}}/><button type="button" onClick={()=>setLogoReference('')}>Remove reference</button></div>}
    <section className="brand-document-library"><h3>Guideline documents</h3>{documentSources.size?Array.from(documentSources.values()).map(doc=><article key={doc.sha256}><div><strong>{doc.filename}</strong><small>{doc.page_count?`${doc.page_count} pages`:"Source document"}</small></div><a className="workspace-text-link" href={`${api}/api/brands/guidelines/${doc.sha256}`} target="_blank" rel="noreferrer">Open original</a><button className="secondary-button" type="button" disabled={extracting} onClick={()=>void reviewDocument(doc.filename,doc.sha256)}>Review rules</button></article>):<p>No source files added yet.</p>}</section>
    <div className="pdf-import"><label className="brand-label">Upload a source file<input type="file" accept=".pdf,.md,.markdown,.txt,.json,application/pdf,application/json,text/plain,text/markdown" disabled={extracting} onChange={e => {const file = e.target.files?.[0]; if (file) void extract(file); e.target.value = "";}}/></label><p>PDF, Markdown, text or JSON, up to 10 MB per file. Searchable PDFs work best. Up to six scanned pages can be read using local OCR when available. Originals are stored locally.</p>
      {extracting && <p>Reading source…</p>}{extracted && <DocumentRuleReview key={extracted.sha256} api={api} extracted={extracted} approvedRules={approvedRules} onApprove={apply} onUseContext={useContext} usedContext={companySources}/>}</div>
    <div className="brief-fields">{areas.map(([id, label], i) => <details className="identity-rule" key={id}><summary><span>{label}</span><small>{rules[id]?.trim()?"Rule saved or drafted":"No rule"}</small></summary><label>{label}<textarea rows={2} maxLength={1000} value={rules[id] || ""} onChange={e => {setRules({...rules, [id]: e.target.value}); setApprovedRules(approvedRules.filter(x=>x.area!==id)); const next = {...sources}; delete next[id]; setSources(next);}} placeholder={`Describe the ${label.toLowerCase()} rule`}/>{sources[id] && <small>Source: <a href={sourceLink(api,sources[id])} target="_blank" rel="noreferrer">{sources[id].filename} · {sourceLocation(sources[id])}</a>.</small>}{approvedRules.map((x,i)=>x.area===id?<div key={i}><small>Approved rule · <a href={sourceLink(api,x.source)} target="_blank" rel="noreferrer">{x.source.filename} · {sourceLocation(x.source)}</a></small><textarea aria-label={`Edit approved ${label} rule`} value={x.text} onChange={e=>updateApproved(i,e.target.value)} /></div>:null)}{approvedRules.some(x=>x.area===id)&&<small>Editing this field removes its individual source links.</small>}</label></details>)}</div>
    </>}
    <button className="brand-save" type="button" disabled={saving||extracting||(locked&&!editing)} onClick={save}>{saving?"Saving…":saveLabel||(editing?"Save changes":"Save brand")}</button>{message && <p role="status">{message}</p>}
  </details>;
}

export function BrandConsistency({result, name, sources, logoReference, approvedRules, api, onEvidence}: {result: BrandResult | null | undefined; name?: string; sources?: Record<string,Source>; logoReference?: string; approvedRules?: ApprovedRule[]; api:string; onEvidence: (id: string) => void}) {
  if (!result) return <div className="strategy-empty"><b>No brand review in this report</b><p>Select a brand profile and analyze a creative to compare it with your rules.</p></div>;
  return <div className="result-content strategy"><div className="strategy-intro"><span className="small-label">BRAND CONSISTENCY · {name || "BRAND"}</span><h4>{result.score === null ? "Score not yet available" : `${result.score} / 10 points`}</h4><p>{result.passed} passed · {result.assessed} of 10 assessed</p>{result.review_status === 'unavailable' && <p>Brand review unavailable. Check the Azure connection; configured checks require manual review.</p>}<p>{result.notice}</p></div>
    {result.checks.map((check, i) => <details className="technique-card report-detail" key={check.area}><summary className="technique-title"><b>{i+1}. {areas.find(a => a[0] === check.area)?.[1] || check.area}</b><span className="assessment-status">{check.status.replaceAll('_',' ')}</span></summary><p><strong>Brand rule</strong>{check.rule || "Not provided"}</p>{check.area==='logo' && logoReference && <div><strong>Approved reference used</strong><p><img src={logoReference} alt="Approved logo reference used in this report" style={{maxWidth:180,maxHeight:100,objectFit:'contain'}}/></p><small>Reference shape, color and surrounding clearance are measured locally. Additional rule conditions may require review.</small></div>}{sources?.[check.area] && <p><strong>Rule source</strong>{sources[check.area].filename} · {sourceLocation(sources[check.area])} · user-applied excerpt</p>}{approvedRules?.filter(x=>x.area===check.area).map((x,i)=><p key={i}><strong>Approved rule source</strong>{x.text} · <a href={sourceLink(api,x.source)} target="_blank" rel="noreferrer">{x.source.filename} · {sourceLocation(x.source)}</a></p>)}{check.logo_measurement&&<div className="measured-panel"><strong>Local logo match</strong><p>{check.logo_measurement.reason}</p>{check.logo_measurement.similarity!=null&&<p>Similarity: {Math.round(check.logo_measurement.similarity*100)}%</p>}{check.logo_measurement.match_quality&&<p>Shape: {check.logo_measurement.match_quality.replaceAll("_"," ")} · {Math.round((check.logo_measurement.shape_overlap??0)*100)}% overlap</p>}{check.logo_measurement.clear_space&&<p>Measured clearance: {check.logo_measurement.clear_space.visible_clearance_logo_heights} logo heights</p>}{check.logo_measurement.status==="candidate"&&<button className="evidence-button" onClick={()=>onEvidence("L1")}>Highlight logo</button>}</div>}{check.typography_measurement&&<div className="measured-panel"><strong>Deterministic source fonts</strong>{Object.entries(check.typography_measurement.fonts).map(([font,count])=><p key={font}>{font} · {count} characters</p>)}</div>}{check.color_measurement&&<div><strong>Local pixel measurements</strong><p>{check.color_measurement.palette.map(x=>`${x.hex} (${(x.fraction*100).toFixed(1)}%)`).join(' · ')}</p>{check.color_measurement.specified_colors.map(x=><p key={x.hex}>{x.hex}: {(x.near_pixel_fraction*100).toFixed(2)}% of sampled pixels nearby</p>)}{check.color_measurement.logo_foreground_palette&&<p><strong>Matched logo pixels</strong>{check.color_measurement.logo_foreground_palette.map(x=>x.hex).join(" · ")}</p>}<small>{check.color_measurement.limitation}</small></div>}{check.observation && <p><strong>Observation</strong>{check.observation}</p>}<p><strong>Reason</strong>{check.reason}</p><div className="evidence">{[...new Set(check.evidence_ids)].map(id => (id.startsWith('T') || id==='L1') ? <button className="evidence-button" key={id} onClick={() => onEvidence(id)}>{id}</button> : <span key={id}>{id}</span>)}</div></details>)}
  </div>;
}
