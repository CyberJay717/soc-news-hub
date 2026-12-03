"""Feed parsing and trend grouping adapted from the accepted Phase 1.7 Community Edition.

No web server or application authentication is included in the public Pages build.
"""
import datetime as dt
import email.utils
import hashlib
import ipaddress
import os
import re
import socket
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from html import unescape
from urllib.parse import urlparse

MAX_BYTES = 2 * 1024 * 1024
MAX_SOURCES = 40
STALE_HOURS = 72
TREND_WINDOW_HOURS = 96
TOPICS = {
 'Phishing': r'phish|credential|business email compromise|\bbec\b|email security|qr code',
 'Malware': r'malware|ransomware|trojan|stealer|botnet|backdoor|loader|rat\b',
 'Vulnerabilities': r'\bcve[- ]|zero.day|vulnerab|patch|exploit|rce\b|critical flaw',
 'Threat actors': r'apt\d|threat actor|lazarus|scattered spider|nation.state|campaign',
 'SOC operations': r'\bsoc\b|detection|sigma|yara|siem|edr|threat hunt|incident response|security operations',
}
TREND_STOPWORDS = set("the a an and or but for with from into about after before over under amid of to in on at by is are was were be been being as has have had new says say how why what when where who this that these those it its their his her your our you they we not no will can may could should would more less than via using used use report reports reported cyber cybersecurity security researchers researcher hackers hacker hacking attack attacks threat threats latest breaking critical exploit exploited vulnerability vulnerabilities flaw flaws bug bugs warning warns users companies company firms firm microsoft google apple update updates patch patches data breach breaches discovered found ongoing rise rising emerges emergency widespread all another one two three first last".split())

def source_id(url):
 return hashlib.sha256(url.lower().encode('utf-8')).hexdigest()[:16]


def normalize_source(value):
 if not isinstance(value,dict): raise ValueError('Invalid source record')
 name=value.get('name','')
 kind=value.get('type','News')
 url=value.get('url','')
 if not isinstance(name,str) or not 1 <= len(name.strip()) <= 70 or any(ord(c)<32 for c in name):
  raise ValueError('Source name must contain 1–70 printable characters')
 if kind=='Reddit': kind='Community'  # legacy source records remain readable
 if kind not in ('News','Advisory','Community','Research'): raise ValueError('Type must be News, Advisory, Community, or Research')
 if not isinstance(url,str) or len(url)>1500 or url != url.strip(): raise ValueError('Invalid feed URL')
 parsed=urlparse(url)
 # HTTPS, public DNS, and standard port only. No embedded credentials / query fragments.
 try: port=parsed.port
 except ValueError: raise ValueError('Invalid feed port')
 if (parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password
     or parsed.fragment or port not in (None,443) or re.search(r'\s',url)):
  raise ValueError('Use a public HTTPS feed URL (port 443, no credentials or fragment)')
 if parsed.hostname.lower()=='localhost' or parsed.hostname.lower().endswith('.local'):
  raise ValueError('Private and local feed hosts are not allowed')
 try:
  addr=ipaddress.ip_address(parsed.hostname)
  if not addr.is_global: raise ValueError('Private and local feed hosts are not allowed')
 except ValueError as exc:
  if 'not allowed' in str(exc): raise
 return {'id':source_id(url), 'name':name.strip(), 'type':kind,'url':url}


def clean(s):
 s=re.sub(r'<[^>]*>', ' ', s or '')
 return re.sub(r'\s+',' ',unescape(s)).strip()[:600]


def tagtext(el,names):
 for name in names:
  child=el.find(name)
  if child is not None and child.text: return child.text.strip()
 return ''


def date_iso(s):
 if not s:return None
 try:
  d=email.utils.parsedate_to_datetime(s)
  if d:return d.astimezone(dt.timezone.utc).isoformat()
 except (ValueError,TypeError,IndexError): pass
 try:
  d=dt.datetime.fromisoformat(s.replace('Z','+00:00'))
  return (d.replace(tzinfo=dt.timezone.utc) if d.tzinfo is None else d).astimezone(dt.timezone.utc).isoformat()
 except ValueError:return None


