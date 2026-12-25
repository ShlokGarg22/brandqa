"use client";

import { useEffect, useState } from "react";
import { BrandEditor } from "../brand";
import { ArrowLeft, ArrowRight } from "lucide-react";
import { API, companyUrl, WorkspaceShell } from "../workspace-shell";

export default function BrandIdentity() {
  const [profile,setProfile]=useState<{id:string;name:string}>();
  const [error,setError]=useState("");
  const [onboarding,setOnboarding]=useState(false);
  useEffect(()=>{
    const params=new URLSearchParams(location.search);
    const brand=params.get("brand");setOnboarding(params.get("onboarding")==="1");
    if(!brand){setError("Select a company first.");return;}
    fetch(`${API}/api/brands/${encodeURIComponent(brand)}`).then(async r=>{if(!r.ok)throw Error("Company could not be loaded.");setProfile(await r.json());}).catch(e=>setError(e.message));
  },[]);
  if(!profile)return <div className="directory-loading">{error?<><p role="alert">{error}</p><a href="/">Choose a company</a></>:"Loading brand identity…"}</div>;
  return <WorkspaceShell brand={profile.id} name={profile.name} section="context" subsection="guidelines"><main className="identity-page"><div className="overview-heading"><div><h1>Brand guidelines</h1><p>Approve the rules and logo your next creative review should use.</p></div><a className="secondary-button" href={companyUrl("/company",profile.id)}><ArrowLeft size={16}/> Company information</a></div>{onboarding&&<div className="onboarding-step">Company saved · Step 2 of 3 · Brand guidelines</div>}<section className="identity-editor"><BrandEditor api={API} selected={profile.id} onSelect={()=>{if(onboarding){location.assign(companyUrl("/",profile.id));return;}fetch(`${API}/api/brands/${encodeURIComponent(profile.id)}`).then(r=>r.json()).then(setProfile).catch(()=>{});}} locked expanded mode="guidelines" saveLabel={onboarding?"Save guidelines & continue":"Save guidelines"}/></section><a className="identity-continue" href={companyUrl("/",profile.id)}>{onboarding?"Skip guidelines for now":"Open creative understanding"} <ArrowRight size={16}/></a></main></WorkspaceShell>;
}
