"use client";

import {takeaway} from "./result-brief";
type Evidence = {source:string; observation:string; evidence_ids:string[]; status:string; recommendation:string; rule?:string};
type Criterion = {label:string; status:string; points:number|null; severity:string; confidence:string; explanation:string; evidence_ids:string[]};
type Dimension = {id:string; label:string; status:string; evidence_present:boolean; evidence:Evidence[]; evidence_count:number; missing:string[]; score:number|null; weight:number; criteria:Criterion[]; assessed_criteria:number; total_criteria:number; weighted_points:number; assessed_weight:number};
export type Evaluation = {dimensions:Dimension[]; dimensions_with_evidence:number; total_dimensions:number; score:number|null; provisional_score:number|null; earned_points:number; assessed_weight:number; decision:string; critical_violations:string[]; notice:string};

export function EvaluationDashboard({data, onEvidence, regions}: {data?:Evaluation|null; onEvidence:(id:string)=>void; regions:string[]}) {
  if (!data) return <div className="strategy-empty"><b>Evaluation unavailable</b><p>Analyze this creative again to create the seven-dimension view.</p></div>;
  const critical = (data.critical_violations?.length ?? 0)>0;
  const missing = data.dimensions.filter(d=>d.missing.length).slice(0,3);
  return <div className="result-content strategy evaluation">
    <div className="weighted-summary">
      <div><span>Review status</span><strong className="evaluation-decision">{critical?"Critical review":data.score==null?"Needs review":"Evaluation ready"}</strong></div>
      <div><span>Rubric assessed</span><strong>{data.assessed_weight ?? 0}%</strong><progress aria-label="Weighted rubric assessed" value={data.assessed_weight??0} max={100}/><small>{data.dimensions_with_evidence} of {data.total_dimensions} dimensions have evidence</small></div>
    </div>
    {critical&&<p className="notice">{data.critical_violations.join(", ")}</p>}
    <p className="score-note">{data.score==null?"Review the missing evidence before using a final score.":`Weighted score ${data.score.toFixed(1)}/100.`}</p>
    {missing.length>0&&<section className="qa-action-panel"><h3>Evidence to review</h3><ul>{missing.map(d=><li key={d.id}><strong>{d.label}</strong> {d.missing[0]}</li>)}</ul></section>}
    {data.dimensions.map(d=><details className="evaluation-section evaluation-dimension" key={d.id}><summary><strong>{d.label}<small className="report-hint">{takeaway(d.missing[0]||d.evidence[0]?.observation||d.status.replaceAll("_"," "))}</small></strong><small>{d.assessed_criteria ?? 0} of {d.total_criteria ?? 0} assessed</small></summary>
      {d.criteria?.map(c=><details className="rubric-criterion" key={c.label}><summary><b>{c.label}</b><span className={`rubric-status ${c.status}`}>{c.severity === 'critical' ? 'Critical' : c.status.replaceAll('_',' ')}{c.points == null ? '' : ` · ${c.points * 100}%`}</span></summary><p>{c.explanation}</p><small>Confidence: {c.confidence.replaceAll('_',' ')} · Severity: {c.severity}</small><div className="evidence">{c.evidence_ids.map(id=>regions.includes(id) ? <button className="evidence-button" key={id} onClick={()=>onEvidence(id)}>{id}</button> : <span key={id}>{id}</span>)}</div></details>)}
      <details className="rubric-evidence"><summary>{d.evidence_count} supporting observations</summary>{d.evidence.map((e,i)=><article className="technique-card" key={i}><div className="technique-title"><b>{e.source}</b><span className="assessment-status">{e.status.replaceAll('_',' ')}</span></div>{e.rule && <p><strong>Supplied rule</strong>{e.rule}</p>}<p><strong>Observation · review required</strong>{e.observation}</p>{e.recommendation && <p><strong>Suggested action</strong>{e.recommendation}</p>}<div className="evidence">{e.evidence_ids.map(id=>regions.includes(id) ? <button className="evidence-button" key={id} onClick={()=>onEvidence(id)}>{id}</button> : <span key={id}>{id}</span>)}</div></article>)}</details>
      {d.evidence_count>d.evidence.length && <p className="muted-copy">Showing {d.evidence.length} of {d.evidence_count} items. Open the relevant report tab for the rest.</p>}
      {d.missing.length > 0 && <div className="evaluation-missing"><b>Missing or needs review</b>{d.missing.map((m,i)=><p key={i}>{m}</p>)}</div>}
      {!d.evidence.length && !d.missing.length && <p className="muted-copy">No evidence-linked assessment is available.</p>}
    </details>)}
  </div>;
}

