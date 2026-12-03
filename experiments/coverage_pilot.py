"""Public-only coverage experiment. No credentials, company data or writes to CRM."""
import collections
import datetime as dt
import email.utils
import hashlib
import json
import re
import time
import urllib.error
import urllib.parse as up
import urllib.request as ur
import urllib.robotparser as rp
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from concurrent.futures import ThreadPoolExecutor

SOURCES = {
    "ynet": "https://www.ynet.co.il/Integration/StoryRss6.xml",
    "globes": "https://www.globes.co.il/webservice/rss/rssfeeder.asmx/FeederNode?iID=2",
    "news08": "https://www.news08.net/feed/",
    "pc": "https://www.pc.co.il/feed/",
    "davar": "https://www.davar1.co.il/feed/",
}
UA = "NewsCoverageResearch/1.0"
MAX_BYTES = 4_000_000
NOW = dt.datetime.now(dt.timezone.utc)

def canonical(url):
    p = up.urlsplit(url)
    q = [(k,v) for k,v in up.parse_qsl(p.query, keep_blank_values=True)
         if not k.lower().startswith("utm_") and k.lower() not in {"fbclid","gclid"}]
    return up.urlunsplit((p.scheme.lower(),p.netloc.lower(),p.path or "/",up.urlencode(q),""))

def day(value):
    try:
        d = dt.datetime.fromisoformat(value.replace("Z","+00:00"))
    except (ValueError, AttributeError):
        try: d = email.utils.parsedate_to_datetime(value)
        except (ValueError, TypeError): return None
    return d.date().isoformat() if d else None

def local(tag): return tag.rsplit("}",1)[-1]
def field(node, names):
    for e in node:
        if local(e.tag) in names:
            return (e.text or e.attrib.get("href","")).strip()
    return ""

def feed_entries(raw):
    root = ET.fromstring(raw)
    if local(root.tag) not in {"rss","feed","RDF"}:
        raise ValueError("not a feed")
    result = {}
    for n in root.iter():
        if local(n.tag) in {"item","entry"}:
            u = field(n, {"link"})
            if u.startswith("https://"):
                result[canonical(u)] = day(field(n,{"pubDate","published","date"}))
    return result

def sitemap_entries(raw):
    root = ET.fromstring(raw)
    kind = local(root.tag)
    if kind not in {"sitemapindex","urlset"}: raise ValueError("not a sitemap")
    rows = {}
    for n in root:
        u = field(n,{"loc"})
        if u.startswith("https://"):
            # News sitemap publication date is distinct from lastmod.
            pub = next((e.text for e in n.iter() if local(e.tag)=="publication_date"),None)
            rows[canonical(u)] = {"published":day(pub),"modified":day(field(n,{"lastmod"}))}
    return kind, rows

def host(url):
    return (up.urlsplit(url).hostname or "").lower().removeprefix("www.")

