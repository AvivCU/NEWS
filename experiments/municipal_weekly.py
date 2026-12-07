"""Public-only weekly municipal PDF pilot. No private inputs, CRM or production claims."""
import argparse
import datetime as dt
import json
import os
import tempfile
from collections import Counter,deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
from municipal_revision_access import Access,SEEDS,allowed,discover,reason
from municipal_live import SITES,parse,interactive_signals
from document_revision_pilot import fingerprint

ROOTS={**SEEDS,**{k:v[0] for k,v in SITES.items()}}
ROOTS["rehovot"]="https://www.rehovot.muni.il/54/"
CAP=48
PER_SITE=8
DAY=86400
RECHECK=28*DAY
TZ=ZoneInfo("Asia/Jerusalem")

def empty():
    return {"schema":1,"sites":{},"last_discovery":0,"last_processing":0}

def load(path):
    if not path.exists():return empty()
    data=json.loads(path.read_text(encoding="utf-8"))
    if data.get("schema")!=1 or not isinstance(data.get("sites"),dict):
        raise ValueError("unsupported state; refusing reset")
    return data

def save(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix=".state-")
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(data,f,ensure_ascii=False,sort_keys=True,separators=(",",":"))
            f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def site(data,name):
    return data["sites"].setdefault(name,{"docs":{},"routes":{},"last_root_success":0,
        "last_root_attempt":0,"root_error":"","signals":[],"last_service":0,"reserved_total":0,"last_batch_error":""})

def permitted(seed,url):
    try:return allowed(seed,url)
    except (ValueError,TypeError):return False

def register(s,seed,base,raw,now,is_root=False):
    pdf,nav=discover(raw,base,seed)
    _,dated,extra,_=parse(raw,base)
    for u in set(pdf)|set(dated):
        if not permitted(seed,u):continue
        r=s["docs"].setdefault(u,{"first_seen":now,"last_attempt":0,"last_success":0,"next_due":0,
             "status":"pending","sha":None,"revision_pending":None,"attempts":0,
             "new_on_later_root":bool(is_root and s["last_root_success"])})
        if dated.get(u):r["date_hint"]=dated[u]
    for u in set(nav)|set(extra):
        if u not in (seed,base) and permitted(seed,u):
            s["routes"].setdefault(u,{"first_seen":now,"last_success":0,"last_attempt":0,"error":""})
    s["signals"]=sorted(set(s["signals"])|interactive_signals(raw))

def access_error(msg):
    return msg.startswith("robots:") or any(x in msg for x in ("http_401","http_403","http_429","http_247")) or msg in ("ConnectTimeout","ConnectionError","ReadTimeout","SSLError")

def discover_site(name,s,now,client_factory=Access):
    seed=ROOTS[name]
    # An explicit access refusal is not retried against other paths in the same run.
    s["last_root_attempt"]=now;s["root_error"]=""
    c=client_factory(seed,True)
    try:
        raw,base=c.get(seed);register(s,seed,base,raw,now,is_root=True)
        s["last_root_success"]=now
    except Exception as e:
        s["root_error"]=reason(e);return {"site":name,"root_ok":False,"error":s["root_error"],"requests":c.calls}
    # One oldest unscanned route per run, no rediscovery needed after initial finding.
    candidates=sorted((u for u,r in s["routes"].items() if (not r["last_success"] or now-r["last_success"]>=7*DAY) and
                       (not r["last_attempt"] or now-r["last_attempt"]>=DAY)),
                      key=lambda u:(bool(s["routes"][u]["last_success"]),s["routes"][u]["last_attempt"],s["routes"][u]["first_seen"],u))
    for u in candidates[:1]:
        r=s["routes"][u];r["last_attempt"]=now
        try:
            raw,base=c.get(u);register(s,seed,base,raw,now);r["last_success"]=now;r["error"]=""
        except Exception as e:
            r["error"]=reason(e)
            if access_error(r["error"]):s["root_error"]="route:"+r["error"]
    return {"site":name,"root_ok":True,"error":s["root_error"],"requests":c.calls,"inventory":len(s["docs"])}

def week_start(now):
    local=dt.datetime.fromtimestamp(now,TZ)
    sunday=local.date()-dt.timedelta(days=(local.weekday()+1)%7)
    return dt.datetime.combine(sunday,dt.time(0),TZ)

