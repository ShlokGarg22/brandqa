import fs from 'node:fs';
import path from 'node:path';
const out = path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1'));
const colors = {input:'#a5d8ff',process:'#d0bfff',data:'#c3fae8',output:'#b2f2bb',gate:'#ffd8a8',warn:'#ffc9c9',note:'#fff3bf'};
let elements=[], seq=0;
function base(type,x,y,width,height,extra={}) {
  const e={id:`e${++seq}`,type,x,y,width,height,angle:0,strokeColor:'#23334d',backgroundColor:'transparent',fillStyle:'solid',strokeWidth:1.5,strokeStyle:'solid',roughness:0,opacity:100,groupIds:[],frameId:null,index:null,roundness:null,seed:seq*7919,version:1,versionNonce:seq*3571,isDeleted:false,boundElements:null,updated:1,link:null,locked:false,...extra}; elements.push(e); return e;
}
function text(x,y,value,size=20,color='#23334d',container=null) {
 const lines=value.split('\n'),w=Math.max(...lines.map(s=>s.length))*size*.57,h=lines.length*size*1.25;
 return base('text',x,y,w,h,{text:value,originalText:value,fontSize:size,fontFamily:2,textAlign:'left',verticalAlign:'top',containerId:container,autoResize:true,lineHeight:1.25,strokeColor:color});
}
function box(x,y,w,h,title,body,kind='process') {
 const b=base('rectangle',x,y,w,h,{backgroundColor:colors[kind],roundness:{type:3}});
 text(x+18,y+16,title,23); text(x+18,y+51,body,19); return b;
}
function arrow(x,y,points,label='',dashed=false,color='#526582') {
 const xs=points.map(p=>p[0]),ys=points.map(p=>p[1]);
 base('arrow',x,y,Math.max(...xs)-Math.min(...xs),Math.max(...ys)-Math.min(...ys),{points,startBinding:null,endBinding:null,startArrowhead:null,endArrowhead:'arrow',elbowed:false,strokeStyle:dashed?'dashed':'solid',strokeColor:color});
 if(label) text(x+12,y-29,label,16,color);
}
function header(n,title,subtitle) {elements=[];seq=0;text(40,25,`${n} / ${title}`,34);text(40,77,subtitle,20,'#526582');}
function note(y,value) {box(40,y,1440,78,'Design policy',value,'note');}
const scenes=[];
header('01','System architecture','Local-first modular Python application | solid: workflow / data; dashed: shared service dependency');
box(40,140,330,120,'Creative inputs','Existing image assets\nManual revised versions','input');
box(410,140,330,120,'Context sources','Brand / audience / brief\nVerified trend references','input');
box(780,140,330,120,'Campaign observations','Historical datasets\nIncremental CSV / replay','input');
box(1150,140,330,120,'Human reviewer','Confirm critical rules\nReview findings / changes','input');
for(const x of [205,575,945,1315]) arrow(x,260,[[0,0],[0,55]]);
box(40,315,1440,105,'Streamlit interface','Campaign Workspace     |     Creative QA Report     |     Campaign Monitoring     |     Impact Analysis','input');
arrow(760,420,[[0,0],[0,50]]);
box(40,470,1440,110,'Application services + persisted workflow','Typed Pydantic contracts | frozen run context | stage checkpoints | bounded retries | versioned configuration');
for(const x of [205,575,945,1315]) arrow(x,580,[[0,0],[0,60]]);
box(40,640,330,145,'Context + understanding','Parse / retrieve evidence\nMultimodal observations\nImage measurements');
box(410,640,330,145,'QA + recommendations','Seven rubric dimensions\nEvidence / readiness gates\nBrand-check proposals');
box(780,640,330,145,'Monitoring + diagnosis','Python KPI calculations\nEligible threshold alerts\nCreative / other hypotheses');
box(1150,640,330,145,'Impact + learning','Immutable version pairs\nBefore/after or A/B study\nHuman validation');
for(const x of [205,575,945,1315]) arrow(x,785,[[0,0],[0,90]],'',true);
box(40,875,330,145,'SQLite repositories','Sources / runs / findings\nVersions / observations\nStudies / learning','data');
box(410,875,330,145,'Private file store','Immutable uploads\nExtracted text / artifacts\nContent hashes','data');
box(780,875,330,145,'AI / research adapters','OpenAI OR Gemini\nSelected context outbound\nStructured outputs','gate');
box(1150,875,330,145,'Shared infrastructure','Cache / audit / secrets\nBudgets / error handling\nConfig / provenance','data');
note(1050,'Design-time Excalidraw only. Ad launch is external. No publishing, billing, video or automatic creative generation.');
scenes.push({name:'01-system-architecture',elements});

