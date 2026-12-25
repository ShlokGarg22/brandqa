type Post={url:string;date:string;format:string;likes:number|null;comments:number|null;hook:string;question:boolean};
export type ProfileTracking={error?:string;analysis_note?:string;checked?:string;retrieved?:number;accounts?:{
  analysis?:{headline:string;tactic:string;test:string;post_numbers:number[]};handle:string;counted?:number;formats:Record<string,number>;questions:number;posts:Post[];median:number|null;
}[]};

export function InstagramResults({data}:{data:ProfileTracking}){
  if(data.error)return <p role="status">{data.error}</p>;
  return <section aria-label="Instagram competitors">
    <h3>Competitor Instagram · Last 30 days</h3>
    {data.analysis_note&&<p>{data.analysis_note}</p>}
    {data.accounts?.map(account=>{
      const count=account.posts.length;
      const insight=account.analysis;
      const examples=insight ? insight.post_numbers.map(i=>account.posts[i-1]).filter(Boolean) : account.posts.slice(0,2);
      return <article className="trend-library-record brand-trend-action" key={account.handle}>
        <small>@{account.handle} · {count} posts</small>
        <h4>{insight?.headline||"Recent captions"}</h4>
        {count ? <>
          <ul className="trend-brief">
            {insight&&<li><b>Pattern</b>{insight.tactic.replace(/ in posts? \d+ \(.+$/i,".")}</li>}
            {examples.length>0&&<li><b>Posts</b><span>{examples.map(p=><a key={p.url} style={{display:"block"}} href={p.url} target="_blank" rel="noreferrer">
              {p.format} · {p.hook.split(/(?<=[?!.])\s/)[0].slice(0,85)||p.date} ↗
            </a>)}</span></li>}
            {insight&&<li><b>Test</b>{insight.test}</li>}
          </ul>
          <details><summary>Analytics &amp; all posts</summary>
            <p>{Object.entries(account.formats).map(([k,n])=>k+" × "+n).join(" · ")}</p>
            {account.median!=null&&<p>{account.median} median likes + comments across {account.counted??count} posts with public counts</p>}
            <p>{account.questions} posts used a question in the opening 100 characters.</p>
            {account.posts.map(p=><p key={p.url}><a href={p.url} target="_blank" rel="noreferrer">{p.date} · {p.format}</a> · {p.likes==null?"Likes hidden":p.likes+" likes"} · {p.comments==null?"Comments unavailable":p.comments+" comments"}<br/>{p.hook}</p>)}
          </details>
        </> : <p>No qualifying posts found. Check the handle or try again later.</p>}
      </article>
    })}
    <small>Sampled {data.retrieved} results on {data.checked}. Hidden counts are excluded from the median. Based on caption openings and formats.</small>
  </section>
}

