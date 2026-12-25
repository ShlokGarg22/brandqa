"""Company-scoped public competitor discovery and evidence-linked creative analysis."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from hashlib import sha256
import json
import logging
import os
import re
import unicodedata
from typing import Literal
from urllib.parse import parse_qs, urlencode, urlsplit

import numpy as np
import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator
from PIL import Image, ImageOps

from .analysis import analyze_image, preview
from .azure import azure_client, analyze_with_azure
from .regions import create_ocr, detect_text, measurements, annotate, crop_region, TesseractOCR, regions_from_result, find_text_phrase
from .trends import domain_for, search_sources, tavily_sources
from .creative_review import creative_review
from .document_ocr import AzureDocumentOCR, DocumentOCRError, document_ocr_config

PLATFORMS = ('facebook', 'instagram')
DOMAINS = ('facebook.com', 'instagram.com')
HANDLE = re.compile(r'^[A-Za-z0-9._-]{1,80}$')
INSTAGRAM_HANDLE = re.compile(r'^[A-Za-z0-9._]{1,30}$')
COMPANY_SUFFIXES = {'inc','ltd','limited','corp','corporation','company','llc','plc','gmbh','group'}
ACCOUNT_QUALIFIERS = {'official','global','worldwide','international','the','weare','team','shop','store','support','care'}
DIRECTORY_URL = 'https://www.wikidata.org/w/api.php'
DIRECTORY_PROPERTIES = {'facebook':'P2013','instagram':'P2003'}
ORGANIZATION_DESCRIPTION = re.compile(r'\b(?:company|corporation|brand|business|manufacturer|retailer|enterprise|conglomerate|organization|organisation|firm|chain|(?:advertising|marketing|creative|travel|news) agency|bank|airline|publisher|studio|cooperative|corporate)\b',re.I)
RESERVED_PROFILE_PATHS = {'login','ads','p','reel','reels','posts','share','explore','accounts','business','help','about','watch','stories','groups','events','pages','privacy','terms','search','profile.php','photo.php','story.php','permalink.php','videos','tv'}
COPY_SIGNALS = {
    'Convenience': r'\b(?:free (?:delivery|shipping)|easy returns|free returns|fast delivery|easy checkout)\b',
    'Innovation': r'\b(?:innovation|innovative|technology|engineered)\b',
    'Comfort': r'\b(?:comfort|comfortable|cushioning|comfy)\b',
    'Performance': r'\b(?:performance|training|workout|on and off the field|made for sport)\b',
    'Style and identity': r'\b(?:icons|iconic|originals|style|wardrobe|express yourself)\b',
    'Promotion': r'\b(?:discount|sale|save|[0-9]+\s*%\s*off|voucher)\b',
    'Launch or novelty': r'\b(?:all new|new in|introducing|just dropped|discover)\b',
    'Community': r'\b(?:join|community|club|team)\b',
}


class CompetitorProfile(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    name: str = Field(min_length=1,max_length=100)
    market: str = Field(default='IN',pattern=r'^[A-Z]{2}$')
    facebook_handles: list[str] = Field(default_factory=list,max_length=15)
    instagram_handles: list[str] = Field(default_factory=list,max_length=15)
    facebook_page_id: str = Field(default='',pattern=r'^(?:[0-9]{1,30})?$')
    active: bool = True

    @field_validator('facebook_handles','instagram_handles')
    @classmethod
    def handles(cls, values, info: ValidationInfo):
        result=[]
        for value in values:
            handle=value.strip().removeprefix('@').lower()
            pattern=INSTAGRAM_HANDLE if info.field_name=='instagram_handles' else HANDLE
            if not pattern.fullmatch(handle) or handle in RESERVED_PROFILE_PATHS:
                raise ValueError('Enter a profile handle or numeric page ID, without the URL.')
            if handle not in result:
                result.append(handle)
        return result

    def identity(self):
        return ' '.join(self.name.casefold().split())+'|'+self.market


class PublicCapture(BaseModel):
    model_config = ConfigDict(extra='forbid',str_strip_whitespace=True,allow_inf_nan=False)
    source_url: str = Field(min_length=1,max_length=2000)
    advertiser_url: str = Field(min_length=1,max_length=1000)
    advertiser_name: str = Field(min_length=1,max_length=150)
    platforms: list[Literal['facebook','instagram']] = Field(default_factory=list,max_length=2)
    caption: str = Field(default='',max_length=2500)
    headline: str = Field(default='',max_length=300)
    category: str = Field(default='',max_length=120)
    cta: str = Field(default='',max_length=100)
    started_on: date | None = None
    ad_status: Literal['active','inactive','unknown'] = 'unknown'
    multiple_versions: bool = False
    likes: int | None = Field(default=None,ge=0,le=10**12)
    comments: int | None = Field(default=None,ge=0,le=10**12)
    shares: int | None = Field(default=None,ge=0,le=10**12)
    views: int | None = Field(default=None,ge=0,le=10**12)
    observed: bool = False


def profile_handle(url):
    domain=domain_for(url,DOMAINS)
    if not domain:
        raise ValueError('Use a public HTTPS Facebook or Instagram profile URL.')
    parsed=urlsplit(url);path=parsed.path.strip('/').split('/')
    if domain=='facebook.com' and path==['profile.php']:
        ids=parse_qs(parsed.query).get('id',[])
        if len(ids)==1 and re.fullmatch(r'[0-9]{1,30}',ids[0]):
            path=ids
    pattern=INSTAGRAM_HANDLE if domain=='instagram.com' else HANDLE
    if len(path)!=1 or not pattern.fullmatch(path[0]) or path[0].lower() in RESERVED_PROFILE_PATHS:
        raise ValueError('Enter the advertiser’s profile URL.')
    platform=domain.split('.')[0]
    return platform,path[0].lower(),f'https://www.{domain}/{path[0].lower()}/'


def name_words(value):
    normalized=unicodedata.normalize('NFKD',value.casefold())
    return re.findall(r'[^\W_]+',''.join(c for c in normalized if not unicodedata.combining(c)))


def brand_name_key(name):
    brand_words=name_words(name)
    while len(brand_words)>1 and brand_words[-1] in COMPANY_SUFFIXES:
        brand_words.pop()
    if len(brand_words)>1 and brand_words[0]=='the':
        brand_words.pop(0)
    return ''.join(brand_words)


def brand_account_match(name,handle,title='',direct_profile=False,market=''):
    """Conservative name-only lead screening; user confirmation is still required."""
    brand=brand_name_key(name)
    account=''.join(name_words(handle))
    if not brand:
        return False
    if brand==account:
        return True
    title_words=name_words(title)
    qualifiers=ACCOUNT_QUALIFIERS|{market.casefold()}
    if any(account==brand+qualifier or account==qualifier+brand for qualifier in qualifiers):
        return True
    if direct_profile and title_words:
        # An explicit official-profile title can identify a handle unrelated to the name.
        # Broad post titles mentioning the competitor are insufficient.
        title_brand=''.join(w for w in title_words if w not in {'facebook','instagram','official','verified','profile','account','the'})
        if title_brand==brand:
            return True
        if title_brand==account and account.startswith(brand) and {'official','verified'}&set(title_words):
            return True
    if not direct_profile and account.startswith(brand) and len(account)>len(brand):
        # Regional or product accounts need a title that actually identifies the account.
        title_compact=''.join(title_words)
        return title_compact.startswith(account) or ('by'+account) in title_compact
    return False


def directory_accounts(name,client=None):
    """Find listed social identifiers on a single matching public organization record."""
    own_client=client is None
    client=client or httpx.Client(timeout=10,follow_redirects=False,headers={'User-Agent':'BrandQA/1.0 (local creative analysis)','Accept':'application/json'})
    result={platform:[] for platform in PLATFORMS}
    try:
        response=client.get(DIRECTORY_URL,params={'action':'wbsearchentities','search':name,'language':'en','type':'item','limit':15,'format':'json'})
        response.raise_for_status()
        key=brand_name_key(name)
        matches=[]
        for item in response.json().get('search',[]):
            aliases={brand_name_key(item.get('label','')),brand_name_key(item.get('match',{}).get('text',''))}
            if re.fullmatch(r'Q[0-9]+',item.get('id','')) and key in aliases and ORGANIZATION_DESCRIPTION.search(item.get('description','')):
                matches.append(item)
        if not matches or len(matches)>5:
            return result
        response=client.get(DIRECTORY_URL,params={'action':'wbgetentities','ids':'|'.join(item['id'] for item in matches),'props':'claims','format':'json'})
        response.raise_for_status()
        entities=response.json().get('entities',{})
        listed=[]
        for entity in matches:
            accounts={platform:[] for platform in PLATFORMS}
            claims=entities.get(entity['id'],{}).get('claims',{})
            for platform,prop in DIRECTORY_PROPERTIES.items():
                for claim in claims.get(prop,[]):
                    if claim.get('rank')=='deprecated' or 'P582' in claim.get('qualifiers',{}):
                        continue
                    handle=claim.get('mainsnak',{}).get('datavalue',{}).get('value')
                    if not isinstance(handle,str):
                        continue
                    try:
                        _,handle,url=profile_handle(f'https://www.{platform}.com/{handle.strip("/")}')
                    except ValueError:
                        continue
                    accounts[platform].append({'handle':handle,'url':url,'title':entity['label'],'source_url':f'https://www.wikidata.org/wiki/{entity["id"]}','source_kind':'directory'})
            if any(accounts.values()):
                listed.append(accounts)
        return listed[0] if len(listed)==1 else result
    except (httpx.HTTPError,ValueError,TypeError,KeyError) as exc:
        logging.getLogger(__name__).warning('Competitor directory lookup unavailable: %s',type(exc).__name__)
        return result
    finally:
        if own_client:
            client.close()


def source_identity(url):
    """Canonical public ad/post URLs, excluding profiles and generic search results."""
    if re.fullmatch(r'[0-9]{1,30}', url):
        url = 'https://www.facebook.com/ads/library/?id=' + url
    domain=domain_for(url,DOMAINS)
    if not domain:
        raise ValueError('Only HTTPS public Facebook and Instagram record links are supported.')
    parsed=urlsplit(url); parts=parsed.path.strip('/').split('/'); query=parse_qs(parsed.query)
    if domain=='facebook.com' and parts==['ads','library']:
        ids=query.get('id',[])
        if len(ids)==1 and re.fullmatch(r'[0-9]{1,30}',ids[0]):
            return {'kind':'ad','source_platform':'meta','public_id':ids[0],'url':f'https://www.facebook.com/ads/library/?id={ids[0]}','handle':''}
    if domain=='instagram.com':
        if len(parts) in (2,3) and parts[-2] in ('p','reel','tv') and re.fullmatch(r'[A-Za-z0-9_-]{4,100}',parts[-1]):
            if len(parts)==3 and (not INSTAGRAM_HANDLE.fullmatch(parts[0]) or parts[0].lower() in RESERVED_PROFILE_PATHS):
                raise ValueError('Invalid Instagram post author in source URL.')
            handle=parts[0].lower() if len(parts)==3 else ''
            return {'kind':'post','source_platform':'instagram','public_id':parts[-1],'url':f'https://www.instagram.com/{parts[-2]}/{parts[-1]}/','handle':handle}
    if domain=='facebook.com':
        if len(parts)>=3 and HANDLE.fullmatch(parts[0]) and parts[1] in ('posts','videos','reel','reels') and re.fullmatch(r'[A-Za-z0-9_-]{3,150}',parts[-1]):
            return {'kind':'post','source_platform':'facebook','public_id':parts[-1],'url':f'https://www.facebook.com/{parts[0]}/{parts[1]}/{parts[-1]}/','handle':parts[0].lower()}
        if len(parts)==2 and parts[0] in ('reel','watch') and parts[1].isdigit():
            return {'kind':'post','source_platform':'facebook','public_id':parts[1],'url':f'https://www.facebook.com/{parts[0]}/{parts[1]}/','handle':''}
        if parts in (['watch'], ['photo.php'], ['photo']):
            key = 'v' if parts == ['watch'] else 'fbid'
            ids = query.get(key, [])
            if len(ids) == 1 and re.fullmatch(r'[0-9]{1,30}', ids[0]):
                return {'kind':'post','source_platform':'facebook','public_id':ids[0],
                        'url':f'https://www.facebook.com/{parts[0]}/?{key}={ids[0]}','handle':''}
        if parts in (['permalink.php'], ['story.php']):
            ids=query.get('story_fbid',[]);owners=query.get('id',[])
            if len(ids)==len(owners)==1 and re.fullmatch(r'[A-Za-z0-9_-]{3,150}',ids[0]) and re.fullmatch(r'[0-9]{1,30}',owners[0]):
                return {'kind':'post','source_platform':'facebook','public_id':ids[0],'url':f'https://www.facebook.com/permalink.php?story_fbid={ids[0]}&id={owners[0]}','handle':owners[0]}
    raise ValueError('Use an individual Ad Library ID, Facebook post/video or Instagram post/reel link.')


def public_links(profile):
    params={'active_status':'active','ad_type':'all','country':profile['market']}
    if profile.get('facebook_page_id'):
        params.update(search_type='page',view_all_page_id=profile['facebook_page_id'])
    else:
        params.update(q=profile['name'],search_type='keyword_unordered')
    query=urlencode(params)
    return {'ad_library':'https://www.facebook.com/ads/library/?'+query,
            'facebook':['https://www.facebook.com/'+h+'/' for h in profile.get('facebook_handles',[])],
            'instagram':['https://www.instagram.com/'+h+'/' for h in profile.get('instagram_handles',[])]}


def discover_public(profile, client=None, account_lookup=directory_accounts):
    """Web search yields candidate citations; account attribution and content remain reviewable."""
    deployment=os.getenv('AZURE_OPENAI_DEPLOYMENT','')
    tavily_key = os.getenv('TAVILY_API_KEY', '').strip() if client is None else ''
    directory=account_lookup(profile['name']) if any(not profile.get(p+'_handles') for p in PLATFORMS) else {}
    def search(platform):
        domain=platform+'.com'; handles=profile.get(platform+'_handles',[])
        profile_candidates={item['handle']:item for item in directory.get(platform,[]) if not handles}
        hints=list(profile_candidates)
        try:
            prompt=('Locate public individual '+platform+' posts, reels or videos from the specified competitor accounts. '
                    'Search indexed public results, prioritizing recent dated content. Use only direct platform citations, never infer author identity from brand name alone. '
                    'Return original post URLs, avoid keyword search pages, fan accounts and other advertisers. Do not invent metrics or content. '
                    + ('Also cite the direct URLs of likely official brand or regional profiles. Find those accounts by brand name and market, even if recent posts are unavailable. Nobody has approved a handle yet. ' if not handles else 'Restrict results to the approved handles. ')
                    +
                    'Brand, approved handles and unconfirmed directory account leads: '+json.dumps({'name':profile['name'],'market':profile['market'],'handles':handles,'directory_hints':hints},ensure_ascii=False))
            sources, queries = [], []
            if tavily_key:
                query = f'{profile["name"]} {platform} official account posts reels videos {" ".join((handles or hints)[:3])}'
                try:
                    sources = tavily_sources(query, (domain,), tavily_key, time_range=None)
                    queries = [query]
                except (httpx.HTTPError, ValueError) as exc:
                    logging.getLogger(__name__).warning('Competitor %s Tavily lookup unavailable: %s', platform, type(exc).__name__)
            if not sources:
                c=client or azure_client(timeout=25)
                response=c.responses.create(model=deployment,tools=[{'type':'web_search','filters':{'allowed_domains':[domain]}}],tool_choice='required',include=['web_search_call.action.sources'],input=prompt,max_output_tokens=1300)
                sources,queries=search_sources(response,(domain,))
            accepted=[]; rejected=[]
            def add_profile(handle,url,title,source_url,source_kind):
                if handle in profile_candidates and profile_candidates[handle]['source_kind']=='directory':
                    return True
                if handle in handles or not brand_account_match(profile['name'],handle,title,source_kind=='profile',profile['market']):
                    return False
                previous=profile_candidates.get(handle)
                if previous is None or source_kind=='profile':
                    profile_candidates[handle]={'handle':handle,'url':url,'title':title[:300],'source_url':source_url,'source_kind':source_kind}
                return True
            for source in sources:
                try:
                    identity=source_identity(source['url'])
                    if identity['kind']!='post':
                        raise ValueError('Source is not an individual social post.')
                    if handles and identity['handle'] and identity['handle'] not in handles:
                        raise ValueError('URL advertiser is outside the approved profile handles.')
                    if not handles and identity['handle']:
                        _,handle,url=profile_handle(f'https://www.{domain}/{identity["handle"]}/')
                        if not handle.isdigit() and not add_profile(handle,url,source.get('title',''),identity['url'],'post'):
                            raise ValueError('Named post author does not match the competitor name. Confirm an alternative account manually.')
                    accepted.append({**identity,'title':source.get('title','')[:400],'cited':source.get('cited',False),
                                     'identity_status':'profile_url_match' if identity['handle'] in handles else 'verify_author','status':'candidate'})
                except ValueError as exc:
                    if not handles:
                        try:
                            source_platform,handle,url=profile_handle(source['url'])
                            if source_platform==platform and add_profile(handle,url,source.get('title',''),source['url'],'profile'):
                                continue
                        except ValueError:
                            pass
                    rejected.append({'url':source['url'],'title':source.get('title','')[:300],'reason':str(exc)})
            # Opaque post URLs, particularly on Instagram, cannot establish an account.
            # Make one focused profile lookup when the first search supplied no account leads.
            if not handles and not profile_candidates:
                try:
                    c=client or azure_client(timeout=25)
                    profile_response=c.responses.create(model=deployment,tools=[{'type':'web_search'}],tool_choice='required',include=['web_search_call.action.sources'],input=(
                        f'Find the direct public {platform} profile URL of the official brand or regional account for '+json.dumps({'name':profile['name'],'market':profile['market']},ensure_ascii=False)+f'. Search the brand’s official website and indexed {domain} profile results. Cite actual {domain} profile URLs only. Do not guess account handles.'),max_output_tokens=700)
                    profile_sources,profile_queries=search_sources(profile_response,(domain,))
                    queries=list(dict.fromkeys([*queries,*profile_queries]))
                    for source in profile_sources:
                        try:
                            source_platform,handle,url=profile_handle(source['url'])
                            if source_platform==platform:
                                add_profile(handle,url,source.get('title',''),source['url'],'profile')
                        except ValueError:
                            pass
                except Exception as exc:
                    logging.getLogger(__name__).warning('Competitor %s profile lookup unavailable: %s',platform,type(exc).__name__)
            return {'platform':platform,'status':'candidates_found' if accepted else 'profiles_found' if profile_candidates else 'no_candidates','queries':queries,'candidates':accepted,'profile_candidates':list(profile_candidates.values()),'rejected':rejected}
        except Exception as exc:
            logging.getLogger(__name__).warning('Competitor %s search unavailable: %s',platform,type(exc).__name__)
            return {'platform':platform,'status':'profiles_found' if profile_candidates else 'unavailable','queries':[],'candidates':[],'profile_candidates':list(profile_candidates.values()),'rejected':[]}
    with ThreadPoolExecutor(max_workers=2) as pool:
        batches=list(pool.map(search,PLATFORMS))
    seen=set()
    for batch in batches:
        unique=[]
        for candidate in batch['candidates']:
            key=(candidate['source_platform'],candidate['public_id'])
            if key not in seen:
                seen.add(key);unique.append(candidate)
        batch['candidates']=unique
    return {'status':'ready' if any(x['candidates'] or x.get('profile_candidates') for x in batches) else 'no_candidates','searched_at':datetime.now(timezone.utc).isoformat(),
            'platforms':batches,'links':public_links(profile),
            'notice':'Search returns source-linked candidates. Open the original page to verify the advertiser, date, visible creative and any public engagement values before capturing it.'}


def copy_signals(capture):
    signals=[]
    for name,pattern in COPY_SIGNALS.items():
        for field in ('caption','headline'):
            text=capture.get(field,'')
            match=re.search(pattern,text,re.I)
            if match:
                signals.append({'name':name,'field':field,'excerpt':match.group(0)})
                break
    return signals


def register_capture(store, brand_id, competitor_id, capture, image_data=None):
    profile=store.get_competitor(brand_id,competitor_id)
    if not profile.get('active',True):
        raise ValueError('Activate this competitor before adding captures.')
    if not capture.observed:
        raise ValueError('Open the source and confirm you inspected the visible record.')
    identity=source_identity(capture.source_url)
    advertiser_platform,handle,advertiser_url=profile_handle(capture.advertiser_url)
    if handle not in profile.get(advertiser_platform+'_handles',[]):
        raise ValueError('The advertiser profile does not match an approved watchlist handle.')
    if identity['kind']=='ad' and advertiser_platform!='facebook':
        raise ValueError('An Ad Library record must use its displayed Facebook advertiser page.')
    if identity['kind']=='post' and (identity['source_platform']!=advertiser_platform or (capture.platforms and set(capture.platforms)!={advertiser_platform})):
        raise ValueError('The post platform and advertiser profile must match.')
    if identity['handle'] and identity['handle'] != handle:
        raise ValueError('The post URL belongs to a different account.')
    if capture.started_on and capture.started_on > date.today():
        raise ValueError('The observed publication or start date cannot be in the future.')
    if not capture.caption and not capture.headline and not image_data:
        raise ValueError('Add visible copy or a public creative image.')
    if identity['kind']=='ad' and any(getattr(capture,k) is not None for k in ('likes','comments','shares','views')):
        raise ValueError('Public engagement counts apply only to organic post captures.')
    fields=capture.model_dump(mode='json',exclude={'observed','source_url','advertiser_url'})
    fields['platforms']=sorted(set(fields['platforms']))
    if identity['kind']=='post':
        fields.update(ad_status='unknown',multiple_versions=False,platforms=[advertiser_platform])
    image_report=None
    if image_data:
        report,_=analyze_image(image_data)
        image_report={k:v for k,v in report.to_dict().items() if k!='visual_fingerprint'}
    payload={**fields,**identity,'advertiser_url':advertiser_url,'market':profile['market'],'provenance':'reviewed_public_capture',
             'copy_signals':copy_signals(fields),'asset':image_report,'analysis':None}
    key=sha256(json.dumps({k:v for k,v in payload.items() if k!='analysis'},sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()
    return store.save_competitor_creative(brand_id,competitor_id,key,payload,image_data)


def reliable_regions(image, engine):
    initial = [r for r in detect_text(image,360,engine) if r.confidence>=.8 and len(re.findall(r'[A-Za-z]',r.text))>=3]
    # A couple of fragments can be detected while the main headline is still missed.
    if sum(len(re.findall(r'[A-Za-z]',r.text)) for r in initial)>=25 or not isinstance(engine,TesseractOCR):
        return initial,'standard'
    # Small social previews often have a narrow horizontal overlay among photographs.
    # Scan overlapping bands with block segmentation, inverse luminance and bounded upscaling.
    block_engine=TesseractOCR(engine.executable,6)
    candidates=list(initial)
    def collect(prepared, band, top):
        for region in detect_text(prepared,360,block_engine):
            if region.confidence<.8 or len(re.findall(r'[A-Za-z]',region.text))<4:
                continue
            points=[[round(x*band.width/prepared.width),top+round(y*band.height/prepared.height)] for x,y in region.polygon]
            candidates.extend(regions_from_result({'rec_texts':[region.text],'rec_scores':[region.confidence],'rec_polys':[points]},image,360))
    for fraction in range(0,91,9):
        top=round(image.height*fraction/100); bottom=min(image.height,top+round(image.height*.21))
        if bottom-top<12:
            continue
        band=image.crop((0,top,image.width,bottom))
        scale=max(1,min(3,1800/max(band.size)))
        enlarged=band.resize((round(band.width*scale),round(band.height*scale)))
        prepared=ImageOps.invert(ImageOps.autocontrast(enlarged.convert('L'))).convert('RGB')
        collect(prepared,band,top)
    # Isolate bright, nearly neutral lettering that is laid over a textured photograph.
    for fraction in range(0,91,9):
        top=round(image.height*fraction/100); bottom=min(image.height,top+round(image.height*.28))
        if bottom-top<12:
            continue
        band=image.crop((0,top,image.width,bottom))
        rgb=np.asarray(band.convert('RGB'),dtype=np.int16)
        low=rgb.min(axis=2); high=rgb.max(axis=2)
        white=(low>=205)&((high-low)<=35)
        if not .002 <= float(white.mean()) <= .35:
            continue
        scale=max(1,min(3,1800/max(band.size)))
        mask=Image.fromarray(np.where(white,0,255).astype('uint8')).convert('RGB')
        prepared=mask.resize((round(band.width*scale),round(band.height*scale)))
        collect(prepared,band,top)
    output=[]
    for candidate in sorted(candidates,key=lambda r:r.confidence,reverse=True):
        x0,y0,x1,y1=candidate.box
        overlaps=False
        for region in output:
            a,b,c,d=region.box
            intersection=max(0,min(x1,c)-max(x0,a))*max(0,min(y1,d)-max(y0,b))
            if intersection>=.5*min((x1-x0)*(y1-y0),(c-a)*(d-b)):
                overlaps=True;break
        if not overlaps:
            output.append(candidate)
    output.sort(key=lambda r:(r.box[1],r.box[0]))
    for i,region in enumerate(output,1):region.id=f'T{i}'
    return output,'overlapping text-band fallback'


def guard_transcriptions(analysis, regions):
    """Exact quoted visible copy needs a reliable matching cited OCR region."""
    targets=list(analysis.get('findings',[]))
    targets.extend(i for area in (analysis.get('design_breakdown') or {}).get('areas',[]) for i in area.get('items',[]))
    for item in targets:
        if (item.get('verification') or {}).get('verdict')!='supported':
            continue
        observation=item.get('observation','')
        if re.search(r'\b(?:no (?:visible |legible |readable |detectable )?text|no text is visible|contains no text)\b',observation,re.I):
            item['verification']={'verdict':'uncertain','reason':'An OCR result or image preview cannot establish complete absence of text. Inspect the original, including small product lettering.'}
            continue
        quotes=[quoted.strip() for pair in re.findall(r'["“]([^"”]{2,120})["”]|(?<!\w)[\'‘]([^\'’]{2,120})[\'’](?!\w)',observation) for quoted in pair if quoted.strip()]
        if not quotes:
            continue
        cited=[r for r in regions if r.id in item.get('evidence_ids',[])]
        missing=[q for q in quotes if not find_text_phrase(q,cited)]
        if missing:
            item['verification']={'verdict':'uncertain','reason':'The quoted text was not established by cited high-confidence local text regions: '+', '.join(missing)+'. Inspect the original creative.'}


def analyze_competitor_asset(record, image_data, use_model=True):
    report,image=analyze_image(image_data,360)
    regions=[]; ocr_error=None; ocr_method='unavailable'
    try:
        endpoint, key = document_ocr_config()
        if endpoint and key:
            try:
                regions = detect_text(image, 360, AzureDocumentOCR(endpoint, key))
            except DocumentOCRError:
                pass
        if regions:
            ocr_method = 'azure_document_intelligence'
        else:
            regions,ocr_method=reliable_regions(image,create_ocr())
    except Exception:
        ocr_error='Text extraction unavailable.'
    stats=measurements(image,regions)
    if not regions:
        stats['text_polygon_coverage_fraction']=None
    analysis,error=None,None
    if use_model:
        try:
            context=json.dumps({'task':'Public competitor creative. Explain visible design principles and messaging only. The accompanying caption and CTA are separate from the image; avoid treating them as visible image text. Describe decorative or uncertain lettering by visual form and placement without guessing its exact words. Quote visible copy only when a high-confidence supplied OCR region contains it and cite that region. The observed version may be one of several. Do not infer audience targeting, private performance, or official brand compliance.',
                                'advertiser':record['advertiser_name'],'caption':record['caption'],'headline':record['headline'],'cta':record['cta'],'source':record['url']},ensure_ascii=False)
            crops=[(r.id,crop_region(image,r)[0]) for r in sorted((r for r in regions if r.confidence>=.8),key=lambda r:(r.id not in stats.get('layout', {}).get('key_copy_regions', []), -r.preview_height_px))[:4]]
            analysis=analyze_with_azure(image,annotate(image,regions),preview(image,360),regions,stats,crops,context)
            guard_transcriptions(analysis,regions)
        except Exception as exc:
            logging.getLogger(__name__).warning('Competitor creative model analysis failed: %s',type(exc).__name__)
            error='Azure creative analysis unavailable. Local measurements are saved; retry later.'
    return {'image':report.to_dict(),'regions':[r.to_dict() for r in regions],'measurements':stats,'ocr_error':ocr_error,'ocr_method':ocr_method,'analysis':analysis,'analysis_error':error,
            'notice':'Observations concern the selected public creative version. The source capture does not establish ad spend, audience response or measured performance.'}


def image_format(image):
    if not image.get('width') or not image.get('height'):
        return ''
    aspect = image['width'] / image['height']
    return 'portrait' if aspect < .85 else 'landscape' if aspect > 1.15 else 'square or near-square'


def comparable_creatives(image, brief, companies):
    """Use known context to rank captured images without attributing performance."""
    def normalized(value):
        return ' '.join(re.findall(r'\w+', (value or '').casefold()))

    market = normalized(brief.get('market'))
    market = {'india':'in','united states':'us','united kingdom':'gb','uk':'gb','global':''}.get(market, market)
    category = normalized(brief.get('category'))
    channels = set(normalized(brief.get('channel')).split()) & set(PLATFORMS)
    shape = image_format(image.get('image') or {})
    own = creative_review(image)['roles']
    candidates = []
    for profile, records in companies:
        for record in records:
            if not record.get('has_image'):
                continue
            values = {'Market': normalized(record.get('market')), 'Category': normalized(record.get('category')),
                      'Channel': set(record.get('platforms') or []), 'Image shape': image_format(record.get('asset') or {})}
            target = {'Market': market, 'Category': category, 'Channel': channels, 'Image shape': shape}
            if any(target[key] and values[key] and target[key] != values[key] for key in ('Market', 'Category')):
                continue
            matches = [key for key in ('Market', 'Category', 'Image shape') if target[key] and target[key] == values[key]]
            if channels & values['Channel']:
                matches.append('Channel')
            missing = [key for key in target if not target[key] or not values[key]]
            different = [key for key in target if key not in matches and key not in missing]
            review = creative_review(record.get('analysis') or {})['roles']
            for role, field in (('hook', 'headline'), ('cta', 'cta')):
                if role not in review and record.get(field):
                    review[role] = {'text':record[field], 'evidence_ids':[], 'source':'public listing'}
            idea = ''
            for role, label in (('cta', 'action wording'), ('hook', 'opening line'), ('proof', 'presentation of supporting claims'), ('product', 'product naming')):
                if role in own and role in review and normalized(own[role]['text']) != normalized(review[role]['text']):
                    idea = f"Test a variant that changes only the {label}. Keep the creative's own verified product facts and measure the same campaign KPI."
                    break
            candidates.append({'id':record['id'], 'competitor_id':profile['id'], 'name':profile['name'],
                               'url':record['url'], 'captured_at':record.get('created_at'), 'roles':review,
                               'matches':matches, 'missing':missing, 'different':different, 'test_idea':idea,
                               'source_key':(profile['id'], record.get('public_id') or record['id'])})
    candidates.sort(key=lambda c: (
        sum({'Category':4, 'Market':3, 'Channel':2, 'Image shape':1}[key] for key in c['matches']),
        -len(c['different']), -len(c['missing']), bool(c['roles']), c['captured_at'] or '', c['id'],
    ), reverse=True)
    selected, seen = [], set()
    for candidate in candidates:
        key = candidate.pop('source_key')
        if key not in seen:
            seen.add(key)
            selected.append(candidate)
        if len(selected) == 3:
            break
    return {'own_roles':own, 'matches':selected}


def comparison(companies):
    """Count distinct captured source records rather than repeated observations or ad versions."""
    result=[]
    for company,records in companies:
        by_source={}
        current=[r for r in records if r['market']==company['market']]
        for record in sorted(current,key=lambda r:bool((r.get('analysis') or {}).get('analysis')),reverse=True):
            by_source.setdefault((record['source_platform'],record['public_id']),record)
        signals=defaultdict(list); principles=defaultdict(list); platforms=defaultdict(int); calls=defaultdict(int); formats=defaultdict(int)
        for record in by_source.values():
            for platform in record['platforms']:
                platforms[platform]+=1
            if record.get('cta'):
                calls[' '.join(record['cta'].casefold().split())]+=1
            asset=record.get('asset') or {}
            shape = image_format(asset)
            if shape:
                formats[shape]+=1
            for signal in record.get('copy_signals',[]):
                signals[signal['name']].append({'record_id':record['id'],'excerpt':signal['excerpt'],'source_url':record['url']})
            model=((record.get('analysis') or {}).get('analysis') or {})
            seen=set()
            for area in (model.get('design_breakdown') or {}).get('areas',[]):
                for item in area.get('items',[]):
                    if item.get('status')!='observed' or item.get('reference_status')!='valid_references' or item.get('principle_status')!='valid_principles' or (item.get('verification') or {}).get('verdict')!='supported':
                        continue
                    for principle in item.get('principles',[]):
                        label=principle['name']
                        if label in seen:
                            continue
                        seen.add(label)
                        principles[label].append({'record_id':record['id'],'excerpt':item['observation'],'source_url':record['url']})
        def ordered(items):
            return [{'label':label,'count':len(refs),'evidence':refs} for label,refs in sorted(items.items(),key=lambda x:(-len(x[1]),x[0]))]
        result.append({'id':company['id'],'name':company['name'],'market':company['market'],'records':len(by_source),'captured_versions':len(current),'platforms':dict(platforms),
                       'analyzed':sum(bool((r.get('analysis') or {}).get('analysis')) for r in by_source.values()),
                       'copy_signals':ordered(signals),'design_principles':ordered(principles),'cta_counts':dict(calls),'image_formats':dict(formats)})
    common=[]
    markets=defaultdict(list)
    for row in result:
        if row['records']:
            markets[row['market']].append(row)
    for market, active in markets.items():
        if len(active)>1:
            for key in ('copy_signals','design_principles'):
                shared=set.intersection(*({x['label'] for x in r[key]} for r in active))
                common.extend({'label':label,'kind':key,'market':market,'brands':[r['name'] for r in active]} for label in sorted(shared))
    return {'brands':result,'shared':common,'notice':'Counts represent distinct reviewed public records in the collected sample. Distribution, longevity and creative choices do not establish business performance.'}