header('02','Pre-publication creative QA','Evidence is frozen per run. Python owns scoring and readiness; AI provides structured interpretation.');
const xs=[40,550,1060], w=420,h=160;
box(xs[0],145,w,h,'1. Ingest + validate','Type / size / hash checks\nExtract text and provenance\nImmutable source versions','input');
arrow(460,225,[[0,0],[90,0]]);
box(xs[1],145,w,h,'2. Context intelligence','Brand rules / audience / brief\nTrend dates / matched history\nReview critical rules');
arrow(970,225,[[0,0],[90,0]]);
box(xs[2],145,w,h,'3. Freeze context','Scoped retrieval + source IDs\nMissing / stale / conflict flags\nSnapshot + configuration','data');
arrow(1270,305,[[0,0],[0,105]]);
box(xs[2],410,w,h,'4. Understand creative','OCR + semantic observations\nDimensions / palette measures\nField confidence + cache');
arrow(1060,490,[[0,0],[-90,0]]);
box(xs[1],410,w,h,'5. Evaluate rubric','All seven dimensions\nPass / partial / fail / unknown\nCandidate findings + evidence');
arrow(550,490,[[0,0],[-90,0]]);
box(xs[0],410,w,h,'6. Validate evidence','Resolve IDs + exact excerpts\nCheck support and conflicts\nUnsupported = review only','gate');
arrow(250,570,[[0,0],[0,105]]);
box(xs[0],675,w,h,'7. Score + readiness','Python weighted aggregation\nCoverage shown separately\nCritical failure overrides score','gate');
arrow(460,755,[[0,0],[90,0]]);
box(xs[1],675,w,h,'8. Recommend + recheck','Exact change / reason / priority\nEvidence / benefit hypothesis\nBrand conflicts withheld');
arrow(970,755,[[0,0],[90,0]]);
box(xs[2],675,w,h,'9. Immutable QA report','Strengths + issues + sources\nScore / coverage / uncertainty\nHuman decision + revision','output');
box(40,890,700,125,'Seven proposed dimension weights','Brand 20 | Messaging 15 | Audience 20 | Trend 10\nCreative 15 | Historical 10 | Campaign 10 (%)','note');
box(780,890,700,125,'Readiness gates, in precedence order','Blocked > Needs evidence > Revise > Ready for review\nUnavailable context is unknown; no invented evidence.','note');
note(1050,'Run recovery: persist each stage; reuse only matching input/version hashes; provider failure remains visible.');
scenes.push({name:'02-prepublication-qa',elements});