def weekly_priority(r,now):
    start=week_start(now)
    # Dates from listing/URL are hints, not proven publication or decision dates.
    if r.get("revision_pending") or r.get("revision_review"):return True
    hint=r.get("date_hint")
    if hint:
        return start.date().isoformat()<=hint<=dt.datetime.fromtimestamp(now,TZ).date().isoformat()
    return bool(r.get("new_on_later_root") and r["first_seen"]>=start.timestamp())

def eligible(s,now):
    rows=sorted((u for u,r in s["docs"].items() if r["next_due"]<=now),
                key=lambda u:(bool(s["docs"][u]["last_success"]),s["docs"][u]["last_attempt"],
                              s["docs"][u]["first_seen"],u))
    urgent=deque(u for u in rows if weekly_priority(s["docs"][u],now))
    history=deque(u for u in rows if not weekly_priority(s["docs"][u],now))
    out=[]
    # Three current-week candidates, then one historical item. No item is discarded.
    while urgent or history:
        for _ in range(3):
            if urgent:out.append(urgent.popleft())
        if history:out.append(history.popleft())
    return out

def allocate(data,now,cap=CAP,per_site=PER_SITE):
    names=sorted(ROOTS,key=lambda n:(site(data,n)["last_service"],site(data,n).get("reserved_total",0),n))
    queues={n:deque(eligible(site(data,n),now)) for n in names
            if site(data,n)["last_root_attempt"]==now and site(data,n)["last_root_success"]==now and not site(data,n)["root_error"]}
    chosen={n:[] for n in queues}
    while cap:
        moved=False
        for n,q in queues.items():
            if cap and q and len(chosen[n])<per_site:
                chosen[n].append(q.popleft());cap-=1;moved=True
        if not moved:break
    return {n:u for n,u in chosen.items() if u}

def observe(r,f,now):
    old=r.get("sha")
    r["last_success"]=now;r["error"]="";r["next_due"]=now+RECHECK
    r["pages"]=f["pages"];r["text_present_all_sampled_pages"]=f["complete"]
    if old is None:
        r["sha"]=f["sha"];r["status"]="baseline"
    elif old==f["sha"]:
        r["revision_pending"]=None;r["status"]="unchanged"
    else:
        p=r.get("revision_pending")
        if p and p["sha"]==f["sha"] and now-p["observed_at"]>=21600:
            r["sha"]=f["sha"];r["revision_pending"]=None;r["revision_review"]=True;r["status"]="changed_review"
        else:
            if not p or p["sha"]!=f["sha"]:r["revision_pending"]={"sha":f["sha"],"observed_at":now}
            r["status"]="change_pending";r["next_due"]=now+21600
    # A byte fingerprint is not proof that all business information was extracted.
    r["extraction_review"]=not f["complete"]

def process_site(name,s,urls,now,client_factory=Access):
    c=client_factory(ROOTS[name],True);s["last_service"]=now;s["last_batch_error"]=""
    counts=Counter()
    for u in urls:
        r=s["docs"][u];r["last_attempt"]=now;r["attempts"]+=1
        counts["attempted"]+=1
        try:
            raw,_=c.get(u,"pdf",25000000);observe(r,fingerprint(raw),now);counts["success"]+=1
        except Exception as e:
            msg=reason(e);r["status"]="retry";r["error"]=msg;r["next_due"]=now+DAY
            counts["failed"]+=1
            if access_error(msg) or msg=="budget":
                s["last_batch_error"]=msg;break
    counts["deferred"]=len(urls)-counts["attempted"]
    return {"site":name,**counts,"requests":c.calls,"error":s["last_batch_error"]}

