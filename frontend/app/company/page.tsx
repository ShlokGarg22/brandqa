"use client";

import {useEffect,useState} from "react";
import {ArrowRight} from "lucide-react";
import {BrandEditor} from "../brand";
import {API,companyUrl,WorkspaceShell} from "../workspace-shell";

export default function CompanyInformation(){
  const [profile,setProfile]=useState<{id:string;name:string}>();
  const [error,setError]=useState("");
  async function load(id:string){
    try{const r=await fetch(`${API}/api/brands/${encodeURIComponent(id)}`);if(!r.ok)throw Error("Company could not be loaded.");setProfile(await r.json());}
    catch(e){setError(e instanceof Error?e.message:"Company could not be loaded.");}
  }
  useEffect(()=>{const id=new URLSearchParams(location.search).get("brand");if(id)void load(id);else setError("Select a company first.");},[]);
  if(!profile)return <main className="directory-loading">{error?<><p role="alert">{error}</p><a href="/">Choose company</a></>:"Loading company information…"}</main>;
  return <WorkspaceShell brand={profile.id} name={profile.name} section="context" subsection="company"><main className="identity-page"><div className="overview-heading"><div><h1>Company information</h1><p>Keep the audience and business details that guide your reviews, trends, and competitor searches.</p></div><a className="secondary-button" href={companyUrl("/identity",profile.id)}>Brand guidelines <ArrowRight size={16}/></a></div><section className="identity-editor"><BrandEditor api={API} selected={profile.id} onSelect={id=>void load(id)} locked expanded mode="company" saveLabel="Save company information"/></section></main></WorkspaceShell>;
}