class SafeRedirect(ur.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Deny every redirect: avoid cross-origin access and robots bypass.
        return None

class Client:
    def __init__(self, base, budget=28):
        self.host = host(base)
        self.budget = budget
        self.calls = 0
        self.errors = collections.Counter()
        self.rules = {}
        self.opener = ur.build_opener(SafeRedirect())
    def allowed_url(self,u):
        p = up.urlsplit(u)
        return p.scheme=="https" and host(u)==self.host and not p.username and not p.password and p.port in (None,443)
    def request(self,u):
        if not self.allowed_url(u): raise ValueError("outside public source")
        if self.calls>=self.budget: raise ValueError("budget")
        self.calls+=1
        try:
            with self.opener.open(ur.Request(u,headers={"User-Agent":UA,"Accept-Encoding":"identity"}),timeout=8) as r:
                b=r.read(MAX_BYTES+1)
                if len(b)>MAX_BYTES: raise ValueError("response too large")
                return b
        except ur.HTTPError as e:
            raise ValueError("http_"+str(e.code)) from None
        except (ur.URLError,TimeoutError,OSError):
            raise ValueError("network") from None
    def robots(self,u):
        origin = up.urlsplit(u).scheme+"://"+up.urlsplit(u).netloc
        if origin not in self.rules:
            p=rp.RobotFileParser()
            try:
                raw=self.request(origin+"/robots.txt").decode("utf-8","replace")
                p.parse(raw.splitlines())
            except ValueError as e:
                if str(e)=="http_404": p.parse([])
                else: self.rules[origin]=(None,[]); return self.rules[origin]
            self.rules[origin]=(p,p.site_maps() or [])
        return self.rules[origin]
    def get(self,u):
        if not self.allowed_url(u): raise ValueError("outside public source")
        rules,_ = self.robots(u)
        if rules is None or not rules.can_fetch(UA,u): raise ValueError("robots denied or unavailable")
        delay = rules.crawl_delay(UA) or rules.crawl_delay("*") or 0
        rate = rules.request_rate(UA) or rules.request_rate("*")
        if rate and rate.requests: delay=max(delay,rate.seconds/rate.requests)
        if delay>3: raise ValueError("crawl delay exceeds experiment limit")
        time.sleep(max(.25,delay))
        return self.request(u)

class Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack=[]
        self.paragraphs=[]
        self.active=None
        self.structured=[]
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=="script" and attrs.get("type")=="application/ld+json": self.active=[]
        if tag not in {"area","base","br","col","embed","hr","img","input","link","meta","param","source","track","wbr"}:
            self.stack.append(tag)
        if tag=="p": self.paragraphs.append([("article" in self.stack or "main" in self.stack),[]])
    def handle_endtag(self,tag):
        if tag=="script" and self.active is not None:
            try:
                obj=json.loads("".join(self.active))
                queue=[obj]
                while queue:
                    v=queue.pop()
                    if isinstance(v,dict):
                        typ=v.get("@type",[])
                        if isinstance(typ,str): typ=[typ]
                        if any(t in {"Article","NewsArticle","ReportageNewsArticle","BlogPosting"} for t in typ) and isinstance(v.get("articleBody"),str):
                            self.structured.append(v["articleBody"])
                        queue.extend(v.values())
                    elif isinstance(v,list): queue.extend(v)
            except (ValueError,TypeError): pass
            self.active=None
        if tag in self.stack:
            while self.stack.pop()!=tag: pass
    def handle_data(self,s):
        if self.active is not None: self.active.append(s)
        if "p" in self.stack and self.paragraphs and not set(self.stack)&{"script","style","nav","footer","header","aside","form"}:
            self.paragraphs[-1][1].append(s)

def extract(raw):
    text=raw.decode("utf-8","replace")
    if "cf-chl-" in text.lower() or re.search(r'"isAccessibleForFree"\s*:\s*(?:false|"false")',text,re.I):
        return "", ""
    p=Text(); p.feed(text)
    norm=lambda s: " ".join(s.split())
    primary=norm(" ".join("".join(t) for inside,t in p.paragraphs if inside))
    # Conservative fallback: explicit articleBody only, not arbitrary page text.
    fallback=max((norm(t) for t in p.structured),key=len,default="")
    return primary, fallback if len(primary)<300 else primary

def usable(text):
    # A proxy, not independently verified editorial quality.
    return len(text)>=300 and len(re.findall(r"[\u0590-\u05ffA-Za-z]+",text))>=45

def health(entries, today):
    if not entries: return "empty_or_failed"
    dates=[d for d in entries.values() if d]
    if not dates: return "undated"
    age=(dt.date.fromisoformat(today)-dt.date.fromisoformat(max(dates))).days
    return "stale_suspect" if age>=3 else "recent"

def sample(urls, n):
    return sorted(urls,key=lambda u:hashlib.sha256(u.encode()).hexdigest())[:n]

def run_source(item):
    name, feed = item
    started=time.monotonic()
    client=Client(feed)
    report={"source":name,"errors":{}}
    def attempt(kind,fn,default):
        try: return fn()
        except (ValueError,ET.ParseError,UnicodeError) as e:
            # Error category only; never raw responses or URL query strings.
            client.errors[kind+":"+ (str(e) if isinstance(e,ValueError) and len(str(e))<60 else "parse")]+=1
            return default
    t=time.monotonic()
    base=attempt("feed",lambda:feed_entries(client.get(feed)),None)
    report["feed_ok"]=base is not None
    base=base or {}
    base={u:d for u,d in base.items() if client.allowed_url(u)}
    report.update(feed_urls=len(base),feed_health=health(base,NOW.date().isoformat()),baseline_requests=client.calls,baseline_seconds=round(time.monotonic()-t,2))
    before=client.calls
    _, maps=client.robots(feed)
    origin=up.urlsplit(feed).scheme+"://"+up.urlsplit(feed).netloc
    queue=list(dict.fromkeys([u for u in maps if client.allowed_url(u)]+[origin+"/sitemap.xml"]))
    seen=set(); supplemental={}
    while queue and len(seen)<5:
        u=queue.pop(0)
        if u in seen: continue
        seen.add(u)
        parsed=attempt("sitemap",lambda:sitemap_entries(client.get(u)),None)
        if parsed is None: continue
        kind, rows=parsed
        if kind=="sitemapindex":
            ordered=sorted(rows,key=lambda x:("news" in x.lower(), rows[x]["modified"] or ""),reverse=True)
            queue.extend(x for x in ordered[:3] if client.allowed_url(x) and x not in seen)
        else:
            supplemental.update({u:m for u,m in rows.items() if client.allowed_url(u)})
    cutoff=(NOW.date()-dt.timedelta(days=14)).isoformat()
    extra={u:m for u,m in supplemental.items() if u not in base}
    recent={u:m for u,m in extra.items() if m["published"] and cutoff<=m["published"]<=NOW.date().isoformat()}
    modified={u:m for u,m in extra.items() if m["modified"] and cutoff<=m["modified"]<=NOW.date().isoformat()}
    # Controlled omission from real observed feed; tests recovery, not a historical real outage.
    withheld=set(sample(base, min(5,len(base))))
    report.update(sitemap_attempts=len(seen),sitemap_urls=len(supplemental),extra_urls_unverified=len(extra),
                  extra_recent_news_publication_dates=len(recent),extra_recent_lastmod_only=len(set(modified)-set(recent)),
                  simulated_missing=len(withheld),simulated_recovered=len(withheld&set(supplemental)),
                  supplemental_requests=client.calls-before)
    # Same bytes, same sampled URLs for the two extraction methods.
    urls=sample(base,4)+sample(recent,4)+sample(set(modified)-set(recent),2)
    report.update(body_sample=len(urls),body_downloaded=0,baseline_usable=0,enhanced_usable=0,
                  extra_recent_body_usable=0,body_gain=0,body_regression=0)
    before=client.calls
    for u in urls:
        raw=attempt("body",lambda:client.get(u),None)
        if raw is None: continue
        report["body_downloaded"]+=1
        old,new=extract(raw)
        a,b=usable(old),usable(new)
        report["baseline_usable"]+=a
        report["enhanced_usable"]+=b
        report["body_gain"]+=bool(b and not a)
        report["body_regression"]+=bool(a and not b)
        report["extra_recent_body_usable"]+=bool(u in recent and b)
    report.update(body_requests=client.calls-before,total_requests=client.calls,
                  elapsed_seconds=round(time.monotonic()-started,2),errors=dict(client.errors))
    return report

def main():
    started=time.monotonic()
    with ThreadPoolExecutor(max_workers=5) as pool:
        rows=list(pool.map(run_source,SOURCES.items()))
    result={"mode":"live_public_pilot","as_of_utc":NOW.isoformat(),"wall_seconds":round(time.monotonic()-started,2),
            "sources":rows,"limitations":["Independent pilot, not production scanner A/B",
            "Sitemap URL counts are not verified news counts; lastmod is not publication",
            "Backfill is a simulated omission from live feeds, not an observed outage",
            "Body usability is a length/word proxy; no content or company information retained",
            "One snapshot cannot measure a frozen feed over several days"]}
    print(json.dumps(result,indent=2,ensure_ascii=True))
    with open("coverage-pilot-report.json","w",encoding="utf-8") as f: json.dump(result,f,indent=2)
    if not any(r["feed_ok"] or r["sitemap_urls"] for r in rows): raise SystemExit("No usable live source; pilot inconclusive")

if __name__=="__main__": main()
