import {useState} from "react";
import type {LocalMeasurements} from "./measured-details";
import "./visual-review.css";

type Props = {
  mobile:boolean;source:string;
  measurements:LocalMeasurements;
  image:{width:number;height:number};
  regions:{id:string;text:string;box:number[];confidence:number}[];
  onClear:()=>void;
  children:React.ReactNode;
};

export function VisualReview({mobile,source,measurements,image,regions,onClear,children}:Props) {
  const [mode,setMode]=useState("Original");
  const [index,setIndex]=useState(0);
  const [status,setStatus]=useState("loading");
  const issues=regions.flatMap(region=>{
    const m=measurements.regions?.find(item=>item.region_id===region.id);
    if(!m || region.confidence<.8 || !(/\p{N}|\p{L}.*\p{L}/u.test(region.text))) return [];
    const ratio=m.contrast?.status==="estimated" ? m.contrast.ratio : undefined;
    const small=measurements.layout?.small_preview_regions?.includes(region.id);
    const low=ratio!==undefined && ratio<3 && (measurements.layout?.key_copy_regions?.includes(region.id) || (m.preview_height_px??0)>=10);
    if(!small && !low) return [];
    const notes=[];
    if(low) notes.push("Estimated contrast is "+ratio.toFixed(1)+":1. Try a more contrasting text color or a solid backing.");
    if(small) notes.push("Text box is "+m.preview_height_px+" px tall at preview size. Check at feed size. Enlarge only if hard to read.");
    return [{...region,notes,low}];
  }).sort((a,b)=>Number(b.low)-Number(a.low));
  const active=issues[index];
  return <>
    <div className="visual-switch" role="group" aria-label="Creative view">
      {["Original","Heatmap","Issues"].map(label=><button type="button" key={label}
        aria-pressed={mode===label} onClick={()=>{onClear();setMode(label);setIndex(0);setStatus("loading")}}>
        {label}
      </button>)}
    </div>
    <div className={mobile?"image-stage image-stage-mobile":"image-stage"}>
      <div className="image-canvas">
        {children}
        {mode==="Heatmap" && <img className="visual-map" src={source+"?saliency=true"} alt="Visual saliency overlay"
          onLoad={()=>setStatus("ready")} onError={()=>setStatus("error")}/>}
        {mode==="Issues" && issues.map(({id,box,text},i)=><button type="button" key={id} className="visual-box"
          aria-label={"Inspect "+text} aria-pressed={index===i} onClick={()=>setIndex(i)}
          style={{left:box[0]/image.width*100+"%",top:box[1]/image.height*100+"%",
            width:(box[2]-box[0])/image.width*100+"%",height:(box[3]-box[1])/image.height*100+"%"}}/>)}
      </div>
    </div>
    {mode==="Heatmap" && <div className="visual-note" role="status">
      {status==="error"?"Heatmap unavailable. Select Original and retry.":status==="loading"?"Mapping visual contrast…":
      <><strong><i/> Visual saliency</strong> Yellow marks the strongest local color and brightness contrasts. This estimates prominence, not eye movement.</>}
    </div>}
    {mode==="Issues" && <div className="visual-note" aria-live="polite">
      {active ? <>
        <div className="visual-pager">
          <button type="button" disabled={!index} onClick={()=>setIndex(index-1)}>Previous</button>
          Region {index+1} of {issues.length}
          <button type="button" disabled={index===issues.length-1} onClick={()=>setIndex(index+1)}>Next</button>
        </div>
        <strong>{active.text}</strong> {active.notes.join(" ")}
      </> : "No high-confidence text regions flagged for small size or low contrast. Other design checks appear in the report."}
    </div>}
  </>;
}


