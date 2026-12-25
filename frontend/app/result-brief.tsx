import type {Conclusion} from "./review-overview";

export function brief(value?:string){
  const clean=value?.replace(/\s*\([TL]\d+(?:[-, ]+[TL]?\d+)*\)/g,"").trim() || "";
  const sentence=clean.split(/(?<=[.!?])\s+(?=[A-Z])/)[0];
  return sentence.replace(/, (using|so that|in order to) .{35,}$/,".");
}

export function takeaway(value?:string){
  const sentence=brief(value);
  const contrast=sentence.match(/, but (.+)/i)?.[1];
  const text=(contrast&&sentence.length>105?contrast:sentence)
    .replace(/\s+such as [^,]+(?:, [^,]+)? (?=is small|are small)/i," ")
    .replace(/^./,c=>c.toUpperCase());
  if(text.length<=105)return text;
  const words=text.slice(0,104).replace(/\s+\S*$/,"");
  return words.replace(/[,;:]$/,"")+"…";
}

export function CreativeBrief({conclusion,summary,onEvidence}:{conclusion?:Conclusion;summary?:string;onEvidence?:(ids:string[])=>void}){
  const steps=conclusion?.next_steps?.filter(s=>s.change)||[];
  const keep=conclusion?.strengths?.find(s=>s.observation);
  const check=conclusion?.review_steps?.[0];
  const points=[
    {label:"Keep",step:keep,text:keep?.observation},
    {label:"Change",step:steps[0],text:steps[0]?.change},
    check?{label:"Verify",step:check,text:check.change||check.issue||check.category}:
      steps[0]?.validation?{label:"Test",step:steps[0],text:steps[0].validation}:
      {label:"Change",step:steps[1],text:steps[1]?.change}
  ].filter(p=>p.text);
  return <>
    {points.map(({label,step,text},i)=><details key={i} className="point-detail">
      <summary onClick={()=>step&&onEvidence?.(step.evidence_ids)}><b>{label}</b>{" "}<span>{takeaway(text)}</span></summary>
      {takeaway(text)!==text&&<p>{text}</p>}{label!=="Keep"&&step&&<p>{step.category} · {step.evidence_ids.join(", ")||"Whole image"}</p>}{label==="Keep"&&step&&<p>{step.category} · {step.evidence_ids.join(", ")||"Whole image"}</p>}
      {label==="Change"&&step?.reason&&<p>{step.reason}</p>}
      {label==="Verify"&&step?.issue!==text&&step?.issue&&<p>{step.issue}</p>}
      {label==="Test"&&step?.expected_benefit&&<p>{step.expected_benefit}</p>}
    </details>)}
    {summary&&<details className="point-detail"><summary>{points.length?"Full interpretation":takeaway(summary)}</summary><p>{summary}</p></details>}
    {!summary&&!points.length&&<p>Check the available measurements before approval.</p>}
  </>;
}


