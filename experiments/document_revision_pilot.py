"""Independent public PDF repeat-read benchmark. Aggregate metrics only, no persistence or production dependency."""
import csv
import hashlib
import io
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
import fitz
from municipal_http import Client
from municipal_live import SITES,parse
from health_live import MIRROR,official_get
NOGA="https://www.noga-iso.co.il/procurement-lobby/exemption-from-tender/"

def fingerprint(raw):
    if not raw.startswith(b"%PDF-"):raise ValueError("not_pdf")
    with fitz.open(stream=raw,filetype="pdf") as doc:
        if doc.is_repaired or doc.needs_pass or not 0<len(doc)<=500:raise ValueError("invalid_document")
        pages=[]
        for i in range(min(len(doc),120)):
            text=" ".join(doc[i].get_text(sort=True).split())
            pages.append(hashlib.sha256(text.encode()).hexdigest() if text else None)
        return {"bytes":len(raw),"sha":hashlib.sha256(raw).hexdigest(),"pages":len(doc),
                "text":pages,"complete":len(pages)==len(doc) and all(pages)}

def comparison(a,b):
    return {"bytes_equal":a["sha"]==b["sha"],"pages_before":a["pages"],"pages_after":b["pages"],
            "text_complete_both":bool(a["complete"] and b["complete"]),
            "text_equal":a["text"]==b["text"] if a["complete"] and b["complete"] else None}

def get_pair(get,url):
    first=fingerprint(get(url))
    time.sleep(1)
    second=fingerprint(get(url))
    return {**comparison(first,second),"first_bytes":first["bytes"],"second_bytes":second["bytes"],"downloads":2}

def gazette():
    v=json.loads(official_get(MIRROR,2_000_000))
    res=next(r for r in v["resources"] if r.get("name")=="נתוני הסורק")
    def index():
        raw=official_get(res["download_url"],10_000_000)
        rows=list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
        if not rows or len(rows)!=int(v["change_summary"]["total_rows"]):raise ValueError("index_count")
        return rows
    rows=index(); second=index()
    key=lambda rs:sorted(json.dumps(r,ensure_ascii=False,sort_keys=True) for r in rs)
    urls=[r["attachment_url"] for r in rows if urlsplit(r["attachment_url"]).hostname=="free-justice.openapi.gov.il"]
    report={"index_rows":len(rows),"same_index_content":key(rows)==key(second)}
    try:report.update(get_pair(lambda u:official_get(u,25_000_000),urls[0]))
    except Exception as e:report["pdf_error"]=type(e).__name__+":"+str(e)[:80]
    return report

def noga():
    c=Client(NOGA,budget=10)
    raw=c.get(NOGA)
    m=re.search(r"purchaseFilesList\s*=\s*(\[.*?\])\s*;?\s*\n",raw.decode("utf8","replace"),re.S)
    if not m:raise ValueError("list_not_found")
    items=json.loads(m[1])
    urls=[f["url"] for item in sorted(items,key=lambda x:str(x.get("date","")),reverse=True)
          for f in item.get("files",[]) if f.get("url","").lower().split("?")[0].endswith(".pdf") and c.allowed_url(f["url"])]
    if not urls:raise ValueError("no_eligible_pdf")
    return {"list_items":len(items),**get_pair(c.get,urls[0]),"requests":c.calls}

def haifa():
    url=SITES["haifa"][0];c=Client(url,budget=10)
    _,rows,_,_=parse(c.get(url),url)
    urls=sorted((u for u,d in rows.items() if d and c.allowed_url(u)),key=lambda u:rows[u],reverse=True)
    if not urls:raise ValueError("no_eligible_pdf")
    return {"listed_pdf_links":len(rows),**get_pair(c.get,urls[0]),"requests":c.calls}

def probe(item):
    name,fn=item
    try:
        r=fn();return {"source":name,"status":"partial" if "pdf_error" in r else "observed",**r}
    except Exception as e:return {"source":name,"status":"unverified","reason":type(e).__name__+":"+str(e)[:100]}

if __name__=="__main__":
    with ThreadPoolExecutor(max_workers=3) as ex: rows=list(ex.map(probe,[("gazette",gazette),("noga",noga),("haifa",haifa)]))
    print(json.dumps({"results":rows,"limitations":["Two immediate reads, not evidence of multi-day change","One sample PDF per source, no completeness or decision extraction claim","Access refusals not bypassed; no private files or writes"]},indent=2))
