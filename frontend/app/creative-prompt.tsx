"use client";

import {useRef,useState} from "react";
import {Check,Copy} from "lucide-react";
import type {Conclusion} from "./review-overview";

type Props = {
  name:string; brand?:string; width:number; height:number;
  brief?:{channel:string; audience:string; objective:string};
  conclusion?:Conclusion;
};

function compose({brand,width,height,brief,conclusion}:Props){
  const keep=conclusion?.strengths?.find(s=>s.observation)?.observation;
  const edits=(conclusion?.next_steps??[]).flatMap(step=>{
    if(!step.change || step.method==="local preview measurement") return [];
    if(/reduce variant count|simplify product lineup/i.test(step.change))
      return ["Give one existing product visual priority. Group the other products more tightly, leaving a clear margin between the lineup and the offer terms. Keep every featured variant visible."];
    if(/reducing secondary qualifiers/i.test(step.change))
      return ["Keep the offer and its qualifiers together. Add one line of breathing room before the CTA and increase its contrast using the existing palette."];
    return [step.change.replace(/\b[TL]\d+(?:\s*[-,]\s*[TL]?\d+)*\b/g,"").replace(/\(\s*\)/g,"").trim()];
  }).filter(Boolean).slice(0,2);
  const context=[brief?.channel,brief?.audience].filter(Boolean).join(" · ");
  const fallback="Test one layout change. Align the supporting message with the headline and bring them closer together. Leave a clear gap before the product group so the message reads as one unit at phone size.";
  return [
    `Edit the attached ${brand||"brand"} creative. Return one finished image at ${width} × ${height} px with the same aspect ratio.`,
    [context,brief?.objective].filter(Boolean).join(" — "),
    keep && "Preserve what works\n"+keep,
    "Layout direction\n"+(edits.length?edits:[fallback]).map((s,i)=>`${i+1}. ${s}`).join("\n"),
    "Use the original artwork as the source of truth. Preserve the logo, packaging, people, brand colors and campaign theme. Keep all text, numbers, dates, offer conditions and disclaimers verbatim. Never invent a claim, badge or CTA. Leave incidental package print at its natural scale.",
    "Check the result at phone size. The main message should read first and the next action, if present, should be easy to find. Return only the artwork."
  ].filter(Boolean).join("\n\n");
}

export function CreativePrompt(props:Props){
  const original=compose(props);
  const [text,setText]=useState(original);
  const [feedback,setFeedback]=useState("");
  const field=useRef<HTMLTextAreaElement>(null);
  async function copy(){
    try{await navigator.clipboard.writeText(text);setFeedback("Copied");}
    catch{field.current?.select();setFeedback("Text selected. Press Ctrl+C or ⌘C to copy.");}
  }
  return <section className="creative-summary">
    <h3>Improve this creative</h3>
    <p>Attach <strong>{props.name}</strong> in your image editor and paste this prompt.</p>
    {!props.conclusion?.next_steps?.length&&<p>Optional layout test · No confirmed change in this report.</p>}
    <textarea ref={field} aria-label="Image editing prompt" value={text} onChange={e=>{setText(e.target.value);setFeedback("");}}
      style={{width:"100%",boxSizing:"border-box",font:"inherit",fontSize:16,lineHeight:1.55,padding:16,border:"1px solid #bdcec5",borderRadius:12,resize:"vertical",height:"clamp(240px,42vh,520px)",marginBlock:12}}/>
    <div style={{display:"flex",alignItems:"center",gap:14,flexWrap:"wrap"}}>
      <button type="button" className="workspace-primary" disabled={!text.trim()} onClick={copy}>{feedback==="Copied"?<Check size={16}/>:<Copy size={16}/>} Copy prompt</button>
      {text!==original&&<button type="button" className="secondary-button" onClick={()=>{setText(original);setFeedback("");}}>Reset</button>}
      <span role="status">{feedback}</span>
    </div>
  </section>;
}
