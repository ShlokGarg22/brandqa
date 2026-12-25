"use client";

import { type FormEvent, useEffect, useState } from "react";
import { API, WorkspaceShell } from "../workspace-shell";
import "./landing-audit.css";

type Company = { id: string; name: string; company?: { website?: string } };
type SavedAudit = { id: string; url: string; captured_at: string; creative_name?: string };
type View = { id: string; device: string; url: string; text: string; width: number; height: number; has_screenshot: boolean };
type Recommendation = { title: string; problem: string; change: string; validation: string; page_id: string; page_quote: string };
type Comparison = { dimension: string; status: "aligned" | "mismatch" | "needs_verification"; explanation: string; page_id?: string; page_quote?: string; creative_id?: string; creative_quote?: string };
type PageSpeedDevice = { device: "mobile" | "desktop"; scores: Record<string, number>; metrics: Record<string, number>; error: string | null };
type PageSpeed = { checked_at: string; devices: PageSpeedDevice[] };
type Audit = SavedAudit & {
  views: View[];
  capture_errors: Record<string, string>;
  creative?: { name: string; report_id: string; image_index: number };
  review: { recommendations: Recommendation[]; comparison: Comparison[] } | null;
  review_error: string | null;
  pagespeed?: PageSpeed;
};

const scoreLabels = {
  performance: "Performance", accessibility: "Accessibility",
  "best-practices": "Best practices", seo: "SEO",
};
const metricLabels = {
  largest_contentful_paint_ms: "Largest Contentful Paint",
  total_blocking_time_ms: "Total Blocking Time",
  cumulative_layout_shift: "Cumulative Layout Shift",
};

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(API + path, { cache: "no-store", ...options });
  const body = await response.json();
  if (!response.ok) {
    const detail = typeof body.detail === "string" ? body.detail : body.detail?.[0]?.msg;
    throw new Error(detail || "Could not complete the request.");
  }
  return body;
}

