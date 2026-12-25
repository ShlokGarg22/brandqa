"""Bounded searches for public product feedback."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta, date
import json
import os
import re
from urllib.parse import urlencode, urlsplit
from urllib.request import urlopen
import httpx

ACTORS = {"Reddit":"quarra~reddit-search-scraper","Amazon":"themineworks~amazon-reviews",
          "Flipkart":"smart_albatross~flipkart-reviews-scraper"}


def listings(name,host,category):
    params = dict(engine="google",q=f'site:{host} {name} {category}',hl="en",
                  gl="in" if host in ("amazon.in","flipkart.com") else "us",api_key=os.environ["SERPAPI_API_KEY"])
    with urlopen("https://serpapi.com/search.json?"+urlencode(params),timeout=15) as response:
        results=json.load(response).get("organic_results",[])
    found={}
    for hit in results:
        url=urlsplit(hit["link"])
        title=hit.get("title","")
        if url.scheme!="https" or url.netloc not in (host,"www."+host):
            continue
        if not re.search(r"\b"+re.escape(name)+r"\b",title,re.I):
            continue
        match=re.search(r"/dp/([A-Z0-9]{10})(?:/|$)" if host.startswith("amazon") else r"/p/(itm\w+)",url.path)
        if match:
            ref=match[1]
            link="https://www."+host+url.path
            if host=="flipkart.com":
                try:
                    html=httpx.get(link,timeout=6).text
                except httpx.HTTPError:
                    continue
                pid=re.search(re.escape(url.path)+r"\?pid=([A-Z0-9]{16})",html)
                if not pid:
                    continue
                ref=pid[1]
                link+="?pid="+ref
            found[ref]=dict(title=title,url=link)
        if len(found)==3:
            break
    return found


def run(source, inputs):
    with httpx.Client(base_url="https://api.apify.com/v2/",timeout=65,
                      headers={"Authorization":"Bearer "+os.environ["APIFY_TOKEN"].strip()}) as client:
        response=client.post("acts/"+ACTORS[source]+"/runs",json=inputs,
            params={"maxTotalChargeUsd":"0.10","timeout":95,"waitForFinish":50})
        response.raise_for_status()
        job=response.json()["data"]
        if job["status"] in ("RUNNING","READY"):
            response=client.get("actor-runs/"+job["id"],params={"waitForFinish":48})
            response.raise_for_status()
            job=response.json()["data"]
        if job["status"]!="SUCCEEDED" and source!="Flipkart":
            raise RuntimeError(job["status"])
        response=client.get("datasets/"+job["defaultDatasetId"]+"/items",params={"clean":"true","limit":45})
        response.raise_for_status()
        rows=response.json()
        if not rows and job["status"]!="SUCCEEDED":
            raise RuntimeError("Incomplete run")
        return rows,job["status"]!="SUCCEEDED"


def collect(source,name,domain,category,today):
    if source=="Reddit":
        return {},run(source,dict(commentSearchQueries=[f'"{name}"'],
            searchSort="new",strictSearch=True,maxItems=35,maxPostsPerSource=25,
            postedAfter=(today-timedelta(days=365)).isoformat()))
    host="flipkart.com" if source=="Flipkart" else "amazon.in" if domain.endswith(".in") else "amazon.com"
    products=listings(name,host,category)
    if not products:
        return {},([],False)
    inputs=(dict(asins=list(products),marketplace=host,maxReviews=15,sortBy="recent",includeInternational=False)
            if source=="Amazon" else dict(products=[p["url"] for p in products.values()],
                maxReviewsPerProduct=14,sort="MOST_RECENT",newerThan=(today-timedelta(days=365)).isoformat()))
    return products,run(source,inputs)




def normalize(source,products,rows,name,today):
    for r in rows:
        if not isinstance(r,dict):
            continue
        try:
            d=date.fromisoformat(str(r.get("createdAt") or r.get("date") or r.get("dateEstimated"))[:10])
        except ValueError:
            continue
        if not 0 <= (today-d).days <= 365:
            continue
        text=" ".join(str(r.get("body") or r.get("text") or "").split())[:1400]
        if not text:
            continue
        if source=="Reddit":
            link=r.get("url","")
            if not re.fullmatch(r"https://(?:www\.)?reddit\.com/r/[\w]+/comments/[\w/.-]+",link):
                continue
            if name.lower() not in text.lower() or r.get("isDeletedOrRemoved"):
                continue
            title=r.get("postTitle") or r.get("title") or "Reddit discussion"
        else:
            product=products.get(r.get("asin") or r.get("productId"))
            if not product:
                continue
            title,link=product["title"],product["url"]
            if source=="Amazon" and re.fullmatch(r"[A-Z0-9]{8,24}",str(r.get("reviewId",""))):
                link="https://"+urlsplit(link).netloc+"/gp/customer-reviews/"+r["reviewId"]
        yield dict(origin=source,url=link,title=title[:140],text=text,
                   date=d.isoformat()[:7] if source=="Flipkart" else d.isoformat(),
                   recent=(today-d).days<=90 and source!="Flipkart",rating=r.get("rating"))


def gather(name,domain,category,today):
    if not os.getenv("APIFY_TOKEN","").strip():
        return [],["Apify"]
    sources=["Reddit","Amazon"]+(["Flipkart"] if domain.endswith(".in") else [])
    def read(src):
        try:
            products,(rows,partial)=collect(src,name,domain,category[:55],today)
            return src,list(normalize(src,products,rows,name,today)),partial
        except Exception:
            return src,None,False
    items,failed=[],[]
    with ThreadPoolExecutor(max_workers=3) as pool:
        for source,batch,partial in pool.map(read,sources):
            if partial:
                failed.append(source+" (partial results)")
            if batch is None:
                failed.append(source)
            else:
                items.extend(batch)
    return sorted(items,key=lambda r:r["date"],reverse=True),failed

