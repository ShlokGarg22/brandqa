"use client";

import { ArrowLeft, BarChart3, Building2, Compass, FlaskConical, History, PanelLeft, ScanLine, X, type LucideIcon } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";

export const API = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";
export const companyUrl = (path: string, brand: string) => `${path}${path.includes("?")?"&":"?"}brand=${encodeURIComponent(brand || "unassigned")}`;
export type ReportView = "studio" | "evaluation" | "evidence" | "recommendations" | "prompt";
type Section = "overview" | "context" | ReportView | "monitoring" | "impact" | "history";
type Subsection = "company" | "guidelines" | "landing-audit" | "competitors" | "trends" | "reviews";
export const reportViewUrl = (view:ReportView,brand:string,report?:string,image=0) => {
  const params = new URLSearchParams(report?{report,image:String(image)}:{brand:brand||"unassigned"});
  if(view!=="studio")params.set("view",view);
  return `/?${params.toString()}`;
};

const sections: {id: Section; label: string; path: string; icon: LucideIcon}[] = [
  {id:"studio",label:"Creative review",path:"/",icon:ScanLine},
  {id:"context",label:"Brand context",path:"/identity",icon:Compass},
  {id:"history",label:"History",path:"/history",icon:History},
  {id:"monitoring",label:"Monitoring",path:"/monitoring",icon:BarChart3},
  {id:"impact",label:"Impact & learning",path:"/impact",icon:FlaskConical},
];
const contextSections = [{id:"company",label:"Company & audience",path:"/company"},{id:"guidelines",label:"Brand guidelines",path:"/identity"},{id:"landing-audit",label:"Landing page audit",path:"/landing-audit"},{id:"competitors",label:"Competitors",path:"/competitors"},{id:"trends",label:"Trends",path:"/trends"},{id:"reviews",label:"Customer reviews",path:"/reviews"}];
const reportTabs: {id:ReportView;label:string}[] = [
  {id:"studio",label:"Creative"},{id:"evaluation",label:"Evaluation"},
  {id:"evidence",label:"Evidence"},{id:"recommendations",label:"Recommendations"},{id:"prompt",label:"Prompt"},
];

export function WorkspaceShell({brand, name, section, subsection, reportId, imageIndex, children}: {brand:string;name:string;section:Section;subsection?:Subsection;reportId?:string;imageIndex?:number;children:ReactNode}) {
  const [menu,setMenu] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  const routeContent = useRef<HTMLDivElement>(null);
  useEffect(()=>{
    if(!menu) return;
    closeButton.current?.focus();
    const close=(event:KeyboardEvent)=>{
      if(event.key==="Escape"){setMenu(false);menuButton.current?.focus();}
    };
    window.addEventListener("keydown",close);
    return ()=>window.removeEventListener("keydown",close);
  },[menu]);
  const unassigned = !brand || brand === "unassigned";
  const reportView = reportTabs.find(tab=>tab.id===section);
  const active = reportView?"studio":section;
  const items = unassigned ? sections.filter(s=>s.id==="studio"||s.id==="monitoring") : sections;
  const contextTab = contextSections.find(item=>item.id===subsection);
  const title = section==="overview"?"Overview":sections.find(s=>s.id===active)?.label;
  const home = unassigned?"/":companyUrl("/overview",brand);
  return <div className="workspace-shell">
    <a className="skip-link" href="#workspace-content" onClick={()=>routeContent.current?.focus()}>Skip to content</a>
    {menu&&<button className="workspace-scrim" tabIndex={-1} aria-label="Close navigation" onClick={()=>{setMenu(false);menuButton.current?.focus();}}/>}
    <aside id="workspace-navigation" className={`workspace-nav ${menu?"is-open":""}`}>
      <div className="workspace-nav-top"><a className="workspace-wordmark" href="/"><span className="workspace-mark"><ScanLine size={19}/></span>BrandQA</a><button type="button" className="workspace-nav-close" ref={closeButton} aria-label="Close navigation" onClick={()=>{setMenu(false);menuButton.current?.focus();}}><X size={19}/></button></div>
      <a className={`workspace-company workspace-company-link ${section==="overview"?"current":""}`} href={home} aria-current={section==="overview"?"page":undefined}><div className="workspace-avatar">{name ? name.trim().slice(0,2).toUpperCase() : <Building2 size={17}/>}</div><div><strong>{name || "Company workspace"}</strong><small>Overview</small></div></a>
      <nav aria-label="Workspace navigation">{items.map(({id,label,path,icon:Icon})=><a key={id} className={id===active?"current":""} aria-current={id===active&&!reportView?"page":id==="studio"&&section==="studio"?"page":undefined} href={id==="studio"?reportViewUrl("studio",brand,reportId,imageIndex):companyUrl(path,brand)}><Icon size={17} strokeWidth={1.8}/>{label}</a>)}</nav>
      <a className="workspace-switch" href="/"><ArrowLeft size={16}/> All workspaces</a>
    </aside>
    <div className={`workspace-main ${reportView?"workspace-studio":""}`}>
      <header className="workspace-top"><button type="button" className="workspace-menu" ref={menuButton} aria-label="Open workspace navigation" aria-expanded={menu} aria-controls="workspace-navigation" onClick={()=>setMenu(!menu)}><PanelLeft size={21}/></button><span className="workspace-breadcrumb"><a href={home}>{name || "Workspace"}</a><span aria-hidden="true">/</span><strong>{contextTab?.label||title}</strong></span></header>
      {section==="context"&&<nav className="workspace-subnav" aria-label="Brand context views">{contextSections.map(item=><a key={item.id} href={companyUrl(item.path,brand)} aria-current={subsection===item.id?"page":undefined} className={subsection===item.id?"current":""}>{item.label}</a>)}</nav>}
      {reportView&&reportId&&<nav className="workspace-subnav report-subnav" aria-label="Creative report views">{reportTabs.map(({id,label})=><a key={id} href={reportViewUrl(id,brand,reportId,imageIndex)} aria-current={id===section?"page":undefined} className={id===section?"current":""}>{label}</a>)}</nav>}
      <div className="workspace-scroll" id="workspace-content" tabIndex={-1} ref={routeContent}>{children}</div>
    </div>
  </div>;
}