header('03','Monitoring, impact and learning','Launch and creative revision happen outside the application. Replay never uses future observations.');
const cols=[40,410,780,1150];
box(cols[0],145,330,155,'1. Launch mapping','Campaign + creative version\nLaunch / attribution dates\nReal or simulated flag','input');
box(cols[1],145,330,155,'2. Validate CSV','Interval or cumulative mode\nDeduplicate / track corrections\nCurrency + attribution checks','input');
box(cols[2],145,330,155,'3. Compute metrics','Aggregate counts in Python\nCTR / CPC / CPA / CVR / ROAS\nZero denominator => null');
box(cols[3],145,330,155,'4. Detection gate','Minimum exposure + target\nMatched baseline + windows\nCooldown / alert lifecycle','gate');
for(const x of [370,740,1110]) arrow(x,223,[[0,0],[40,0]]);
arrow(1315,300,[[0,0],[0,120]]);
box(cols[3],420,330,155,'5. Diagnose alert','Creative + non-creative causes\nFacts versus hypotheses\nMissing data + suggested tests');
box(cols[2],420,330,155,'6. Review change','Evidence-backed proposal\nHuman accepts / rejects\nManual revision + upload','input');
box(cols[1],420,330,155,'7. Track version','Parent + revised asset hashes\nImplemented recommendation\nNew launch mapping','data');
box(cols[0],420,330,155,'8. Define impact study','Comparable population / KPI\nBefore-after OR controlled A/B\nAttribution + stopping rule');
for(const x of [1150,780,410]) arrow(x,498,[[0,0],[-40,0]]);
arrow(205,575,[[0,0],[0,105]]);
box(40,680,450,175,'9A. Observational comparison','Absolute + relative changes\nBudget / targeting / seasonality checks\nNo causal claim from before-after','gate');
box(540,680,450,175,'9B. Controlled comparison','Document randomized assignment\nSamples / effect / uncertainty\nInsufficient aggregate data => abstain','gate');
arrow(205,625,[[0,0],[560,0],[560,55]],'',true);
text(375,595,'Alternative study designs',18,'#526582');
box(1040,680,440,175,'10. Learning validation','Human reviews evidence + limitations\nScope by brand / channel / audience\nSimulated lessons remain demo-only','output');
arrow(990,763,[[0,0],[50,0]]);
arrow(265,855,[[0,0],[0,55],[995,55],[995,-0]],'',true);
box(40,945,1440,82,'Feedback into future context','Only validated, relevant lessons enter retrieval. Retain negative and inconclusive results; invalidate stale baselines.','data');
arrow(1260,855,[[0,0],[0,90]],'',true);
note(1050,'Monitoring can alert without AI. Missing CPA at zero conversions must not suppress an exposure/spend warning.');
scenes.push({name:'03-monitoring-impact-learning',elements});

header('04','Logical data model and lineage','Conceptual relationships, not physical table DDL. Junction tables retain many-to-many evidence links.');
box(40,145,330,160,'Brand / Campaign','Brand owns campaign scope\nBrief / objective / audience\nTargets + channel settings','input');
box(410,145,330,160,'SourceVersion / Chunk','Brand-scoped source history\nHash / excerpt / locator\nEffective date / provenance','data');
box(780,145,330,160,'ContextSnapshot','Campaign + frozen sources\nRules + relevant learning\nRetrieval/config versions','data');
box(1150,145,330,160,'EvaluationRun / Stage','Creative + context + rubric\nModel / prompt / code versions\nState / usage / errors','data');
for(const x of [370,740,1110]) arrow(x,225,[[0,0],[40,0]]);
box(40,440,330,160,'CreativeVersion','Campaign + immutable asset\nParent version + launch\nHash + analysis artifact','input');
arrow(205,305,[[0,0],[0,135]],'1 : many');
box(410,440,330,160,'BrandRule','Source-version evidence\nSeverity + effective dates\nReviewer confirmation','gate');
arrow(575,305,[[0,0],[0,135]],'1 : many');
box(780,440,330,160,'Finding / EvidenceRef','Run + criterion + status\nConfidence / severity / support\nSource or observation links','data');
arrow(1315,305,[[0,0],[0,70],[-370,70],[-370,135]],'1 : many');
box(1150,440,330,160,'Recommendation','Finding links + brand check\nExact change / validation plan\nLifecycle + version mapping','output');
arrow(1110,520,[[0,0],[40,0]]);
box(40,755,330,175,'PerformanceObservation','Campaign + creative version\nWindow + channel + breakdown\nCounts / spend / revenue\nBatch lineage + data origin','data');
arrow(205,600,[[0,0],[0,155]],'1 : many');
box(410,755,330,175,'MetricWindow / Alert','Observation + policy versions\nEligibility + threshold result\nAlert lifecycle + diagnosis','gate');
arrow(370,840,[[0,0],[40,0]]);
box(780,755,330,175,'ImpactStudy','Original / revised version pair\nImplemented recommendation\nStudy design + effect + limits\nFrozen observation references','data');
arrow(740,840,[[0,0],[40,0]]);
arrow(1315,600,[[0,0],[0,70],[-370,70],[-370,155]],'Implementation links');
box(1150,755,330,175,'Learning','Study + evidence references\nCandidate / validated / retired\nScope + limitations\nNo demo-to-real promotion','output');
arrow(1110,840,[[0,0],[40,0]]);
note(1030,'Cross-cutting: UUID records | SHA-256 content | UTC windows | immutable reports | explicit real/simulated lineage');
scenes.push({name:'04-data-model-lineage',elements});

