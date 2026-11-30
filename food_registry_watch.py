"""Public-source food registry monitor. No Monday, private lists or natural-person identifiers."""
import argparse, datetime as dt, hashlib, json, os, re, tempfile, unicodedata, time
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

SOURCES = {
    "manufacturers": ("fcs-manufacturer", "9c55a7dd-3b92-4141-811c-5e30cc74a8a4", {"_id","license","title","ProductActivityFoodType","accountType","city","Addr","gmpstatuscode","expire_date"},3000),
    "importers": ("fcs-importers", "31c36cee-80e1-482e-9661-7539c4b27c1b", {"_id","Regnum","importer_name","Address","importer_type_name","naut_description","Trust_description","tz"},2000),
}
API="https://data.gov.il/api/3/action/"
PORTAL="https://registries.health.gov.il/api/FoodManufacturers/"
def clean(v): return " ".join(unicodedata.normalize("NFKC",str(v if v is not None else "")).replace("\u200e","").replace("\u200f","").split())
def norm(v): return re.sub(r"[^\w\s]","",clean(v).replace("ייצור","יצור")).casefold()
def key(v):
    s=re.sub(r"\.0+$","",clean(v))
    if not re.fullmatch(r"[0-9]+",s) or int(s)==0: raise ValueError("invalid registry identifier")
    return str(int(s))