def public_host(url):
 """Block SSRF to local/private address space, including redirects (DNS check)."""
 parsed=urlparse(url)
 if parsed.scheme!='https' or not parsed.hostname or parsed.username or parsed.password or parsed.port not in (None,443):
  raise ValueError('Feed redirected to a non-public HTTPS URL')
 host=parsed.hostname
 if host.lower()=='localhost' or host.lower().endswith(('.local','.internal')):
  raise ValueError('Local feed hosts are forbidden')
 addresses=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
 if not addresses or any(not ipaddress.ip_address(result[4][0]).is_global for result in addresses):
  raise ValueError('Feed resolves to a non-public address')


class CheckedRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,req,fp,code,msg,headers,newurl):
  public_host(newurl)
  return super().redirect_request(req,fp,code,msg,headers,newurl)


def fetch(src):
 try:
  public_host(src['url'])
  req=urllib.request.Request(src['url'],headers={
   'User-Agent':'SOC-News-Hub-Pages/1.0 (public open-source RSS aggregator)',
   'Accept':'application/rss+xml, application/atom+xml, application/xml, text/xml'})
  opener=urllib.request.build_opener(CheckedRedirect)
  with opener.open(req,timeout=12) as response:
   if int(response.headers.get('Content-Length','0'))>MAX_BYTES:raise ValueError('Feed too large')
   payload=response.read(MAX_BYTES+1)
   if len(payload)>MAX_BYTES:raise ValueError('Feed too large')
  root=ET.fromstring(payload)
  entries=root.findall('./channel/item') if root.tag.lower().endswith('rss') or root.find('./channel') is not None else root.findall('{http://www.w3.org/2005/Atom}entry')
  if not entries:entries=root.findall('.//item')
  items=[]
  for entry in entries[:35]:
   if entry.tag.endswith('entry'):
    ns='{http://www.w3.org/2005/Atom}'
    title=tagtext(entry,[ns+'title','title'])
    summary=tagtext(entry,[ns+'summary',ns+'content','summary'])
    when=tagtext(entry,[ns+'published',ns+'updated'])
    href=''
    for link in entry.findall(ns+'link')+entry.findall('link'):
     if link.attrib.get('rel','alternate')=='alternate' and link.attrib.get('href'):
      href=link.attrib['href'];break
   else:
    title=tagtext(entry,['title'])
    summary=tagtext(entry,['description','{http://purl.org/rss/1.0/modules/content/}encoded'])
    when=tagtext(entry,['pubDate','{http://purl.org/dc/elements/1.1/}date'])
    href=tagtext(entry,['link'])
   href=href.strip()
   parsed=urlparse(href)
   if parsed.scheme!='https' or not parsed.hostname:continue
   title=clean(title)[:240]
   if not title:continue
   text=(title+' '+clean(summary)).lower()
   topics=[k for k,p in TOPICS.items() if re.search(p,text,re.I)]
   items.append({'id':hashlib.sha256((src['name']+'|'+href).encode()).hexdigest()[:20],
    'title':title,'summary':clean(summary)[:270],'url':href,'source':src['name'],
    'source_id':src['id'],'type':src['type'],'date':date_iso(when),'topics':topics or ['General']})
  now=dt.datetime.now(dt.timezone.utc)
  dated=[dt.datetime.fromisoformat(x['date']) for x in items if x.get('date')]
  latest=max(dated).isoformat() if dated else None
  health=('empty' if not items else 'undated' if not dated else
          'quiet' if (now-max(dated)).total_seconds()>STALE_HOURS*3600 else 'healthy')
  return items,{'status':'ok','health':health,'count':len(items),'latest_article':latest,
                'entries_seen':min(len(entries),35),
                'rejected_entries':max(0,min(len(entries),35)-len(items))}
 except urllib.error.HTTPError as exc:
  if exc.code==429:
   retry=exc.headers.get('Retry-After','') if exc.headers else ''
   try: retry_seconds=max(0,int(retry))
   except (ValueError,TypeError):
    try:
     when=email.utils.parsedate_to_datetime(retry)
     retry_seconds=max(0,int((when-dt.datetime.now(dt.timezone.utc)).total_seconds()))
    except (ValueError,TypeError,OverflowError):retry_seconds=0
   return [],{'status':'rate_limited','health':'rate_limited','count':0,
              'error':'HTTP 429: Too Many Requests','retry_after_seconds':retry_seconds}
  return [],{'status':'error','health':'error','count':0,'error':f'HTTP {exc.code}: {exc.reason}'[:140]}
 except Exception as exc:
  return [],{'status':'error','health':'error','count':0,'error':str(exc)[:140]}


