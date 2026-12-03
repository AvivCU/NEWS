"""Bounded live audit. Logs aggregates only; never connects to a business system."""
import csv
import io
import json
import tempfile
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlencode, urlsplit, urljoin
from urllib.request import Request, build_opener
from urllib.error import HTTPError, URLError
from public_http import Client, feed_entries, extract, usable, sample, SafeRedirect, UA
from health_policies import BodyQueue, public_manifest, verify_payload

NEWS={
    "zman":"https://www.zman.co.il/feed",
    "investing":"https://il.investing.com/rss/news.rss",
    "davar":"https://www.davar1.co.il/feed",
    "control_ynet":"https://www.ynet.co.il/Integration/StoryRss6.xml",
    "control_pc":"https://www.pc.co.il/feed/",
}
DATA={
    "contractors":("4eb61bd6-18cf-4e7c-9f9c-e166dfa0a2d8",{"MISPAR_YESHUT","SHEM_YESHUT","MISPAR_KABLAN","KOD_ANAF","TEUR_ANAF","KVUTZA","SIVUG","TARICH_SUG","HEKEF","KABLAN_MUKAR","SHEM_YISHUV","TAARICH_KABLAN"}),
    "environment":("e9ecedbd-8f93-437e-9a2f-4ff908daf210",{"Heter_Num","SugHeter","MifalName","Heter_Name","Start_Date","End_Date","Yishuv_Name","Machoz_Name"}),
}
MIRROR="https://www.over.org.il/api/v1/datasets/0dde8a32-552f-4f4f-bb68-686b1513914e/versions/latest"
HOSTS={"data.gov.il","www.over.org.il","over.org.il","pub-63c02556dabd4956af9500eb8fe7198c.r2.dev","free-justice.openapi.gov.il"}
OPENER=build_opener(SafeRedirect())

def official_get(url,cap=15_000_000):
    p=urlsplit(url)
    if p.scheme!="https" or p.hostname not in HOSTS or p.username or p.password or p.port not in (None,443):
        raise ValueError("host_not_allowed")
    try:
        with OPENER.open(Request(url,headers={"User-Agent":UA,"Accept-Encoding":"identity"}),timeout=20) as r:
            raw=r.read(cap+1)
            if len(raw)>cap: raise ValueError("size_cap")
            return raw
    except HTTPError as e: raise ValueError("http_"+str(e.code)) from None
    except (URLError,OSError,TimeoutError): raise ValueError("network") from None

def news_get(client,url):
    # A redirect is retried only for a conventional trailing-slash variant, with its own robots check.
    try: return client.get(url)
    except ValueError as e:
        p=urlsplit(url)
        if str(e) not in {"http_301","http_302","http_307","http_308"} or p.query: raise
        alternate=url.rstrip("/") if url.endswith("/") else url+"/"
        return client.get(alternate)

def body_outcome(raw):
    s=raw.decode("utf-8","replace")
    low=s.lower()
    if "cf-chl-" in low or "<title>just a moment" in low or "<title>access denied" in low:
        return False,False,"blocked"
    # Explicit subscriber-only schema: do not extract hidden full content.
    import re
    if re.search(r'"isAccessibleForFree"\s*:\s*(?:false|"false")',s,re.I):
        return False,False,"paywall"
    old,new=extract(raw)
    return usable(old),usable(new),"usable" if usable(new) else "unusable"

def news_probe(item):
    name,url=item
    c=Client(url,budget=24)
    report={"source":name,"feed_ok":False,"feed_urls":0,"sample":0,"downloaded":0,"old_usable":0,
            "new_usable":0,"recovered_after_reload":0,"deferred_initial":0,"errors":{}}
    def err(k): report["errors"][k]=report["errors"].get(k,0)+1
    try: entries=feed_entries(news_get(c,url)); report["feed_ok"]=True
    except Exception as e: entries={}; err("feed:"+str(e)[:60])
    urls=sample([u for u in entries if c.allowed_url(u)],8)
    report["feed_urls"]=len(entries)
    report["sample"]=len(urls)
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"queue.json"
        q=BodyQueue(path); now=int(time.time()); q.discover(urls,now)
        first=q.due(now,2)
        def process(q,u,second):
            try:
                raw=news_get(c,u); report["downloaded"]+=1
                old,new,outcome=body_outcome(raw)
                report["old_usable"]+=old; report["new_usable"]+=new
                if second and new: report["recovered_after_reload"]+=1
                if outcome!="usable": err("body:"+outcome)
            except Exception as e:
                e=str(e)[:60]; err("body:"+e)
                outcome="robots" if "robots" in e else "blocked" if e in {"http_403","http_401","http_429"} else "network"
            q.finish(u,outcome,now)
        for u in first: process(q,u,False)
        # Restart with no new feed. This demonstrates recovery of deferred *live* URLs,
        # not persistence across actual Actions jobs or an observed multi-day outage.
        q=BodyQueue(path)
        deferred=q.due(now,6)
        report["deferred_initial"]=len(deferred)
        for u in deferred: process(q,u,True)
        report["remaining_states"]={k:sum(r["state"]==k for r in q.rows.values()) for k in ("pending","done","access_review")}
    report["requests"]=c.calls
    return report