def hp(v):
    s=clean(v)
    if not re.fullmatch(r"5[12][0-9]{7}",s): return ""
    return s if sum((int(c)*(1+i%2))//10+(int(c)*(1+i%2))%10 for i,c in enumerate(s))%10==0 else ""
def digest(v): return hashlib.sha256(json.dumps(v,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def source_url(src):
    if src=="manufacturers":return "https://registries.health.gov.il/FoodManufacturers"
    slug,rid,_,_=SOURCES[src];return f"https://data.gov.il/he/datasets/ministry-health/{slug}/{rid}"
def get(action,params):
    req=Request(API+action+"?"+urlencode(params),headers={"Accept":"application/json","User-Agent":"NEWS-food-registry-monitor/1.0"})
    for attempt in range(3):
        try:
            with urlopen(req,timeout=25) as res: raw=res.read(30_000_001)
            break
        except HTTPError as exc:
            if exc.code not in (429,500,502,503,504) or attempt==2: raise
            time.sleep(2*(attempt+1))
        except URLError:
            if attempt==2: raise
            time.sleep(2*(attempt+1))
    if len(raw)>30_000_000: raise ValueError("oversize response")
    obj=json.loads(raw)
    if obj.get("success") is not True or not isinstance(obj.get("result"),dict): raise ValueError("invalid API response")
    return obj["result"]
def portal_request(method,payload=None):
    req=Request(PORTAL+method,data=json.dumps(payload).encode() if payload is not None else None,
        headers={"Accept":"application/json","Content-Type":"application/json","User-Agent":"NEWS-food-registry-monitor/2.0","Origin":"https://registries.health.gov.il","Referer":"https://registries.health.gov.il/FoodManufacturers"})
    for attempt in range(3):
        try:
            with urlopen(req,timeout=45) as res: raw=res.read(35_000_001)
            break
        except HTTPError as exc:
            if exc.code not in (429,500,502,503,504) or attempt==2:raise
            time.sleep(2*(attempt+1))
        except URLError:
            if attempt==2:raise
            time.sleep(2*(attempt+1))
    if len(raw)>35_000_000:raise ValueError("oversize portal response")
    obj=json.loads(raw)
    if not isinstance(obj,dict) or obj.get("returnObject") is None:raise ValueError("invalid portal envelope")
    return obj["returnObject"]

def portal_labels(values,lookup=None):
    if values is None:return []
    if not isinstance(values,list):raise ValueError("portal activities/groups not list")
    result=[]
    for x in values:
        if isinstance(x,str): label=x
        elif isinstance(x,int):label=(lookup or {}).get(x,str(x))
        elif isinstance(x,dict):
            label=next((x[k] for k in ("value","name","description","productActivity","productActivityName","productGroup","productGroupName","activityName","groupName","productActivityDesc","productGroupDesc","productActivityFoodType","productGroupFoodType","productGroupDescription","productGroupDescHeb","productName") if isinstance(x.get(k),str) and x[k].strip()),None)
            if label is None and len(x)==1 and isinstance(next(iter(x.values())),str):
                label=next(iter(x.values()))
            if label is None and all(v is None or v=="" for v in x.values()):continue
            if label is None:
                ident=next((x[k] for k in ("key","id","code","productGroupCode","productActivityCode") if type(x.get(k))==int),None)
                if ident is None:raise ValueError("unknown nested portal schema: "+",".join(sorted(x.keys())))
                label=(lookup or {}).get(ident,str(ident))
        else:raise ValueError("unexpected activity value type")
        if clean(label):result.append(clean(label))
    return sorted(set(result))

def download_manufacturers(fetch=portal_request):
    payload={"isDescending":False,"maxResult":20,"pageNumber":0,"gmpPermit":2}
    sample=fetch("GetManufactors",payload)
    total=sample.get("totalRows")
    if type(total)!=int or not 3000<=total<=50000:raise ValueError("invalid portal total")
    full=fetch("GetManufactors",{**payload,"maxResult":total})
    rows=full.get("manufactors")
    if full.get("totalRows")!=total or full.get("pageNumber")!=0 or not isinstance(rows,list) or len(rows)!=total:raise ValueError("partial or unstable portal result")
    cities={x["key"]:x["value"] for x in fetch("GetCities")}
    groups={x["key"]:x["value"] for x in fetch("GetProductsGroups")}
    shapes={field:sorted({",".join(sorted(x.keys())) if isinstance(x,dict) else type(x).__name__ for r in rows for x in (r.get(field) or [])}) for field in ("productActivities","productGroups")}
    print(json.dumps({"portal_nested_schemas":shapes},ensure_ascii=False),flush=True)
    seen=set();result=[]
    for r in rows:
        required={"seq","manufacturerName","licenseNum","fullAddress","cityCode","gmpStatusCode","productActivities","productGroups"}
        if not required<=r.keys():raise ValueError("portal schema drift")
        seq=key(r["seq"])
        if seq in seen:raise ValueError("duplicate portal sequence")
        seen.add(seq)
        city=clean(r.get("city")) or clean(cities.get(r["cityCode"]))
        if norm(city) in ("none","null","999","לא ידוע"):city=""
        acts=portal_labels(r["productActivities"]);pg=portal_labels(r["productGroups"],groups)
        # Legacy archive lacks comparable group taxonomy. Keep groups separate.
        result.append({"_id":seq,"license":r["licenseNum"],"title":r["manufacturerName"],"Addr":r["fullAddress"],"city":city,"accountType":"","ProductActivityFoodType":";".join(acts),"product_groups":pg,"gmpstatuscode":r["gmpStatusCode"],"expire_date":"","portal":True})
    if fetch("GetManufactors",payload).get("totalRows")!=total:raise ValueError("portal total changed")
    return result

def download(src,fetch=get):
    if src=="manufacturers" and fetch is get:return download_manufacturers()
    _,rid,fields,minimum=SOURCES[src]
    params={"resource_id":rid,"limit":500,"sort":"_id asc","include_total":"true"}
    rows=[];seen=set();total=None
    while total is None or len(rows)<total:
        res=fetch("datastore_search",{**params,"offset":len(rows)})
        n=res.get("total");records=res.get("records");schema={f.get("id") for f in res.get("fields",[])}
        if type(n)!=int or not minimum<=n<=50000 or total not in (None,n): raise ValueError("invalid or changing total")
        total=n
        if not fields<=schema or not isinstance(records,list) or not records or len(records)>min(500,total-len(rows)): raise ValueError("schema/pagination failure")
        for row in records:
            if not fields<=row.keys(): raise ValueError("missing fields")
            k=key(row["_id"])
            if k in seen: raise ValueError("duplicate page key")
            seen.add(k);rows.append(row)
    if fetch("datastore_search",{**params,"limit":1,"offset":0}).get("total")!=total: raise ValueError("total changed")
    return rows
def activities(v): return sorted({norm(x) for x in re.split(r"[~;\n]+",str(v or "")) if norm(x)})
def canonical(src,rows):
    out={}
    for row in rows:
        if src=="manufacturers":
            k=key(row["license"]); name=clean(row["title"])
            # Restrict public state to explicit limited companies. No street addresses retained.
            if not re.search(r'בע[״"׳\x27]?מ(?:\s|$|\))',name): continue
            address=norm(row["Addr"]);city=clean(row["city"])
            v={"name":name,"identity":norm(name),"city":city,"site":digest([norm(city),address]) if address and city else "",
               "type":clean(row["accountType"]),"activity":activities(row["ProductActivityFoodType"]),"gmp":clean(row["gmpstatuscode"])}
            if row.get("portal"):v["product_groups"]=sorted({norm(x) for x in row["product_groups"] if norm(x)})
        else:
            k=key(row["Regnum"]);name=clean(row["importer_name"]);corp=hp(row["tz"])
            if not corp or not re.search(r'בע[״"׳\x27]?מ(?:\s|$|\))',name): continue
            v={"name":name,"identity":corp,"hp":corp,"type":clean(row["importer_type_name"]),"naut":clean(row["naut_description"]),"trust":clean(row["Trust_description"])}
        if not name or (k in out and out[k]!=v): raise ValueError("conflicting registry key")
        out[k]=v
    if not out: raise ValueError("no corporate records")
    return out
def candidates(src,old,new,stamp,known):
    events=[]
    def add(k,kind,priority,before,after,reason):
        obj=after or before
        e={"source":"moh_food_"+src,"source_url":source_url(src),"registry_id":k,"event_type":kind,"priority":priority,
           "company_name":obj["name"],"hp":obj.get("hp",""),"observed_at":stamp,"event_date":None,"reason":reason,
           "before":before,"after":after,"requires_review":True,"eligible_for_monday":False}
        e["event_id"]=digest([src,k,kind,before,after,stamp])[:32];events.append(e)
    for k,b in new.items():
        a=old.get(k)
        if a is None:
            related=[r for r in old.values() if r["identity"]==b["identity"]]
            if src=="manufacturers":
                same=any(b["site"] and b["site"]==r["site"] for r in related)
                # Conservatively require two cities and an unchanged surviving licence.
                surviving=any(i in new and new[i]["identity"]==r["identity"]==b["identity"] and r["site"] and new[i]["site"]==r["site"] and b["site"] and norm(r["city"])!=norm(b["city"]) for i,r in old.items())
                kind=norm(b["type"]+" "+" ".join(b["activity"]))
                if same: add(k,"possible_reissue","low",None,b,"Same licensed site; possible reissue")
                elif surviving and b["activity"] and not any(norm(r["city"])==norm(b["city"]) for r in related):
                    add(k,"additional_site_observed","high",None,b,"Additional licensed site in another city; verify actual expansion")
                else: add(k,"manufacturer_license_first_observed","low" if b["identity"] in known else "review",None,b,"First observed licence, issuance date unknown")
            else:
                add(k,"import_registration_first_observed","low" if related or b["identity"] in known else "review",None,b,"First observed registration, not evidence of active imports")
            continue
        if a["identity"]!=b["identity"]: add(k,"identity_changed","low",a,b,"Possible name/holder correction");continue
        if src=="manufacturers":
            aa,bb=set(a["activity"]),set(b["activity"])
            if aa and aa<bb: add(k,"licensed_activity_added","high",a,b,"Additional distinct licensed activity; verify materiality")
            elif aa and bb and aa!=bb: add(k,"licensed_activity_changed","review",a,b,"Possible wording or classification change")
            if "product_groups" in a and "product_groups" in b:
                ga,gb=set(a["product_groups"]),set(b["product_groups"])
                if ga and ga<gb:add(k,"licensed_product_group_added","high",a,b,"Additional product group in official licence; verify materiality")
                elif ga and gb and ga!=gb:add(k,"licensed_product_group_changed","review",a,b,"Product group classification changed")
            if a["gmp"]=="0" and b["gmp"]=="1": add(k,"gmp_status_changed","review",a,b,"GMP code changed, verify validity")
            if a["site"] and b["site"] and a["site"]!=b["site"]: add(k,"site_address_changed","low",a,b,"Address changed; not proof of expansion")
        else:
            if a["type"] and b["type"] and norm(a["type"])!=norm(b["type"]): add(k,"importer_type_changed","review",a,b,"Registration type changed")
            for f in ("naut","trust"):
                if norm(a[f])=="לא" and norm(b[f])=="כן": add(k,f+"_status_changed","review",a,b,"Regulatory status changed")
    for k,a in old.items():
        if k not in new: add(k,"registration_not_observed","low",a,None,"Record missing; not proof of closure")
    return events
def coalesce(events):
    """One review item per site and event family; retain every source licence."""
    grouped={}
    for e in events:
        obj=e.get("after") or e.get("before") or {}
        family=e["event_type"]
        if family in ("licensed_activity_added","licensed_product_group_added","licensed_activity_changed","licensed_product_group_changed"):
            family="licensed_scope_changed"
        # Unknown site: never collapse across different licences.
        site=obj.get("site") or (obj.get("identity") if e["source"]=="moh_food_importers" else e["registry_id"])
        k=(e["source"],obj.get("identity",e["company_name"]),site,family)
        if k not in grouped:
            grouped[k]={**e,"event_family":family,"registry_ids":[e["registry_id"]],"evidence":[{"registry_id":e["registry_id"],"event_type":e["event_type"],"before":e["before"],"after":e["after"]}]}
        else:
            g=grouped[k]
            if e["registry_id"] not in g["registry_ids"]:g["registry_ids"].append(e["registry_id"])
            g["evidence"].append({"registry_id":e["registry_id"],"event_type":e["event_type"],"before":e["before"],"after":e["after"]})
            if e["priority"]=="high":g["priority"]="high"
    result=list(grouped.values())
    for e in result:e["registry_ids"].sort()
    return result
def atomic(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf8",dir=path.parent,delete=False) as f:
        tmp=f.name;json.dump(obj,f,ensure_ascii=False,sort_keys=True,separators=(",",":"));f.flush();os.fsync(f.fileno())
    try: os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
def transition(src,previous,cur,raw_count,stamp):
    if previous and previous.get("version")!=1: raise ValueError("unknown state version")
    old=previous["records"] if previous else {}
    if previous and (raw_count<.85*previous["raw_count"] or len(cur)<.85*len(old)): raise ValueError("large count drop")
    known=set(previous.get("seen",[])) if previous else set()
    changes=candidates(src,old,cur,stamp,known) if previous else []
    if len(changes)>max(100,len(cur)*.08): raise ValueError("mass change quarantined")
    def valid(e):
        b=cur.get(e["registry_id"]);a=e["after"]
        if a is None:return b is None
        if b!=a:return False
        if e["event_type"]=="additional_site_observed":
            return any(k!=e["registry_id"] and r["identity"]==b["identity"] and r["site"] and norm(r["city"])!=norm(b["city"]) for k,r in cur.items())
        return True
    pending=[];confirmed=[];history=list(previous.get("events",[])) if previous else []
    for e in previous.get("pending",[]) if previous else []:
        if not valid(e):continue
        if dt.datetime.fromisoformat(stamp)-dt.datetime.fromisoformat(e["observed_at"])>=dt.timedelta(hours=18):
            confirmed.append({**e,"confirmed_observed_at":stamp})
        else:pending.append(e)
    pending.extend(changes)
    cutoff=dt.datetime.fromisoformat(stamp)-dt.timedelta(days=90)
    history=[e for e in history+confirmed if dt.datetime.fromisoformat(e["observed_at"])>=cutoff]
    return {"version":1,"raw_count":raw_count,"records":cur,"seen":sorted(known|{r["identity"] for r in cur.values()}),"pending":pending,"events":history,"checked_at":stamp},confirmed
def build_outbox(root,health,stamp):
    """Durable 30-day handoff for private consumers; never a direct Monday lead."""
    cutoff=dt.datetime.fromisoformat(stamp)-dt.timedelta(days=30)
    batches={};sources={}
    for src in SOURCES:
        path=root/(src+".json")
        meta={"status":health.get(src,{}).get("status","unknown"),"last_success_at":None}
        try:
            if path.exists():
                state=json.loads(path.read_text(encoding="utf8"))
                if state.get("version")!=1:raise ValueError("unknown outbox source state")
                meta["last_success_at"]=state["checked_at"]
                for e in state["events"]:
                    confirmed=e.get("confirmed_observed_at")
                    if not confirmed or e["priority"] not in ("high","review"):continue
                    if dt.datetime.fromisoformat(e["observed_at"])<cutoff:continue
                    # Group only within the same confirmed day; unrelated future changes stay distinct.
                    batches.setdefault((src,confirmed[:10]),[]).append(e)
        except (OSError,ValueError,KeyError,TypeError):
            meta["status"]="state_unreadable"
        sources[src]=meta
    items=[]
    for _,events in sorted(batches.items()):
        items.extend(coalesce(sorted(events,key=lambda e:(e["observed_at"],e["registry_id"],e["event_type"],e["event_id"]))))
    items.sort(key=lambda e:(e["observed_at"],e["event_id"]))
    return {"schema_version":1,"generated_at":stamp,"retention_days":30,"mode":"shadow_review_only","sources":sources,"events":items}

def main():
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,default=Path("state/food_registry"));p.add_argument("--probe",action="store_true");args=p.parse_args()
    stamp=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds");health={};failed=False;confirmed=[]
    for src in SOURCES:
        path=args.root/(src+".json")
        try:
            rows=download(src);cur=canonical(src,rows)
            old=json.loads(path.read_text(encoding="utf8")) if path.exists() else None
            if args.probe:health[src]={"status":"probe_ok","raw_count":len(rows),"corporate_count":len(cur)};continue
            new,events=transition(src,old,cur,len(rows),stamp);atomic(path,new);confirmed.extend(events)
            health[src]={"status":"baseline" if old is None else "ok","raw_count":len(rows),"corporate_count":len(cur),"pending":len(new["pending"]),"confirmed_new":len(events)}
        except Exception as exc:
            # Do not log raw response or private data.
            health[src]={"status":"failed","error_type":type(exc).__name__,"reason":str(exc)[:160] if isinstance(exc,ValueError) and not isinstance(exc,json.JSONDecodeError) else ("HTTP "+str(exc.code) if isinstance(exc,HTTPError) else "fetch/parse failed")};failed=True
    report={"checked_at":stamp,"sources":health,"shadow":True}
    atomic(Path("food_registry_health.json"),report)
    if not args.probe: atomic(Path("food_registry_events.json"),{"checked_at":stamp,"events":coalesce([e for e in confirmed if e["priority"] in ("high","review")])})
    if not args.probe:atomic(args.root/"outbox.json",build_outbox(args.root,health,stamp))
    print(json.dumps(report,ensure_ascii=False));return int(failed)
if __name__=="__main__":raise SystemExit(main())
