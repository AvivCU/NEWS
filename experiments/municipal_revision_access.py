"""Public-only diagnostic for PDF revision access; no private inventory or production writes."""
import json
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit,urljoin,unquote
from urllib.robotparser import RobotFileParser
import requests
from bs4 import BeautifulSoup
from document_revision_pilot import fingerprint

SEEDS={
 "afula":"https://www.afula.muni.il/he/protocols/",
 "akko":"https://www.akko.muni.il/",
 "beit_shemesh":"https://www.betshemesh.muni.il/protocols/",
 "bat_yam":"https://www.bat-yam.muni.il/he/protocols/",
 "lod":"https://www.lod.muni.il/he/protocols/",
 "ashdod":"https://www.ashdod.muni.il/he-il/אתר-העיר/פרוטוקולים/ועדת-מכרזי-השלושה/",
 "haifa":"https://www.haifa.muni.il/city-and-muni/city-council/committees/auctions/",
}
# Independently published official PDFs; not copied from private state.
PUBLIC_PDFS={
 "lod":["https://www.lod.muni.il/uploads/n/1726143877.1882.pdf"],
 "akko":["https://www.akko.muni.il/uploads/n/protocol_85.pdf"],
}
UA="MunicipalCoverageResearch/1.0"

def origin(url):
    p=urlsplit(url)
    if p.scheme!="https" or not p.hostname or p.username or p.password or p.port not in (None,443):
        raise ValueError("invalid_https_origin")
    return p.hostname.lower()
def allowed(seed,url):
    h=origin(seed).removeprefix("www.")
    return origin(url) in {h,"www."+h}
def redirect(seed,current,location):
    nxt=urljoin(current,location)
    if not allowed(seed,nxt):raise ValueError("redirect_outside_approved_site")
    return nxt
class Access:
    def __init__(self,seed,improved,session=None):
        self.seed=seed;self.improved=improved
        self.s=session or requests.Session();self.s.trust_env=False
        self.rules={};self.calls=0;self.redirects=Counter();self.last=0
        self.started=time.monotonic()
    def once(self,url,cap,stage):
        if not allowed(self.seed,url):raise ValueError("unapproved_site")
        if self.calls>=18 or time.monotonic()-self.started>60:raise ValueError("budget")
        time.sleep(max(0,.8-(time.monotonic()-self.last)))
        self.calls+=1;self.last=time.monotonic()
        with self.s.get(url,headers={"User-Agent":UA,"Accept-Encoding":"identity"},timeout=(5,8),allow_redirects=False,stream=True) as r:
            if r.status_code in (301,302,303,307,308) and r.headers.get("Location"):
                self.redirects[stage]+=1
                if not self.improved:raise ValueError(stage+":http_"+str(r.status_code))
                return None,redirect(self.seed,url,r.headers["Location"])
            if r.status_code==404 and stage=="robots" and self.improved:
                return b"",None
            if r.status_code!=200:raise ValueError(stage+":http_"+str(r.status_code))
            out=bytearray()
            for chunk in r.iter_content(65536):
                out.extend(chunk)
                if len(out)>cap:raise ValueError(stage+":size_limit")
                if time.monotonic()-self.started>60:raise ValueError("budget")
            return bytes(out),None
    def robot(self,url):
        host=origin(url)
        if host not in self.rules:
            u="https://"+host+"/robots.txt"
            for _ in range(4):
                raw,nxt=self.once(u,200000,"robots")
                if not nxt:break
                u=nxt
            else:raise ValueError("robots:redirect_limit")
            if b"<html" in raw[:1000].lower() or b"<!doctype" in raw[:1000].lower():
                raise ValueError("robots:non_text")
            p=RobotFileParser();p.parse(raw.decode("utf-8","replace").splitlines())
            # Preserve the conservative production rate-policy handling.
            if p.crawl_delay(UA) or p.crawl_delay("*") or p.request_rate(UA) or p.request_rate("*"):
                raise ValueError("robots:manual_rate_policy_required")
            self.rules[host]=p
        if not self.rules[host].can_fetch(UA,url):raise ValueError("robots:disallowed")
    def get(self,url,stage="listing",cap=5000000):
        for _ in range(4):
            self.robot(url)
            raw,nxt=self.once(url,cap,stage)
            if not nxt:return raw,url
            url=nxt
        raise ValueError(stage+":redirect_limit")

def discover(raw,base,seed):
    soup=BeautifulSoup(raw,"html.parser")
    pdf=[];nav=[]
    for a in soup.select("a[href]"):
        u=urljoin(base,a["href"]).split("#")[0]
        try:
            if not allowed(seed,u):continue
        except ValueError:continue
        if unquote(urlsplit(u).path).lower().endswith(".pdf"):
            if u not in pdf:pdf.append(u)
        elif any(x in a.get_text(" ",strip=True) for x in ("פרוטוקול","ועדת מכרזים","ועדת השלושה")) and u!=base and u not in nav:nav.append(u)
    return pdf,nav

def reason(e):
    return str(e)[:100] if isinstance(e,ValueError) else type(e).__name__
def probe(item):
    name,seed=item;start=time.monotonic()
    strict=Access(seed,False);new=Access(seed,True)
    result={"site":name,"strict_listing":"ok","improved_listing":"ok","discovered":0,"sample":0,"strict_pdf_ok":0,"improved_pdf_ok":0,"recovered":0,"scanned_or_partial":0,"errors":{}}
    def err(k,e):
        key=k+":"+reason(e);result["errors"][key]=result["errors"].get(key,0)+1
    try:strict.get(seed)
    except Exception as e:result["strict_listing"]=reason(e)
    docs=list(PUBLIC_PDFS.get(name,[]))
    try:
        raw,base=new.get(seed);pdf,nav=discover(raw,base,seed)
        if len(pdf)<3 and nav:
            raw,base=new.get(nav[0]);extra,_=discover(raw,base,seed);pdf+=extra
        docs=list(dict.fromkeys(docs+pdf));result["discovered"]=len(docs)
    except Exception as e:result["improved_listing"]=reason(e)
    for u in docs[:3]:
        result["sample"]+=1;old_ok=False
        try:
            raw,_=strict.get(u,"pdf",25000000);fingerprint(raw)
            result["strict_pdf_ok"]+=1;old_ok=True
        except Exception as e:err("strict_pdf",e)
        try:
            raw,_=new.get(u,"pdf",25000000);f=fingerprint(raw)
            result["improved_pdf_ok"]+=1
            result["recovered"]+=not old_ok
            result["scanned_or_partial"]+=not f["complete"]
        except Exception as e:err("improved_pdf",e)
    result.update(strict_calls=strict.calls,improved_calls=new.calls,strict_redirects=dict(strict.redirects),improved_redirects=dict(new.redirects),seconds=round(time.monotonic()-start,1))
    return result
if __name__=="__main__":
    with ThreadPoolExecutor(max_workers=4) as ex:rows=list(ex.map(probe,SEEDS.items()))
    print(json.dumps({"results":rows,"scope":"public independent samples, not private inventory; cloud is not local; no claims about full coverage"},indent=2))
