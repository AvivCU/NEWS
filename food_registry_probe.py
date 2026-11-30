"""Public endpoint discovery: log only metadata and JS route strings, never registry records."""
import json,re,concurrent.futures
from urllib.request import Request,urlopen
from urllib.parse import urljoin,urlparse
from urllib.error import HTTPError
HOST="https://data.gov.il"
RID="9c55a7dd-3b92-4141-811c-5e30cc74a8a4"
def fetch(url):
    req=Request(url,headers={"User-Agent":"NEWS food registry audit/2.0","Accept":"*/*"})
    with urlopen(req,timeout=15) as res:
        return res.status,res.headers.get("Content-Type",""),res.read(8_000_001)
def probe(url):
    try:
        status,typ,raw=fetch(url)
        info={"url":url,"status":status,"type":typ,"bytes":len(raw)}
        if "json" in typ:
            obj=json.loads(raw);r=obj.get("result",obj)
            if isinstance(r,dict):
                info["keys"]=list(r)[:30]
                if "resources" in r:info["resources"]=[{k:x.get(k) for k in ("id","url","format","name","last_modified","datastore_active")} for x in r["resources"]]
                if "url" in r:info["resource"]={k:r.get(k) for k in ("id","url","format","last_modified","datastore_active")}
                if "total" in r:info["total"]=r["total"]
                if "fields" in r:info["fields"]=[x.get("id") for x in r["fields"]]
                if "results" in r and isinstance(r["results"],list):info["results"]=[{k:x.get(k) for k in ("id","name","title","resources")} for x in r["results"][:3] if isinstance(x,dict)]
        if "html" in typ:
            s=raw.decode("utf8","replace")
            info["scripts"]=[urljoin(url,x) for x in re.findall(r'<script[^>]+src=["\']([^"\']+)',s)][:25]
            info["links"]=[urljoin(url,x) for x in re.findall(r'href=["\']([^"\']+)',s) if re.search("food|manufacturer|api|csv|download",x,re.I)][:30]
        print(json.dumps(info,ensure_ascii=False),flush=True)
        return info
    except Exception as e: print(json.dumps({"url":url,"error":str(e)}),flush=True);return {}
def main():
    urls=[HOST+"/api/3/action/package_show?id=fcs-manufacturer",HOST+"/api/3/action/resource_show?id="+RID,HOST+"/api/3/action/datastore_search?resource_id="+RID+"&limit=1",HOST+"/api/3/action/package_search?q=fcs-manufacturer",HOST+"/he/datasets/ministry-health/fcs-manufacturer/"+RID,HOST+"/docs", "https://registries.health.gov.il/","https://registries.health.gov.il/FoodManufacturers","https://registries.health.gov.il/FoodManufacturers/search"]
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex: results=list(ex.map(probe,urls))
    scripts=sorted({s for r in results for s in r.get("scripts",[]) if urlparse(s).hostname in ("registries.health.gov.il","data.gov.il")})[:25]
    def js(url):
        try:
            _,_,raw=fetch(url);s=raw.decode("utf8","replace")
            # only short public endpoint fragments, no arbitrary response body
            matches=set(re.findall(r'["\x27\x60]([^"\x27\x60\s]{1,160}(?:[Ff]ood|[Mm]anufactur|/api/|[Dd]atastore|[Ee]xport|[Dd]ownload|[Rr]egistries)[^"\x27\x60\s]{0,120})["\x27\x60]',s))
            matches={x for x in matches if re.search(r"api|food|manufacturer|datastore|csv|export|download",x,re.I) and not re.search(r"[<>{}]",x)}
            print(json.dumps({"script":url,"bytes":len(raw),"routes":sorted(matches)[:130]},ensure_ascii=False),flush=True)
        except Exception as e:print(json.dumps({"script":url,"error":str(e)}),flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:list(ex.map(js,scripts))
if __name__=="__main__":main()
