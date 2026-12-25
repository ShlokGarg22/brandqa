"use client";
import {useState} from 'react';
import {Check, ChevronDown, ExternalLink} from 'lucide-react';
import {areas} from './brand';
export type Candidate = {area:string;text:string;page?:number|null;locator?:string;kind?:string;excerpt?:string};
export const contextLabels = {description:"Company description",website:"Website",industry:"Industry",products:"Products or services",audience:"Intended audience",audience_needs:"Audience needs",audience_interests:"Audience interests"};
export type ContextField = keyof typeof contextLabels;
export type ContextCandidate = {field:ContextField;text:string;locator?:string;page?:number;note?:string};
export type Extraction = {filename:string;sha256:string;page_count:number;pages_without_text:number[];suggestions:Candidate[];context_suggestions:ContextCandidate[];truncated:boolean;notice:string};
export type RuleSource = {filename:string;sha256:string;page?:number|null;locator?:string;excerpt:string;note?:string};
export type ApprovedRule = {area:string;text:string;source:RuleSource};

export function sourceLocation(source:{page?:number|null;locator?:string}) {
  return source.page ? `Page ${source.page}` : source.locator || "Original document";
}

export function sourceLink(api:string, source:{sha256:string;page?:number|null}) {
  return `${api}/api/brands/guidelines/${source.sha256}${source.page ? `#page=${source.page}` : ""}`;
}

export function DocumentRuleReview({api, extracted, onApprove, onUseContext, usedContext, approvedRules=[]}: {api:string; extracted:Extraction; onApprove:(candidate:Candidate, text:string)=>void; onUseContext:(candidate:ContextCandidate)=>void; usedContext:Partial<Record<ContextField,RuleSource>>; approvedRules?:ApprovedRule[]}) {
  const [edits,setEdits]=useState<Record<number,string>>({});
  const documentApproved=approvedRules.filter(rule=>rule.source.sha256===extracted.sha256);
  return <section className="pdf-candidates">
    <header className="pdf-review-heading">
      <div><h3>Review source suggestions</h3><p>{extracted.filename}{extracted.page_count>0?` · ${extracted.page_count} pages`:""} · {extracted.suggestions.length} rule candidates{extracted.truncated?' (first 100 shown)':''}</p></div>
      <span className="pdf-approved-count" role="status"><Check size={16}/>{documentApproved.length} approved</span>
    </header>
    <p className="pdf-review-help">Review the original source before adding a rule or using a company detail.</p>
    <details className="pdf-extraction-notice"><summary>Extraction details</summary><p>{extracted.notice}</p>{extracted.pages_without_text.length>0&&<p>Pages without selectable text: {extracted.pages_without_text.join(', ')}.</p>}</details>
    <div className="pdf-review-list">
      {areas.map(([area,label])=>{
        const items=extracted.suggestions.map((candidate,index)=>({candidate,index})).filter(x=>x.candidate.area===area);
        if(!items.length)return null;
        const approvedCount=documentApproved.filter(rule=>rule.area===area).length;
        return <details className="pdf-rule-group" key={area}>
          <summary><strong>{label}</strong><span>{items.length} candidates{approvedCount?` · ${approvedCount} approved`:''}</span><ChevronDown size={18}/></summary>
          <div className="pdf-rule-cards">{items.map(({candidate,index})=>{
            const value=edits[index]??candidate.text;
            const added=approvedRules.some(rule=>rule.area===area&&rule.text===value.trim());
            return <article className="pdf-candidate" key={index}>
              <div className="pdf-candidate-header"><span>{sourceLocation(candidate)}{candidate.kind?` · ${candidate.kind.replaceAll('_',' ')}`:''}</span><a href={sourceLink(api,{sha256:extracted.sha256,page:candidate.page})} target="_blank" rel="noreferrer">Open original {candidate.page?"page":"file"} <ExternalLink size={14}/></a></div>
              {candidate.excerpt&&<details className="pdf-source-excerpt"><summary>Source excerpt</summary><p>{candidate.excerpt}</p></details>}
              <textarea aria-label={`${label} rule from ${sourceLocation(candidate)}`} rows={3} maxLength={1000} value={value} onChange={e=>setEdits(previous=>({...previous,[index]:e.target.value}))}/>
              <div className="pdf-candidate-actions"><button type="button" disabled={added||!value.trim()} onClick={()=>onApprove(candidate,value.trim())}>{added?<><Check size={16}/> Added</>:<>Approve and add rule</>}</button></div>
            </article>;
          })}</div>
        </details>;
      })}
      {!extracted.suggestions.length&&<p>No explicit rules found in this source.</p>}
      {extracted.context_suggestions?.length>0&&<details className="pdf-rule-group" open><summary><strong>Company details</strong><span>{extracted.context_suggestions.length} suggestions</span><ChevronDown size={18}/></summary>
        <div className="pdf-rule-cards">{extracted.context_suggestions.map(candidate=>{
          const used=usedContext[candidate.field]?.sha256===extracted.sha256;
          return <article className="pdf-candidate" key={candidate.field}>
            <div className="pdf-candidate-header"><span>{contextLabels[candidate.field]} · {sourceLocation(candidate)}</span><a href={sourceLink(api,{sha256:extracted.sha256,page:candidate.page})} target="_blank" rel="noreferrer">Open original <ExternalLink size={14}/></a></div>
            {candidate.note&&<small>{candidate.note}</small>}<p>{candidate.text}</p>
            <div className="pdf-candidate-actions"><button type="button" disabled={used} onClick={()=>onUseContext(candidate)}>{used?"Added to profile":"Use in profile"}</button></div>
          </article>;
        })}</div></details>}
    </div>
  </section>;
}
