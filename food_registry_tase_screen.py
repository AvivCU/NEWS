"""Advisory screen for newly confirmed food registry events. No licensed data published."""
import argparse,json,os
from collections import Counter
from pathlib import Path
import food_registry_watch as food
import tase_registry as tase
import tase_company_guard as guard

def screen(events,registry):
    counts=Counter()
    details=[]
    for e in events:
        d=guard.check(e["company_name"],e.get("hp",""),"leads",registry=registry)
        action=d["action"]
        counts[action]+=1
        # A non-match never proves private ownership; review remains mandatory.
        details.append({"event_id":e["event_id"],"company_name":e["company_name"],"screening":d,"eligible_for_monday":False})
    return dict(counts),details

def run(events_path,registry,output,status,refresh=tase.refresh):
    if len({p.resolve() for p in (events_path,registry,output,status)})!=4:raise ValueError("paths must differ")
    events=json.loads(events_path.read_text(encoding="utf8"))["events"]
    report={"input_count":len(events),"published":False,"source_events_unchanged":True}
    if not events:
        report["stage"]="skipped_no_events"
    elif not os.environ.get("TASE_API_KEY"):
        report["stage"]="unavailable";report["reason"]="credential_missing"
    elif refresh(registry)!=0:
        report["stage"]="unavailable";report["reason"]="refresh_failed"
    else:
        counts,details=screen(events,registry)
        food.atomic(output,{"events":details})
        report.update(stage="analyzed",screening_summary=counts)
    food.atomic(status,report)
    return report

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--events",type=Path,default=Path("food_registry_events.json"))
    p.add_argument("--registry",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--status",type=Path,default=Path("food_registry_tase_status.json"))
    a=p.parse_args()
    try:report=run(a.events,a.registry,a.output,a.status)
    except Exception as exc:
        report={"stage":"unavailable","published":False,"source_events_unchanged":True,"reason":type(exc).__name__}
        food.atomic(a.status,report)
    print(json.dumps(report,ensure_ascii=False))
if __name__=="__main__":main()
