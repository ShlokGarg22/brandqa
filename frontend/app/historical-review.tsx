"use client";

import {RecommendationText, type RecommendationReview} from "./recommendation";

export const historicalMetrics = [["ctr", "CTR"], ["cpc", "CPC"], ["conversion_rate", "Conversion rate"], ["cpa", "CPA"], ["roas", "ROAS"]] as const;
export type HistoryContext = {name:string; objective:string; audience:string; channel:string; currency:string; metric:string; sample_data:boolean};
type Metrics = Record<string,number|null>;
type Features = Record<string,string|null>;
export type HistoricalCreative = {id:string; name:string; metrics:Metrics; features:Features; measurements:Record<string,number|null>; date_start:string;date_end:string; text_available:boolean};
export type HistoricalCampaign = {id:string; context:HistoryContext; date_start:string;date_end:string; creatives:HistoricalCreative[];totals:Metrics};
type HistoricalEvidence = {id:string; campaign_id:string; campaign_name:string; creative_id:string; name:string; metrics:Metrics; date_start:string;date_end:string; currency:string;metric:string;sample_data:boolean; comparable:boolean; eligible?:boolean; similarity:{score:number;visual:number;text:number|null;same_asset:boolean};features:Features};
type Pattern = {id:string;label:string;metric:string;better:string;current:string|null;groups:{value:string;label:string;median:number;count:number;evidence_ids:string[]}[]};
type HistoricalRecommendation = {category:string;pattern_id:string;observation:string;recommendation:string;validation:string;evidence_ids:string[];brand_recommendation_review?:RecommendationReview};
export type ImpactLearning = {experiment_id:string;name:string;feature:string;metric:string;sample_data:boolean;observation:string;current_group:string;better_group:string;similarity:number;recommendation:string;validation:string;evidence_ids:string[];brand_recommendation_review?:RecommendationReview;statistics:{p_value:number;ci_low_pp:number;ci_high_pp:number}|null;control:{report_id:string;image_index:number};variant:{report_id:string;image_index:number}};
export type HistoricalResult = {status:string;cohort:(HistoryContext & {campaign_count:number;creative_count:number;eligible_count:number;metric_median:number|null})|null;matches:HistoricalEvidence[];evidence:HistoricalEvidence[];patterns:Pattern[];recommendations:HistoricalRecommendation[];missing:string[];notice:string;learned?:ImpactLearning[]};

export function metricName(metric:string) {return historicalMetrics.find(item=>item[0]===metric)?.[1]||metric;}
export function formatHistoricalMetric(value:number|null|undefined, metric:string, currency="") {
  if (value==null) return "Unavailable";
  if (metric==="ctr"||metric==="conversion_rate") return `${value.toFixed(2)}%`;
  if (metric==="roas") return `${value.toFixed(2)}×`;
  return `${currency} ${value.toFixed(2)}`.trim();
}
export function historicalImage(api:string, brand:string, campaign:string, creative:string) {
  return `${api}/api/brands/${encodeURIComponent(brand)}/history/${encodeURIComponent(campaign)}/creative/${encodeURIComponent(creative)}`;
}

