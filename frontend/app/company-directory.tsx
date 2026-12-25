"use client";

import {useEffect, useState} from "react";
import {ArrowRight, Building2, Plus, ScanLine, Search} from "lucide-react";

type Company = {id: string; name: string; company?: {industry?: string}; rules?: Record<string,string>};
type Report = {brand_id?: string | null; created_at:string};

export function CompanyDirectory({api}: {api: string}) {
  const [companies, setCompanies] = useState<Company[]>([]);
  const [reports, setReports] = useState<Report[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");

  useEffect(() => {
    Promise.all([fetch(api + "/api/brands"), fetch(api + "/api/reports")])
      .then(async ([brands, history]) => {
        if (!brands.ok || !history.ok) throw Error();
        setCompanies(await brands.json());
        setReports(await history.json());
      })
      .catch(() => setError("Could not load companies. Check that the analysis server is running."))
      .finally(() => setLoading(false));
  }, [api]);

  const matches = companies.filter(company=>`${company.name} ${company.company?.industry||""}`.toLowerCase().includes(query.trim().toLowerCase()));
  const reportsByCompany = new Map<string,Report[]>();
  for(const report of reports){
    if(!report.brand_id)continue;
    const group = reportsByCompany.get(report.brand_id) || [];
    group.push(report);
    reportsByCompany.set(report.brand_id,group);
  }
  return <div className="company-directory">
    <a className="skip-link" href="#company-directory-content">Skip to workspaces</a>
    <header className="directory-header">
      <a className="brand" href="/"><span className="brand-mark"><ScanLine size={18}/></span>BrandQA</a>
      <span>Workspaces</span>
    </header>
    <main className="directory-main" id="company-directory-content">
      <div className="directory-title">
        <div><h1>Workspaces</h1><p>Manage brand context and review your creatives.</p></div>
        <a className="workspace-primary" href="/setup"><Plus size={17}/> New company</a>
      </div>
      {loading && <p role="status">Loading companies…</p>}
      {error && <p role="alert" className="error">{error}</p>}
      {!loading&&!error&&<section className="directory-list" aria-label="Saved companies">
        <div className="directory-toolbar"><span>{companies.length} {companies.length===1?"company":"companies"}</span><label className="directory-search"><Search size={17} aria-hidden="true"/><input type="search" aria-label="Find a company" placeholder="Find a company" value={query} onChange={e=>setQuery(e.target.value)}/></label></div>
        {matches.length>0?<><div className="directory-columns" aria-hidden="true"><span>Company</span><span>Reviews</span><span>Last reviewed</span><span/></div>
          <ul>{matches.map(company=>{
            const group=(reportsByCompany.get(company.id)||[]).slice().sort((a,b)=>b.created_at.localeCompare(a.created_at));
            const latest=group[0];
            return <li key={company.id}><a className="directory-row" href={"/overview?brand="+encodeURIComponent(company.id)}>
              <span className="directory-company"><span className="company-initial">{company.name.trim().slice(0,2).toUpperCase()}</span><span><strong>{company.name}</strong>{company.company?.industry&&<small>{company.company.industry}</small>}</span></span>
              <span className="directory-count" aria-label={`${group.length} reviews`}>{group.length}<small> reviews</small></span>
              <span className="directory-last">{latest?<time dateTime={latest.created_at}>{new Date(latest.created_at).toLocaleDateString([], {month:"short",day:"numeric",year:"numeric"})}</time>:"—"}</span>
              <ArrowRight className="directory-arrow" size={17} aria-hidden="true"/>
            </a></li>;
          })}</ul></>:<p className="directory-empty">{query.trim()?"No companies match your search.":"Add a company to start reviewing creatives."}</p>}
      </section>}
      <footer className="directory-footer">
        {!loading && reports.some(report => !report.brand_id)&&<a href="/?brand=unassigned"><Building2 size={16}/> Unassigned reviews</a>}
        <a href="/quality">Quality benchmarks <ArrowRight size={15}/></a>
      </footer>
    </main>
  </div>;
}
