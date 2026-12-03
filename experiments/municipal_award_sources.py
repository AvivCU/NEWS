"""Read-only public data quality pilot. Logs counts, not names or private data."""
import datetime as dt
import html
import hashlib
import json
import re
from collections import Counter
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
RESOURCE="0e41e810-b738-4219-a2c0-f0e13a3feeb7"
FIELDS={"_id","שם מכרז","מספר מכרז","תאריך אחרון להגשה","תאריך עדכון","זוכה במכרז"}
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
def get(offset,limit):
    u="https://data.gov.il/api/3/action/datastore_search?"+urlencode({"resource_id":RESOURCE,"offset":offset,"limit":limit,"sort":"_id asc"})
    with build_opener(NoRedirect()).open(Request(u,headers={"User-Agent":"PublicMunicipalDataQuality/1.0"}),timeout=20) as r:
        b=r.read(16_000_001)
        if len(b)>16_000_000:raise ValueError("size limit")
        x=json.loads(b)
    if x.get("success") is not True:raise ValueError("api failure")
    return x["result"]
def norm(s):
    return " ".join(html.unescape(str(s or "")).split())
def winner_state(s):
    s=norm(s)
    if s in {"","-","–","—","אין","טרם נקבע","טרם נבחר","לא נקבע","לא נבחר","ללא זוכה","בוטל","מבוטל"}:return "no_confirmed_winner"
    if re.search(r"טרם|לא נבחר|לא נקבע|ללא זוכה|בוטל|לא הוגשו|לא התקבלו",s):return "review"
    return "winner_field_populated"
def collect(fetch=get):
    rows=[];ids=set();expected=None
    for _ in range(10):
        result=fetch(len(rows),250)
        total=int(result["total"])
        if not FIELDS<={f["id"] for f in result["fields"]}:raise ValueError("schema")
        if expected is None:expected=total
        if total!=expected or not total:raise ValueError("unstable or empty source")
        part=result["records"]; keys={r["_id"] for r in part}
        if len(keys)!=len(part) or keys&ids or not part:raise ValueError("invalid pagination")
        rows.extend(part);ids.update(keys)
        if len(rows)==expected:break
        if len(rows)>expected:raise ValueError("count exceeded")
    if len(rows)!=expected or int(fetch(0,1)["total"])!=expected:raise ValueError("partial snapshot")
    return rows
def analyze(rows):
    numbers=Counter(norm(r["מספר מכרז"]) for r in rows)
    winners=Counter(winner_state(r["זוכה במכרז"]) for r in rows)
    current=[r for r in rows if str(r["תאריך אחרון להגשה"]).startswith("2026")]
    # CKAN row id is not assumed stable across dataset replacement.
    return {"rows":len(rows),"winner_field_states":dict(winners),"2026_deadline_rows":len(current),
      "2026_deadline_with_populated_winner_field":sum(winner_state(r["זוכה במכרז"])=="winner_field_populated" for r in current),
      "missing_tender_number":numbers.get("",0),"repeated_nonempty_number_groups":sum(n>1 for k,n in numbers.items() if k),
      "rows_in_repeated_number_groups":sum(n for k,n in numbers.items() if k and n>1),
      "latest_source_update_field":max((str(r["תאריך עדכון"]) for r in rows if re.match(r"20\d\d-\d\d-\d\d",str(r["תאריך עדכון"]))),default=None),
      "limitations":["Winner field is a candidate, not verified signed award","Deadline and update date are not award date","No stable business identity validated across snapshots","No production writes"]}
def snapshot(rows):
    # Deliberately exclude ambiguous identifiers; no source row id is a business key.
    counts=Counter(norm(r["מספר מכרז"]) for r in rows)
    return {norm(r["מספר מכרז"]):{"subject":norm(r["שם מכרז"]),"winner":norm(r["זוכה במכרז"])}
            for r in rows if norm(r["מספר מכרז"]) and counts[norm(r["מספר מכרז"])]==1}

def fingerprint(s):
    return hashlib.sha256(json.dumps(s,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def compare(old,new):
    if not new or len(new)<len(old)*.8:raise ValueError("incomplete snapshot")
    return {"changed":sum(k in old and old[k]!=v for k,v in new.items()),
            "new":len(set(new)-set(old)),"missing_for_review":len(set(old)-set(new))}

def benchmark():
    rows=collect(); a=snapshot(rows)
    if not a:raise ValueError("empty semantic scope")
    # Same endpoint, independent full transport read, not a replay of saved bytes.
    b=snapshot(collect()); live=compare(a,b)
    # Controlled mutation of a separate copy of a public row: not a real award.
    simulated={k:dict(v) for k,v in a.items()}
    k=next(iter(simulated));simulated[k]["winner"]="SYNTHETIC_TEST_ONLY"
    return {**analyze(rows),"unambiguous_snapshot_keys":len(a),
            "second_snapshot_keys":len(b),"live_second_read":live,
            "same_content_hash":fingerprint(a)==fingerprint(b),
            "reordered_hash_same":fingerprint(a)==fingerprint(dict(reversed(list(a.items())))),
            "controlled_same_url_mutation":compare(a,simulated),
            "future_source_update_rows":sum(str(r["תאריך עדכון"])[:10]>dt.date.today().isoformat() for r in rows
                 if re.match(r"20\d\d-\d\d-\d\d",str(r["תאריך עדכון"]))),
            "scope_note":"Two immediate reads test reproducibility, not a multi-day change or stable identity across releases."}
if __name__=="__main__":
    print(json.dumps(benchmark(),ensure_ascii=False,indent=2))