export function HistoricalReview({result,api,brand}:{result?:HistoricalResult|null;api:string;brand:string}) {
  const library = `/history?brand=${encodeURIComponent(brand)}`;
  if (!result || (result.status==="no_history"&&!result.learned?.length)) return <div className="strategy-empty"><b>Build your historical creative library</b><p>Import past campaign images and their performance data, then analyze a new creative with a matching brief.</p>{brand&&<a className="secondary-button" href={library}>Open campaign history</a>}</div>;
  const cohort=result.cohort;
  const evidenceById=new Map(result.evidence.map(e=>[e.id,e]));
  const evidenceLinks=(ids:string[]) => <div className="historical-references">{ids.map(id=>{const e=evidenceById.get(id);return e?<a key={id} href={historicalImage(api,brand,e.campaign_id,e.creative_id)} target="_blank" rel="noreferrer" title={`${e.campaign_name} · ${e.name}`}>{id} · {e.name} · {formatHistoricalMetric(e.metrics[e.metric],e.metric,e.currency)}</a>:null;})}</div>;
  return <div className="result-content strategy historical-review">
    <div className="strategy-intro"><h4>Historical campaign intelligence</h4><p>Past creatives and observed performance from this company.</p><a href={library} className="link-button">Manage campaign history ↗</a></div>
    {!!result.learned?.length&&<section className="impact-learned"><h4>Approved experiment learnings</h4>{result.learned.map(l=><details className="review-accordion" key={l.experiment_id} open><summary><b>{l.name}</b><small>{l.sample_data?'Simulated test':'Controlled test'} · {l.evidence_ids.join(', ')}</small></summary><div className="review-expanded"><p>{l.observation}</p><p>{l.current_group===l.better_group?'Current creative matches the stronger tested feature group.':'Current creative matches the weaker tested feature group.'}</p>{l.recommendation&&<RecommendationText text={l.recommendation} review={l.brand_recommendation_review} validation={l.validation}/>}<a className="link-button" href={`/impact?brand=${encodeURIComponent(brand)}&experiment=${encodeURIComponent(l.experiment_id)}`}>Inspect experiment and evidence ↗</a></div></details>)}</section>}
    {cohort&&<div className="historical-summary"><div><span>{metricName(cohort.metric)} median</span><b>{formatHistoricalMetric(cohort.metric_median,cohort.metric,cohort.currency)}</b></div><div><span>Eligible creatives</span><b>{cohort.eligible_count}/{cohort.creative_count}</b></div><div><span>Comparable campaigns</span><b>{cohort.campaign_count}</b></div>{cohort.sample_data&&<p className="historical-sample">Simulated sample performance</p>}<p>{cohort.channel} · {cohort.audience} · {cohort.objective}</p></div>}
    <h4>Performance-backed test ideas</h4>
    {result.recommendations.length ? result.recommendations.map((rec,i)=><details className="review-accordion historical-proposal" key={rec.pattern_id} open={i===0}><summary><b>{rec.category}</b><small>Exploratory association</small></summary><div className="review-expanded"><p>{rec.observation}</p><RecommendationText text={rec.recommendation} review={rec.brand_recommendation_review} validation={rec.validation}/>{evidenceLinks(rec.evidence_ids)}</div></details>):<p className="review-muted">{result.missing.join(" ") || "No matched historical test idea was found."}</p>}
    {result.patterns.length>0&&<details className="review-accordion"><summary><b>Compare measured patterns</b><small>{result.patterns.length} patterns</small></summary><div className="review-expanded">{result.patterns.map(pattern=><div key={pattern.id} className="historical-pattern"><b>{pattern.label}</b>{pattern.groups.map(group=><div key={group.value} className="historical-group"><div><span>{group.label}</span><strong>{formatHistoricalMetric(group.median,pattern.metric,cohort?.currency)} · {group.count} creatives</strong></div><span>{group.value===pattern.better?"Better median KPI":"Lower performance"}{group.value===pattern.current?" · Current creative group":""}</span>{evidenceLinks(group.evidence_ids)}</div>)}</div>)}</div></details>}
    <h4>Similar historical creatives</h4><p className="review-muted">Ranked by local visual and text similarity. Performance comparisons use matching campaign context.</p>
    <div className="historical-matches">{result.matches.map(e=><article className="historical-match" key={e.id}><a href={historicalImage(api,brand,e.campaign_id,e.creative_id)} target="_blank" rel="noreferrer"><img src={historicalImage(api,brand,e.campaign_id,e.creative_id)} alt={e.name}/></a><div><b>{e.name}</b><small>{e.campaign_name} · {e.sample_data?"Sample data":"Uploaded data"}</small><span>{Math.round(e.similarity.score*100)}% similarity{e.similarity.same_asset?" · Same asset":""}</span><strong>{metricName(e.metric)} {formatHistoricalMetric(e.metrics[e.metric],e.metric,e.currency)}</strong><small>{!e.comparable?"Different or incomplete campaign context":!e.eligible?"Excluded from pattern calculation":"Comparable · sufficient data"} · {e.date_start} to {e.date_end}</small></div></article>)}</div>
    <p className="disclaimer">{result.notice}</p>
  </div>;
}