function esc(s) {return String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');}
function svg(els,width=1520,height=1160) {
 let s=`<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"><defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10z" fill="#526582"/></marker></defs><rect width="100%" height="100%" fill="white"/>`;
 for(const e of els) {
  if(e.type==='rectangle') s+=`<rect x="${e.x}" y="${e.y}" width="${e.width}" height="${e.height}" rx="12" fill="${e.backgroundColor}" stroke="${e.strokeColor}" stroke-width="1.5"/>`;
  if(e.type==='text') s+=`<text x="${e.x}" y="${e.y+e.fontSize}" font-family="Arial, sans-serif" font-size="${e.fontSize}" fill="${e.strokeColor}">${e.text.split('\n').map((t,i)=>`<tspan x="${e.x}" dy="${i?e.fontSize*1.25:0}">${esc(t)}</tspan>`).join('')}</text>`;
  if(e.type==='arrow') s+=`<polyline points="${e.points.map(p=>`${e.x+p[0]},${e.y+p[1]}`).join(' ')}" fill="none" stroke="${e.strokeColor}" stroke-width="1.5" ${e.strokeStyle==='dashed'?'stroke-dasharray="7 5"':''} marker-end="url(#arrow)"/>`;
 }
 return s+'</svg>';
}
function scene(els){return {type:'excalidraw',version:2,source:'https://excalidraw.com',elements:els,appState:{viewBackgroundColor:'#ffffff',gridSize:null},files:{}};}
const board=[];
for(let i=0;i<scenes.length;i++) {
 const {name,elements:els}=scenes[i];
 fs.writeFileSync(path.join(out,`${name}.excalidraw`),JSON.stringify(scene(els),null,2));
 fs.writeFileSync(path.join(out,`${name}.svg`),svg(els));
 const camera={type:'cameraUpdate',width:1600,height:1200,x:-40,y:-20};
 fs.writeFileSync(path.join(out,`${name}.mcp.json`),JSON.stringify({jsonrpc:'2.0',id:i+10,method:'tools/call',params:{name:'create_view',arguments:{elements:JSON.stringify([camera,...els])}}}));
 const dx=(i%2)*1600,dy=Math.floor(i/2)*1240;
 for(const e of els) board.push({...e,id:`p${i}-${e.id}`,x:e.x+dx,y:e.y+dy,seed:e.seed+i*1000000});
}
fs.writeFileSync(path.join(out,'intelligent-creative-qa-hld.excalidraw'),JSON.stringify(scene(board),null,2));
fs.writeFileSync(path.join(out,'intelligent-creative-qa-hld.svg'),svg(board,3120,2400));
console.log(`Created ${scenes.length} views plus combined board (${board.length} elements).`);
