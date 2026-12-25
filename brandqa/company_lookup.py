"""Public company discovery with source excerpts for user review."""
import os
import re
from urllib.parse import quote, unquote, urlsplit
import httpx

ENDPOINT = 'https://en.wikipedia.org/w/api.php'
HEADERS = {'User-Agent':'BrandQA/1.0 (local creative analysis prototype)', 'Accept':'application/json'}


def company_words(value):
    return ' '.join(re.findall(r'[^\W_]+', value.casefold()))


def web_company_results(name, client, key):
    response = client.post('https://api.tavily.com/search', headers={'Authorization': f'Bearer {key}'},
                           json={'query': f'"{name}" official company about us brand overview',
                                 'search_depth': 'basic', 'max_results': 8})
    response.raise_for_status()
    phrase = f' {company_words(name)} '
    compact_name = phrase.replace(' ', '')
    candidates = []
    for item in response.json().get('results', []):
        url = str(item.get('url') or '')
        try:
            address = urlsplit(url)
            host = address.hostname or ''
            if address.scheme != 'https' or not host or address.username or address.password or address.port not in (None, 443):
                continue
        except ValueError:
            continue
        if '..' in unquote(address.query):
            continue
        title = str(item.get('title') or '')[:200]
        if title.startswith('https://'):
            title = name
        content = str(item.get('content') or '')
        excerpts = [' '.join(re.sub(r'(?m)^#{1,6}\s+', '', chunk).split()) for chunk in content.split('[...]')]
        excerpt = max(excerpts, key=lambda chunk: (
            phrase in f' {company_words(chunk)} ',
            len(re.findall(r'\b(?:company|brand|founded|mission|headquartered|specializes)\b', chunk, re.I)),
        )).strip()[:700]
        matching_site = host.removeprefix('www.').split('.')[0].replace('-', '') == compact_name
        if not excerpt or (not matching_site and phrase not in f' {company_words(title)} '):
            continue
        about_or_home = address.path in ('', '/') or 'about' in address.path.casefold()
        candidates.append((matching_site, about_or_home, host.removeprefix('www.'),
                           {'title': title or name, 'url': url, 'excerpt': excerpt, 'publisher': host,
                            'website': f'https://{host}/' if matching_site else ''}))
    results = {}
    for _, _, host, result in sorted(candidates, key=lambda item: item[:2], reverse=True):
        results.setdefault(host, result)
    return list(results.values())[:5]


def search_companies(name, client=None):
    name = name.strip()
    if not 2 <= len(name) <= 120:
        raise ValueError('Enter a company name between 2 and 120 characters.')
    owned = client is None
    client = client or httpx.Client(timeout=12, follow_redirects=False)
    wiki_results = None
    try:
        try:
            r = client.get(ENDPOINT, params={'action':'query','list':'search','srsearch':name,
                           'srlimit':5,'format':'json','formatversion':2}, headers=HEADERS)
            r.raise_for_status()
            items = r.json().get('query',{}).get('search',[])
            wiki_results = [{'page_id':int(x['pageid']), 'title':str(x['title'])[:200],
                             'url':'https://en.wikipedia.org/wiki/' + quote(str(x['title']).replace(' ','_'), safe='()_,.-')}
                            for x in items if x.get('pageid') and x.get('title')]
        except (httpx.HTTPError, OSError, ValueError, TypeError):
            pass
        if wiki_results and any(company_words(hit['title']) == company_words(name) for hit in wiki_results):
            return wiki_results
        key = os.getenv('TAVILY_API_KEY', '').strip()
        if key:
            try:
                results = web_company_results(name, client, key)
                if results or wiki_results is None:
                    return results
            except (httpx.HTTPError, OSError, ValueError, TypeError):
                pass
        if wiki_results is not None:
            return wiki_results
        raise RuntimeError('Public lookup is unavailable. Enter the company details manually.')
    finally:
        if owned: client.close()


def company_summary(page_id, client=None):
    if not isinstance(page_id, int) or page_id < 1 or page_id > 2_147_483_647:
        raise ValueError('Invalid search result.')
    owned = client is None
    client = client or httpx.Client(timeout=12, follow_redirects=False)
    try:
        r = client.get(ENDPOINT, params={'action':'query','prop':'extracts|info','inprop':'url',
                       'exintro':1,'explaintext':1,'pageids':page_id,'format':'json','formatversion':2}, headers=HEADERS)
        r.raise_for_status()
        pages = r.json().get('query',{}).get('pages',[])
        if not pages or pages[0].get('missing'):
            raise ValueError('Page unavailable')
        page=pages[0]; title=str(page.get('title',''))[:200]
        # Show a short source excerpt for the user to inspect and edit, not a verified profile.
        words = str(page.get('extract','')).split()
        excerpt = ' '.join(words[:24])[:1000]
        if len(words) > 24:
            excerpt += '…'
        return {'page_id':page_id,'title':title,'excerpt':excerpt,
                'url':'https://en.wikipedia.org/wiki/'+quote(title.replace(' ','_'),safe='()_,.-')}
    except Exception as exc:
        raise RuntimeError('Could not retrieve this result. Enter the company details manually.') from exc
    finally:
        if owned: client.close()