def regulatory_probe(item):
    name,(resource,required)=item
    report={"source":name,"rows":0,"total":None,"pages":0,"status":"failed","full_snapshot":False}
    ids=set(); keys=set(); missing=0; repeated=0
    # Live full pagination up to 30 pages, with an explicit incomplete result if capped.
    try:
        for _ in range(30):
            raw=official_get("https://data.gov.il/api/3/action/datastore_search?"+urlencode(
                {"resource_id":resource,"limit":5000,"offset":report["rows"],"sort":"_id asc"}))
            data=json.loads(raw)
            if data.get("success") is not True: raise ValueError("api_failure")
            result=data["result"]; rows=result["records"]; total=int(result["total"])
            if report["total"] is None: report["total"]=total
            if total!=report["total"]: raise ValueError("total_changed")
            fields={x["id"] for x in result["fields"]}
            if not required<=fields: raise ValueError("schema_changed")
            batch={r["_id"] for r in rows}
            if len(batch)!=len(rows) or batch&ids: raise ValueError("duplicate_row_id")
            if not rows: raise ValueError("empty_page")
            for r in rows:
                cols=("MISPAR_KABLAN","KOD_ANAF") if name=="contractors" else ("Heter_Num","SugHeter","MifalName","Start_Date")
                key=tuple(str(r.get(k) or "").strip() for k in cols)
                mandatory=key if name=="contractors" else key[:3]
                if not all(mandatory): missing+=1; continue
                if key in keys: repeated+=1
                keys.add(key)
            ids.update(batch); report["rows"]+=len(rows); report["pages"]+=1
            if report["rows"]>total: raise ValueError("count_exceeded")
            if report["rows"]==total:
                check=json.loads(official_get("https://data.gov.il/api/3/action/datastore_search?"+urlencode({"resource_id":resource,"limit":1})))
                if check.get("success") is not True or int(check["result"]["total"])!=total: raise ValueError("total_changed_after")
                report["full_snapshot"]=True; report["status"]="ok"; break
            time.sleep(.6)
        else: report["status"]="partial_page_cap"
    except Exception as e: report["error"]=str(e)[:80]
    report.update(missing_business_keys=missing,repeated_business_keys=repeated,unique_business_keys=len(keys))
    return report

def gazette_probe():
    report={"source":"gazette","status":"failed","rows":0,"pdf_verified":False}
    try:
        v=json.loads(official_get(MIRROR,2_000_000))
        res=next(r for r in v["resources"] if r.get("name")=="נתוני הסורק")
        raw=official_get(res["download_url"],10_000_000)
        reader=csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
        required={"Data.BookletNum","Data.PublishDate","Data.DocSummary.Description_text","attachment_url"}
        if not required<=set(reader.fieldnames or []): raise ValueError("schema_changed")
        rows=list(reader); report["rows"]=len(rows); report["expected"]=int(v["change_summary"]["total_rows"])
        report["version"]=v.get("version_number")
        if len(rows)!=report["expected"] or not rows: raise ValueError("count_mismatch")
        url=next(r["attachment_url"] for r in rows if r["attachment_url"] and urlsplit(r["attachment_url"]).hostname=="free-justice.openapi.gov.il")
        pdf=official_get(url,25_000_000)
        if not pdf.startswith(b"%PDF-"): raise ValueError("not_pdf")
        report["pdf_verified"]=True; report["status"]="index_and_one_pdf_ok"
    except Exception as e: report["error"]=str(e)[:80]
    return report

def main():
    start=time.monotonic()
    with ThreadPoolExecutor(max_workers=6) as pool:
        news=[pool.submit(news_probe,i) for i in NEWS.items()]
        regulatory=[pool.submit(regulatory_probe,i) for i in DATA.items()]
        regulatory.append(pool.submit(gazette_probe))
        out={"news":[f.result() for f in news],"regulatory":[f.result() for f in regulatory]}
    out["seconds"]=round(time.monotonic()-start,2)
    out["limitations"]=["No production A/B or Monday writes","Public HTTP restrictions respected; no workaround for access denial",
        "Queue restart within one job, not cross-job persistence","Regulatory count/schema and PDF bytes only, not event accuracy",
        "Usable text proxy, not editorial validation"]
    print(json.dumps(out,ensure_ascii=True,indent=2))
    Path("health-live-report.json").write_text(json.dumps(out,ensure_ascii=True,indent=2))

if __name__=="__main__": main()
