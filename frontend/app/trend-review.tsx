"use client";

import {RecommendationText, type RecommendationReview} from "./recommendation";

export type TrendMode = "overall"|"category"|"campaign";
export type TrendScope = {instagram_accounts?:string;mode?:TrendMode;objective:string;audience:string;channel:string;market:string;focus:string;category?:string};
export type TrendSource = {id:string;title:string;url:string;domain:string;access:string;published_date:string|null;date_method:string;freshness:string;reason:string};
export type TrendRecord = {
  social?:{tag:string;missing?:string;median?:number;count?:number;creators?:number;commented?:number;examples?:{date:string;url:string;likes:number;comments:number}[]};
  interest?:{term:string;geo:string|null;missing:string;change?:number;prior?:number;recent?:number;end?:string;direction?:string};
  score?:{points:number;coverage:number;parts:Record<string,number|null>};
  id:string;name:string;observation:string;applicability:string;signal_type:string;support:string;brand_action?:{placement:string;change:string;measure:string};evidence:{source_id:string;excerpt:string;passage_id?:string}[]};
export type TrendSnapshot = {instagram_profiles?:import("./trends/instagram-results").ProfileTracking;id:string;created_at:string;scope:TrendScope;searched_date:string;expires_date:string;provider:string;status:string;sources:TrendSource[];trends:TrendRecord[];rejected:{name:string;reason:string}[];queries:string[];missing:string[];notice:string;new_source_ids?:string[]};
type TrendAssessment = {trend_id:string;status:string;observation:string;reason:string;evidence_ids:string[];source_ids:string[];recommendation:string;validation:string;reference_status:string;verification?:{verdict:string;reason:string};recommendation_review?:{status:string;reason:string};brand_recommendation_review?:RecommendationReview;capability_review?:{status:string;reason:string;unverified_terms:string[]}};
export type TrendResult = {status:string;relevance?:Record<string,"relevant"|"worth_testing"|"skip">;research_id:string|null;scope?:TrendScope;searched_date?:string;trends:TrendRecord[];sources:TrendSource[];assessments:TrendAssessment[];recommendations:TrendAssessment[];missing:string[];notice?:string};

const title = (value:string) => value.replaceAll("_"," ").replace(/^./,letter=>letter.toUpperCase());

export function TrendEvidence({trend,sources}:{trend:TrendRecord;sources:TrendSource[]}) {
  return <div className="trend-evidence"><p>{trend.observation}</p><small>{title(trend.signal_type)} · {trend.support==="multi_source"?"Multiple source publishers":"Single-source example or overlapping coverage"}</small>{trend.evidence.map(ref=>{
    const source=sources.find(s=>s.id===ref.source_id);
    return source&&<div className="trend-source" key={ref.passage_id||`${ref.source_id}:${ref.excerpt}`}><q>{ref.excerpt}</q><a href={source.url} target="_blank" rel="noreferrer">{source.id} · {source.title} ↗</a><small>{source.domain} · {source.published_date||"Date unavailable"}</small></div>;
  })}</div>;
}

export function TrendReview({result,brand,reportId,regionIds,onEvidence}:{result?:TrendResult|null;brand:string;reportId?:string;regionIds:string[];onEvidence:(id:string)=>void}){
  const library=`/trends?${new URLSearchParams({brand,...(reportId?{report:reportId}:{})})}`;
  if(!result||!result.research_id)return <div className="strategy-empty"><b>Trend evidence unavailable</b><p>{result?.missing.join(" ")||"Research recent industry and audience signals for this company's campaign context."}</p>{brand&&<a className="secondary-button" href={library}>Open trend research</a>}</div>;
  const relevanceOrder={relevant:0,worth_testing:1,skip:2};
  const trends=[...result.trends].sort((a,b)=>(relevanceOrder[result.relevance?.[a.id]||"skip"])-(relevanceOrder[result.relevance?.[b.id]||"skip"]));
  return <div className="result-content strategy trend-review"><div className="strategy-intro"><h4>Current trend intelligence</h4><p>{result.searched_date} · {result.scope?.market} · {result.scope?.channel}</p><a className="link-button" href={library}>Manage trend research ↗</a></div>
    <div className="historical-summary"><div><span>Source-linked signals</span><b>{result.trends.length}</b></div><div><span>Creative assessments</span><b>{result.assessments.length}</b></div><div><span>Test ideas</span><b>{result.recommendations.length}</b></div></div>
    {result.missing.map(message=><p className="review-muted" key={message}>{message}</p>)}
    {trends.map((trend,i)=>{const relevance=result.relevance?.[trend.id];const assessment=result.assessments.find(a=>a.trend_id===trend.id);return <details className="review-accordion trend-card" key={trend.id} open={i===0}><summary><b>{trend.name}</b><small>{relevance?title(relevance):assessment?title(assessment.status):"Not assessed"}</small></summary><div className="review-expanded"><TrendEvidence trend={trend} sources={result.sources}/><p><strong>Campaign relevance</strong>{trend.applicability}</p>{assessment&&<><p><strong>What is visible in your creative</strong>{assessment.observation}</p><p><strong>How it relates to the signal</strong>{assessment.reason}</p>{relevance==="skip"&&assessment.recommendation_review&&<p className="review-muted">{assessment.recommendation_review.reason}</p>}{assessment.capability_review&&<div className="evaluation-missing"><b>Product capabilities to confirm</b><p>{assessment.capability_review.unverified_terms.join(", ")}</p><p>{assessment.capability_review.reason}</p></div>}{assessment.verification&&<p className="review-muted">Visual evidence review · {assessment.verification.verdict}: {assessment.verification.reason}</p>}{assessment.evidence_ids.length>0&&<div className="review-evidence">{assessment.evidence_ids.map(id=>regionIds.includes(id)?<button key={id} onClick={()=>onEvidence(id)}>Highlight {id}</button>:<span key={id}>{id}</span>)}</div>}{assessment.recommendation&&((relevance&&relevance!=="skip")||(!relevance&&assessment.status==="opportunity"))&&<RecommendationText text={assessment.recommendation} review={assessment.brand_recommendation_review} evidenceReview={assessment.recommendation_review} validation={assessment.validation}/>}</>}</div></details>})}
    <p className="disclaimer">{result.notice}</p>
  </div>;
}



