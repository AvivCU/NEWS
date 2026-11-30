"""Retrospective audit using independent dated archive; never seed or modify production state."""
import csv, datetime as dt, io, json
from pathlib import Path
from urllib.request import Request,urlopen
import food_registry_watch as f
ARCHIVES={
 "manufacturers":("21ecce07-1349-47d1-b162-da47e3240517","2026-11-09",4892),
 "importers":("9c3a51bb-39b9-4948-a6c5-5ad320091827","2026-09-21",3077),
}
def archive(src):
    uid,date,expected=ARCHIVES[src]
    url=f"https://www.over.org.il/api/append/{uid}/download.csv"
    req=Request(url,headers={"User-Agent":"NEWS-public-registry-audit/1.0","Accept":"text/csv"})
    with urlopen(req,timeout=40) as r: raw=r.read(20_000_001)
    if len(raw)>20_000_000:raise ValueError("archive too large")
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    rows=list(reader)
    required=f.SOURCES[src][2]-{"_id"}
    if not required<=set(reader.fieldnames or []):raise ValueError("archive schema differs")
    # Use only the exact initial dated snapshot, never later appended rows.
    rows=[r for r in rows if str(r.get("first_seen","")).startswith(date)]
    if len(rows)!=expected:raise ValueError("dated archive count mismatch: "+str(len(rows)))
    return rows,url
def main():
    result={}
    stamp=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    for src,(_,date,expected) in ARCHIVES.items():
        info={"archive_date":date,"archived_expected_count":expected,"comparison_at":stamp,"is_november_window":date.startswith("2026-11"),"historical_audit_only":True}
        try:
            rows,url=archive(src);old=f.canonical(src,rows);info.update(archive_count=len(rows),archive_corporate_count=len(old),archive_url=url)
        except Exception as exc:
            info.update(archive_status="failed",archive_error=str(exc)[:160]);old=None
        if old is not None:
            try:
                current=f.download(src);new=f.canonical(src,current)
                ev=f.candidates(src,old,new,stamp,{r["identity"] for r in old.values()})
                if src=="manufacturers":
                    # Old CKAN and new portal classify activities differently. Compare presence only; do not claim category/metadata changes across schemas.
                    ev=[e for e in ev if e["event_type"] in ("manufacturer_license_first_observed","additional_site_observed","possible_reissue","registration_not_observed")]
                    info["cross_schema_limit"]="Licence presence only; identity/address formatting and issuance date require verification"
                meaningful=f.coalesce([e for e in ev if e["priority"] in ("high","review")])
                meaningful.sort(key=lambda e:(e["priority"]!="high",e["event_type"],e["company_name"]))
                counts={}
                for e in ev:counts[e["event_type"]]=counts.get(e["event_type"],0)+1
                info.update(status="compared",current_count=len(current),current_corporate_count=len(new),event_counts=counts,review_count=len(meaningful),examples=meaningful[:20],warning="First observed between snapshots, not issuance date or verified business growth; no TASE, revenue or ownership verification.")
            except Exception as exc:info.update(status="comparison_failed",error=str(exc)[:160])
        result[src]=info
    f.atomic(Path("food_registry_backtest.json"),result)
    print(json.dumps(result,ensure_ascii=False))
if __name__=="__main__":main()
