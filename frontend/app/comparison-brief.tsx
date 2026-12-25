import type {Report} from "./page";
import {takeaway} from "./result-brief";

export function ComparisonBrief({report,select}:{report:Report;select:(index:number)=>void}){
  const {images,semantic_comparison:comparison}=report;
  const rows=images.map((image,index)=>{
    const roles=image.creative_review?.roles;
    const lines=image.regions.filter(r=>r.confidence>=.8).map(r=>r.text.trim());
    const code=lines.find(t=>/\b(?:use|promo|coupon|discount)\s+code\b/i.test(t));
    const date=lines.find(t=>/\b(?:ends?|valid until|expires?)\b.*\d|\d{1,2}(?:st|nd|rd|th)?\s*[-–—]\s*\d{1,2}(?:st|nd|rd|th)?\s*(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)/i.test(t));
    const availability=lines.find(t=>/\b(?:now available|available on|available at)\b/i.test(t));
    return {image,index,id:image.image_id,hook:roles?.hook?.text,cta:roles?.cta?.text,code,date,
      channel:availability && (roles?.proof?.text?.toLowerCase().includes("available")?roles.proof.text:availability)};
  });
  const batches=comparison?.batches||[];
  const supported=(kind:"similarities"|"differences")=>batches.flatMap(b=>b[kind]||[])
    .filter(f=>f.verification?.verdict==="supported" && new Set(f.image_ids).size>=2);
  const shared=supported("similarities").find(f=>rows.every(r=>f.image_ids.includes(r.id)));
  const different=supported("differences")[0];
  const identical=comparison?.method==="exact_duplicate" || report.comparison?.exact_duplicates?.some(g=>g.length===rows.length);
  const sameCTA=rows[0].cta && rows.every(r=>r.cta?.toLowerCase()===rows[0].cta?.toLowerCase());
  const actions=rows.filter(r=>r.cta);
  const announcements=rows.filter(r=>!r.cta && r.channel);
  const sale=actions.filter(r=>r.code);
  const dated=sale.filter(r=>r.date);
  const label=(r:typeof rows[number])=>{
    const name=r.image.name.replace(/\.[^.]+$/,"").replace(/^\d+[-_ ]+/,"").replace(/[-_]+/g," ");
    return name && name.length<=26 && !/\d{6}/.test(name)?name.replace(/\b[a-z]/g,c=>c.toUpperCase()):"Image "+(r.index+1);
  };
  const ids=(items:typeof rows)=>items.length>2?items.length+" images":items.map(label).join(" and ");
  const goal=report.campaign_brief?.objective||"";
  const shopping=/\b(shop\w*|sales?|buy|purchas\w*|orders?|conversion\w*|discount\w*)\b/i.test(goal);
  const same=identical?"The artwork matches exactly.":sameCTA?`All use “${rows[0].cta}”.`:
    rows.every(r=>r.hook)?`All ${rows.length} use a headline to lead the message.`:
    shared?takeaway(shared.observation):"No shared pattern confirmed across the set.";
  const difference=identical?"No visible changes.":
    sale.length && announcements.length?`${ids(sale)} ${sale.length===1?"promotes":"promote"} a sale. ${ids(announcements)} ${announcements.length===1?"announces":"announce"} availability.`:
    actions.length && actions.length<rows.length?`An explicit call to action was detected in ${ids(actions)} only.`:
    different?takeaway(different.observation):new Set(rows.map(r=>r.hook).filter(Boolean)).size>1?"The headline changes across versions.":"No clear difference confirmed.";
  let pick="No clear winner on the available evidence.";
  let why="Compare results for the same objective and audience before choosing a winner.";
  const eligible=rows.every(r=>r.image.analysis && !r.image.ocr_error && !r.image.evaluation?.critical_violations?.length);
  if(identical) pick="Tie — identical artwork.";
  else if(eligible && shopping && dated.length===1 && sale.length>1){
    pick=`${label(dated[0])} for the sale — code, dates and action are visible together.`;
    why=`Only ${label(dated[0])} has all three cues detected. Shoppers can see how and when to redeem the offer.`;
  }else if(eligible && shopping && actions.length===1 && actions[0].cta?.match(/shop|buy|order/i)){
    pick=`${label(actions[0])} for shopping — it explicitly asks viewers to “${actions[0].cta}”.`;
    why="Only this image has a detected purchase instruction.";
  }else if(eligible){
    const dimension=goal?"campaign":"messaging";
    const checks=rows.map(r=>r.image.evaluation?.dimensions.find(d=>d.id===dimension));
    if(checks.every(d=>d && d.score!=null && d.total_criteria>0 && d.assessed_criteria===d.total_criteria)){
      const scores=checks.map(d=>d!.score!);
      const best=Math.max(...scores);
      const index=scores.indexOf(best);
      if(scores.lastIndexOf(best)===index && checks[index]?.status==="evidence_available"){
        const support=checks[index]?.criteria.find(c=>c.status==="pass" && c.explanation);
        if(support){
          pick=`${label(rows[index])} leads on ${checks[index]!.label.toLowerCase()} — ${support.label.toLowerCase()}.`;
          why=support.explanation;
        }
      }
    }
  }
  return <>
    <details className="point-detail"><summary><b>Same</b> {same}</summary>
      {rows.map(r=><p key={r.id}><b>{r.id} · {label(r)}</b> {r.hook||r.image.name}</p>)}
      {!identical&&shared&&<p>{shared.observation}</p>}
    </details>
    <details className="point-detail"><summary><b>Different</b> {difference}</summary>
      {rows.map(r=><p key={r.id}><b>{r.id} · {label(r)}</b> {[r.cta,r.code,r.date,r.channel].filter(Boolean).join(" · ")||r.hook||r.image.name}</p>)}
      {!identical&&different&&<p>{different.observation}</p>}
      {!identical&&supported("differences").slice(1).filter(f=>!/(date range|deadline)/i.test(f.observation)).map((f,i)=><details key={i}><summary>{f.theme}</summary><p>{f.observation}</p><p>{f.evidence}</p></details>)}
      {report.semantic_error&&<p>{report.semantic_error}</p>}
      {!!report.comparison?.near_duplicate_candidates?.length&&<p>Possible near duplicates · {report.comparison.near_duplicate_candidates.length} pairs</p>}
    </details>
    <details className="point-detail"><summary><b>Best fit</b> {pick}</summary>
      <p>{why}</p>
      {!identical&&announcements.length===1&&sale.length>0&&<p>{label(announcements[0])} is the clearer choice for announcing availability. It leads with “{announcements[0].channel}”.</p>}
      <p>Based on visible content. Sales and clicks were not compared.</p>
      <div className="comparison-key">{rows.map(r=><button type="button" key={r.id} onClick={()=>select(r.index)}><span>{r.id}</span>{r.image.name}</button>)}</div>
    </details>
  </>;
}