def headline_tokens(title):
 # Keep whole CVE numbers and long distinctive words. No external AI dependency.
 tokens=re.findall(r'cve[- ]\d{4}[- ]\d{4,}|[a-z0-9]{3,}', title.lower())
 return {re.sub(r'[- ]','',w) for w in tokens if w not in TREND_STOPWORDS}


def related_tokens(a,b):
 shared=a&b
 if not shared:return False
 if any(x.startswith('cve') and len(x)>9 for x in shared):return True
 if len(shared)<3:return False
 return len(shared)/len(a|b)>=.56


def coverage_trends(all_items, displayed_items):
 """Return independent-source coverage clusters; decorate display items in place.

 all_items includes independently fetched mentions even when the UI deduplicates
 identical outgoing links across sources. Older than 96 hours is not 'trending'.
 """
 now=dt.datetime.now(dt.timezone.utc)
 candidates=[];seen=set()
 for article in all_items:
  key=(article.get('source_id'),article.get('url','').split('?')[0].rstrip('/'))
  if key in seen:continue
  seen.add(key)
  try:posted=dt.datetime.fromisoformat(article['date'])
  except (ValueError,TypeError,KeyError):continue
  age=(now-posted).total_seconds()/3600
  if not -2 <= age <= TREND_WINDOW_HOURS:continue
  tokens=headline_tokens(article.get('title',''))
  if not tokens:continue
  candidates.append((article,tokens))
 # Group overlapping titles via union-find so the grouping is deterministic.
 parent=list(range(len(candidates)))
 def root(k):
  while parent[k]!=k:
   parent[k]=parent[parent[k]];k=parent[k]
  return k
 for i,(a,atokens) in enumerate(candidates):
  for j in range(i):
   b,btokens=candidates[j]
   if a['source_id']==b['source_id']:continue
   if related_tokens(atokens,btokens):
    pa,pb=root(i),root(j)
    if pa!=pb:parent[max(pa,pb)]=min(pa,pb)
 groups={}
 for index,(article,_) in enumerate(candidates):groups.setdefault(root(index),[]).append(article)
 trends=[];per_item={};per_url={}
 for group in groups.values():
  names=sorted(set(a['source'] for a in group))
  identifiers=set(a['source_id'] for a in group)
  if len(identifiers)<2:continue
  # Stable for the same underlying headline cluster while feeds refresh.
  trend_id=hashlib.sha256('|'.join(sorted(x['id'] for x in group)).encode()).hexdigest()[:16]
  lead=max(group,key=lambda a:a.get('date') or '')
  record={'id':trend_id,'title':lead['title'],'mentions':len(group),
          'source_count':len(identifiers),'sources':names,'latest':lead.get('date')}
  trends.append(record)
  for a in group:
   per_item[a['id']]=record
   per_url[a['url'].split('?')[0].rstrip('/')]=record
 trends.sort(key=lambda x:(-x['source_count'],-x['mentions'],x['latest'] or ''))
 for article in displayed_items:
  record=per_item.get(article['id']) or per_url.get(article['url'].split('?')[0].rstrip('/'))
  if record:
   article['trend_id']=record['id']
   article['trend_sources']=record['source_count']
   article['trend_mentions']=record['mentions']
  else:
   article.pop('trend_id',None);article.pop('trend_sources',None);article.pop('trend_mentions',None)
 return trends[:20]
