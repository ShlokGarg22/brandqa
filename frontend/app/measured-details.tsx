"use client";

export type LogoMatch = {status:string;id?:string;box?:number[];similarity?:number;reason:string;foreground_palette?:{hex:string;fraction:number}[];match_quality?:string;shape_overlap?:number;foreground_recall?:number;reference_color_agreement?:number|null;clear_space?:{edge_margin_logo_heights:number;visible_clearance_logo_heights:number;checked_radius_logo_heights:number;method:string}};
type Region = {id:string;text:string;confidence:number;box:number[];source?:string};
export type LocalMeasurements = {
  text_polygon_coverage_fraction?:number;
  layout?:{confident_text_regions:number;detected_words:number;largest_text_region?:string|null;key_copy_regions?:string[];small_preview_regions:string[];median_preview_text_height_px?:number|null;left_aligned_pairs:string[][];note:string};
  logo_match?:LogoMatch;
  source_typography?:{method:string;fonts:Record<string,number>;lines:{region_id:string;text:string;fonts:Record<string,number>;font_size_pt:number|null}[];note:string};
  creative_source?:{kind:string;filename:string;page:number;page_count:number;text_source:string;note:string};
  regions:{region_id:string;preview_height_px?:number;nearest_edge_fraction?:number;contrast:{status:string;ratio?:number};text_color?:{status:string;text_tone?:string;background_tone?:string;estimated_ratio?:number}}[];
};

export function MeasuredDetails({image,regions,measurements,onEvidence}: {
  image:{width:number;height:number;format:string;palette:{hex:string;fraction:number}[]};
  regions:Region[];measurements:LocalMeasurements;onEvidence:(id:string)=>void;
}) {
  const layout=measurements.layout;
  const logo=measurements.logo_match;
  return <div className="result-content">
    <h3>Measured image details</h3>
    <div className="detail-grid">
      <div><span>DIMENSIONS</span><b>{image.width} × {image.height}</b></div>
      <div><span>TEXT REGIONS</span><b>{regions.length}</b></div>
      {measurements.text_polygon_coverage_fraction != null && <div><span>TEXT COVERAGE</span><b>{(100*measurements.text_polygon_coverage_fraction).toFixed(1)}%</b></div>}
    </div>
    {measurements.creative_source&&<div className="measured-panel"><h4>Source PDF · page {measurements.creative_source.page} of {measurements.creative_source.page_count}</h4><p>{measurements.creative_source.note}</p>{measurements.source_typography&&<><h4>Detected source fonts</h4>{Object.entries(measurements.source_typography.fonts).map(([font,count])=><p key={font}>{font} · {count} characters</p>)}<small>{measurements.source_typography.note}</small></>}</div>}
    {layout && <div className="measured-panel"><h4>Text & layout</h4><p>{layout.detected_words} detected words across {layout.confident_text_regions} high-confidence regions.</p>
      <p>{layout.median_preview_text_height_px??"Unavailable"} px median text box height at the selected preview.</p>
      {layout.largest_text_region&&<button className="evidence-button" onClick={()=>onEvidence(layout.largest_text_region!)}>Highlight largest text</button>}
      {layout.small_preview_regions.length>0&&<details><summary>{layout.small_preview_regions.length} key text regions to inspect</summary><div className="review-evidence">{layout.small_preview_regions.map(id=><button key={id} onClick={()=>onEvidence(id)}>{id}</button>)}</div></details>}
      <details><summary>{layout.left_aligned_pairs.length} detected left-aligned pairs (up to 30 shown)</summary><div className="review-evidence">{layout.left_aligned_pairs.map(([a,b],i)=><span key={i}><button onClick={()=>onEvidence(a)}>{a}</button> · <button onClick={()=>onEvidence(b)}>{b}</button></span>)}</div></details>
      <small>{layout.note}</small>
    </div>}
    {logo&&<div className="measured-panel"><h4>Approved logo measurement</h4><p>{logo.reason}</p>{logo.similarity!=null&&<p>Template similarity: {Math.round(logo.similarity*100)}%</p>}{logo.match_quality&&<p>Reference match: {logo.match_quality.replaceAll('_',' ')} · foreground overlap {Math.round((logo.shape_overlap??0)*100)}%</p>}{logo.reference_color_agreement!=null&&<p>Reference color agreement: {Math.round(logo.reference_color_agreement*100)}%</p>}{logo.clear_space&&<p>Visible clearance: {logo.clear_space.visible_clearance_logo_heights} logo heights · edge margin: {logo.clear_space.edge_margin_logo_heights} logo heights</p>}{logo.status==="candidate"&&logo.id&&<button className="evidence-button" onClick={()=>onEvidence(logo.id!)}>Highlight matched logo</button>}
      {logo.foreground_palette?.length?<div className="measured-swatches">{logo.foreground_palette.map(color=><span key={color.hex}><i style={{background:color.hex}}/>{color.hex}</span>)}</div>:null}</div>}
    <h4>Color palette</h4><div className="measured-swatches">{image.palette.map(p=><span key={p.hex}><i style={{background:p.hex}}/>{p.hex} · {(p.fraction*100).toFixed(1)}%</span>)}</div>
    <h4>Detected text and contrast</h4>
    {regions.map(region=>{const m=measurements.regions?.find(r=>r.region_id===region.id);const source=measurements.source_typography?.lines.find(line=>line.region_id===region.id);return <details className="review-accordion" key={region.id}><summary>{region.text || region.id}<small>{region.source==='embedded_pdf'?'Source PDF':`${Math.round(region.confidence*100)}% OCR`}</small></summary><div className="review-expanded">{source&&<p>Source font: {Object.keys(source.fonts).join(', ')} · {source.font_size_pt??'Unknown'} pt</p>}<p>Text box at preview: {m?.preview_height_px??"Unavailable"} px</p><p>Contrast ratio: {m?.contrast?.status==="estimated" ? m.contrast.ratio?.toFixed(2)+":1" : "Unavailable"}</p><p>Text tone: {m?.text_color?.status==="estimated"?m.text_color.text_tone:"Unavailable"}</p><button className="evidence-button" onClick={()=>onEvidence(region.id)}>Highlight {region.id}</button></div></details>})}
    {!regions.length&&<p>No detected text regions.</p>}
  </div>;
}