export default function LandingAuditPage() {
  const [company, setCompany] = useState<Company>();
  const [history, setHistory] = useState<SavedAudit[]>([]);
  const [audit, setAudit] = useState<Audit>();
  const [url, setUrl] = useState("");
  const [device, setDevice] = useState("desktop");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const base = `/api/brands/${encodeURIComponent(company?.id || "")}/landing-audits`;
  const view = audit?.views.find(item => item.device === device) || audit?.views[0];

  useEffect(() => {
    const params = new URLSearchParams(location.search);
    const id = params.get("brand");
    if (!id) {
      setError("Choose a company to audit a landing page.");
      return;
    }
    const brandPath = `/api/brands/${encodeURIComponent(id)}`;
    const selectedAudit = params.get("audit");
    Promise.all([
      request<Company>(brandPath),
      request<SavedAudit[]>(`${brandPath}/landing-audits`),
    ]).then(async ([profile, savedAudits]) => {
      setCompany(profile);
      setUrl(profile.company?.website || "");
      setHistory(savedAudits);
      if (selectedAudit) {
        const result = await request<Audit>(`${brandPath}/landing-audits/${encodeURIComponent(selectedAudit)}`);
        setAudit(result);
        setUrl(result.url);
      }
    }).catch((failure: Error) => setError(failure.message));
  }, []);

  function showAudit(result: Audit) {
    setAudit(result);
    setUrl(result.url);
    setDevice(result.views[0].device);
    const current = new URL(location.href);
    current.searchParams.set("audit", result.id);
    window.history.replaceState(null, "", current);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setBusy("Capturing desktop and mobile evidence and reviewing the page…");
    try {
      const result = await request<Audit>(base, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url }),
        signal: AbortSignal.timeout(180_000),
      });
      showAudit(result);
      setHistory(previous => [result, ...previous]);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not audit the page.");
    } finally {
      setBusy("");
    }
  }

  async function openAudit(id: string) {
    setBusy("Opening saved audit…");
    setError("");
    try {
      showAudit(await request<Audit>(`${base}/${encodeURIComponent(id)}`));
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not open the audit.");
    } finally {
      setBusy("");
    }
  }

  async function runPageSpeed() {
    if (!audit) return;
    const auditId = audit.id;
    setBusy("Running Google PageSpeed on mobile and desktop…");
    setError("");
    try {
      const result = await request<PageSpeed>(`${base}/${encodeURIComponent(auditId)}/pagespeed`, {
        method: "POST", signal: AbortSignal.timeout(70_000),
      });
      setAudit(current => current?.id === auditId ? { ...current, pagespeed: result } : current);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Could not run Google PageSpeed.");
    } finally {
      setBusy("");
    }
  }

  if (!company) return <main className="overview-page"><p role={error ? "alert" : "status"}>{error || "Loading company…"}</p><a href="/">Company directory</a></main>;

  return <WorkspaceShell brand={company.id} name={company.name} section="context" subsection="landing-audit">
    <main className="overview-page landing-audit">
      <header className="overview-heading"><div><h1>Landing page audit</h1><p>Check what visitors see, how clearly the offer is explained, and what to improve.</p></div></header>
      <form className="company-info-preview landing-controls" onSubmit={submit}>
        <label>Landing page URL<input required type="url" maxLength={2048} value={url} onChange={event => setUrl(event.target.value)} placeholder="https://example.com/campaign" /></label>
        <button className="workspace-primary" type="submit" disabled={!!busy}>Audit website</button>
      </form>
      {error && <p role="alert" className="monitor-error">{error}</p>}
      {busy && <p role="status">{busy}</p>}
      {audit && <section className="landing-results" aria-label="Audit results">
        <div className="landing-findings">
          <section className="company-info-preview">
            <h2>What to improve</h2>
            {audit.review_error && <p role="status">{audit.review_error}</p>}
            {audit.review && (audit.review.recommendations.length ? audit.review.recommendations.slice(0,4).map((item, index) => <article key={index} className="landing-finding">
                            <h3>{index+1}. {item.title}</h3>
              <p>{item.change}</p>
              <details><summary>Why &amp; how to check</summary>
              <p>{item.problem}</p>
              <p><strong>Verify</strong> {item.validation}</p>
              <button type="button" className="secondary-button" onClick={() => setDevice(item.page_id.toLowerCase())}>{item.page_id.toLowerCase()} evidence</button>
              {item.page_quote && <blockquote>{item.page_quote}</blockquote>}</details>
            </article>) : <div><p>No clear problem found in the captured views.</p>
              <details open><summary>Optional shopper tests</summary>
                <ul className="result-points">
                  <li>Show the page for five seconds. Ask what shoppers think the main offer is.</li>
                  <li>Ask a mobile shopper to find the next step without help. Note where they hesitate.</li>
                  <li>Compare the offer and terms on desktop and mobile. Check that both match.</li>
                </ul>
              </details>
            </div>)}
          </section>
          {audit.creative && <section className="company-info-preview">
            <h2>Creative comparison</h2>
            <a href={`/?report=${encodeURIComponent(audit.creative.report_id)}&image=${audit.creative.image_index}`}>{audit.creative.name}</a>
            {audit.review?.comparison.map(item => <article className="landing-finding" key={item.dimension}>
              <h3>{item.dimension === "cta" ? "Call to action" : item.dimension} <span className="landing-verdict">{item.status.replaceAll("_", " ")}</span></h3>
              <p>{item.explanation}</p>
              {item.creative_quote && <blockquote><strong>Creative · {item.creative_id}</strong> {item.creative_quote}</blockquote>}
              {item.page_quote && <blockquote><strong>Page · {item.page_id?.toLowerCase()}</strong> {item.page_quote}</blockquote>}
            </article>)}
          </section>}
        </div>
        <div className="company-info-preview landing-capture">
          <h2>Page evidence</h2>
          <a href={view?.url || audit.url} target="_blank" rel="noreferrer">{view?.url || audit.url}</a>
          <button className="secondary-button" type="button" disabled={!!busy} onClick={()=>void runPageSpeed()}>{audit.pagespeed?"Refresh performance scores":"Check mobile and desktop performance"}</button>
          <div className="landing-devices" aria-label="Captured viewports">
            {audit.views.map(item => <button key={item.device} type="button" className="secondary-button" aria-pressed={item.device === view?.device} onClick={() => setDevice(item.device)}>{item.device}</button>)}
          </div>
          {view?.has_screenshot ? <img className="landing-screenshot" alt={`${view.device} capture of the landing page`} src={`${API}${base}/${audit.id}/screenshot/${view.device}`} /> : <p>Screenshot unavailable. Captured text is below.</p>}
          {view && <details><summary>Captured page text</summary><pre>{view.text}</pre></details>}
          {Object.entries(audit.capture_errors).map(([name, reason]) => <p className="landing-device-error" key={name}>{name} capture unavailable. {reason}</p>)}
        </div>
      </section>}
      {audit && <section className="company-info-preview landing-pagespeed" aria-label="Google PageSpeed Insights">
        <div className="overview-section-title">
          <div><h2>Google PageSpeed Insights</h2><p>Mobile and desktop Lighthouse scores from a simulated page load.</p></div>
        </div>
        {audit.pagespeed && <>
          <p><small>Last checked {new Date(audit.pagespeed.checked_at).toLocaleString()}</small></p>
          <div className="landing-speed-grid">
            {audit.pagespeed.devices.map(result => <article key={result.device} className="landing-finding">
              <h3>{result.device}</h3>
              {result.error ? <p role="status">{result.error}</p> : <>
                <dl>{Object.entries(scoreLabels).map(([key, label]) => <div key={key}>
                  <dt>{label}</dt><dd>{result.scores[key] === undefined ? "Unavailable" : `${result.scores[key]}/100`}</dd>
                </div>)}</dl>
                <dl>{Object.entries(metricLabels).filter(([key]) => result.metrics[key] !== undefined).map(([key, label]) => <div key={key}>
                  <dt>{label}</dt><dd>{key === "cumulative_layout_shift" ? result.metrics[key].toFixed(3) : `${Math.round(result.metrics[key]).toLocaleString()} ms`}</dd>
                </div>)}</dl>
              </>}
            </article>)}
          </div>
        </>}
        <a className="workspace-text-link" target="_blank" rel="noreferrer" href={`https://pagespeed.web.dev/analysis?url=${encodeURIComponent(audit.url)}`}>Open in PageSpeed Insights</a>
      </section>}
      {!!history.length && <section className="company-info-preview landing-history">
        <h2>Saved audits</h2>
        {history.map(item => <button className="secondary-button" type="button" disabled={!!busy} key={item.id} onClick={() => void openAudit(item.id)}>
          <span>{item.url}</span><small>{new Date(item.captured_at).toLocaleString()}{item.creative_name ? ` · ${item.creative_name}` : ""}</small>
        </button>)}
      </section>}
    </main>
  </WorkspaceShell>;
}