def readiness(data,now):
    reports=[]
    for n in ROOTS:
        s=site(data,n);docs=list(s["docs"].values())
        roots_fresh=bool(s["last_root_success"] and now-s["last_root_success"]<=DAY and not s["root_error"])
        missing=sum(not r["sha"] for r in docs)
        overdue=sum(r["next_due"]<=now for r in docs)
        errors=sum(bool(r.get("error")) for r in docs)
        reviews=sum(bool(r.get("revision_review") or r.get("revision_pending") or r.get("extraction_review")) for r in docs)
        weekly_due=sum(weekly_priority(r,now) and (not r["sha"] or r["next_due"]<=now or bool(r.get("error"))) for r in docs)
        weekly_review=sum(weekly_priority(r,now) and bool(r.get("revision_review") or r.get("revision_pending") or r.get("extraction_review")) for r in docs)
        routes=sum(not r["last_success"] for r in s["routes"].values())
        stale_routes=sum(bool(r["last_success"] and now-r["last_success"]>=7*DAY) for r in s["routes"].values())
        blockers=[]
        if not roots_fresh:blockers.append("listing_not_fresh_or_access_failed")
        if not docs:blockers.append("no_pdf_inventory")
        if missing:blockers.append("missing_baselines")
        if overdue:blockers.append("due_work")
        if errors:blockers.append("document_errors")
        if reviews:blockers.append("extraction_or_revision_review")
        if routes or stale_routes or s["signals"]:blockers.append("unresolved_navigation")
        reports.append({"site":n,"discovered":len(docs),"baseline":len(docs)-missing,"missing":missing,"due":overdue,
           "document_errors":errors,"review":reviews,"weekly_priority_due":weekly_due,"weekly_priority_review":weekly_review,"unvisited_routes":routes,"stale_routes":stale_routes,"signals":s["signals"],
           "last_root_success":s["last_root_success"],"root_error":s["root_error"],
           "blockers":blockers,"status":"observed_inventory_current" if not blockers else "incomplete"})
    return {"at":dt.datetime.fromtimestamp(now,TZ).isoformat(),"scope":"public PDF pilot only; coverage denominator and lead readiness not certified",
        "status":"observed_inventory_current" if all(not r["blockers"] for r in reports) else "incomplete",
        "sites":reports,"totals":{k:sum(r[k] for r in reports) for k in ("discovered","baseline","missing","due","document_errors","review","weekly_priority_due","weekly_priority_review","unvisited_routes","stale_routes")}}

def main():
    p=argparse.ArgumentParser();p.add_argument("--state",type=Path,required=True)
    p.add_argument("--phase",choices=("discover","reserve","process","report"),required=True)
    p.add_argument("--cap",type=int,default=CAP);args=p.parse_args()
    if not 1<=args.cap<=CAP:raise ValueError("invalid cap")
    data=load(args.state);now=int(dt.datetime.now(dt.timezone.utc).timestamp())
    if args.phase=="discover":
        for n in ROOTS:site(data,n)
        with ThreadPoolExecutor(max_workers=3) as ex:
            results=list(ex.map(lambda n:discover_site(n,site(data,n),now),ROOTS))
        data["last_discovery"]=now;save(args.state,data)
        print(json.dumps({"discovery":results},ensure_ascii=False))
    elif args.phase=="reserve":
        # Only use current-run discovery; prevent stale access checks from granting work.
        stamp=data["last_discovery"]
        if not stamp or now-stamp>1800:raise ValueError("fresh discovery required")
        # Limit repeated manual reruns to the same 48 daily document attempts.
        day=dt.datetime.fromtimestamp(now,TZ).date().isoformat()
        if data.get("attempt_day")!=day:data["attempt_day"]=day;data["attempts_today"]=0
        quota=min(args.cap,CAP-int(data.get("attempts_today",0)))
        # The workflow commits this reservation before the process phase.
        plan=allocate(data,stamp,max(0,quota))
        reserved=sum(map(len,plan.values()))
        data["attempts_today"]+=reserved
        for name,urls in plan.items():
            s=site(data,name);s["reserved_total"]=s.get("reserved_total",0)+len(urls)
        data["reservation"]={"plan":plan,"at":now,"day":day};save(args.state,data)
        print(json.dumps({"reserved":reserved,"daily_reserved":data["attempts_today"]}))
    elif args.phase=="process":
        reservation=data.pop("reservation",None)
        if not reservation or now-reservation["at"]>1800:raise ValueError("fresh reservation required")
        plan=reservation["plan"];reserved=sum(map(len,plan.values()))
        save(args.state,data)
        with ThreadPoolExecutor(max_workers=3) as ex:
            results=list(ex.map(lambda n:process_site(n,site(data,n),plan[n],now),plan))
        data["last_processing"]=now;save(args.state,data)
        print(json.dumps({"allocated":reserved,"processing":results},ensure_ascii=False))
    report=readiness(data,now);save(args.state.with_name("report.json"),report)
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=="__main__":main()
