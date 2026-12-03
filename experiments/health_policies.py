"""Clean-room policy prototypes. Public/synthetic data only, no production imports."""
import csv
import datetime as dt
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
from urllib.parse import urlsplit

def candidate_action(register_results, independently_foreign_subject=False):
    # A negative name lookup never proves nationality or the role of a named party.
    if independently_foreign_subject:
        return "review_foreign_subject"
    return "review" if register_results and all(x == [] for x in register_results) else "keep"

def plan_writes(rows, change_cap, fill_cap, *, complete, schema_valid):
    if min(change_cap, fill_cap)<0: raise ValueError("negative limit")
    if len({(r["board"],r["id"]) for r in rows})!=len(rows): raise ValueError("duplicate identity")
    changes=[r for r in rows if r["kind"] in {"change","reason_only"}]
    fills=[r for r in rows if r["kind"]=="fill"]
    totals={b:sum(r["board"]==b for r in rows) for b in {r["board"] for r in rows}}
    wiped={b for b,n in totals.items() if sum(r["board"]==b for r in fills)>max(40,.5*n)}
    allowed=[]
    if complete and schema_valid:
        if len(changes)<=change_cap:
            allowed.extend(changes)
        # Only confirmed empty, never previously written, authorized rows are passed as fills.
        safe=[r for r in fills if r["board"] not in wiped and r.get("verified_empty") is True]
        allowed.extend(sorted(safe,key=lambda r:(not r.get("new_lead",False),r["board"],str(r["id"])))[:fill_cap])
    return {"allowed":allowed,"change_cap_exceeded":len(changes)>change_cap,"wiped_boards":sorted(wiped),
            "deferred":len(changes)+len(fills)-len(allowed),"incomplete":not(complete and schema_valid)}

def atomic_json(path, obj):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf8") as f:
            json.dump(obj,f,ensure_ascii=False,sort_keys=True)
            f.flush(); os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

class BodyQueue:
    # State is stored only in a runner-local scratch directory in this pilot.
    def __init__(self,path):
        self.path=Path(path)
        self.rows=json.loads(self.path.read_text()) if self.path.exists() else {}
    def save(self): atomic_json(self.path,self.rows)
    def discover(self,urls,now):
        for u in urls:
            self.rows.setdefault(u,{"first":now,"due":now,"attempts":0,"state":"pending"})
        self.save()
    def due(self,now,limit):
        return sorted((u for u,r in self.rows.items() if r["state"]=="pending" and r["due"]<=now),
                      key=lambda u:(self.rows[u]["attempts"],self.rows[u]["first"],u))[:limit]
    def finish(self,u,outcome,now):
        r=self.rows[u]; r["attempts"]+=1
        if outcome=="usable": r["state"]="done"
        elif outcome in {"robots","blocked","paywall"}: r["state"]="access_review"
        else:
            r["due"]=now+min(86400*7,3600*2**min(r["attempts"],8))
        self.save()

# Example narrow contract for public event links, not a drop-in schema for existing production CSVs.
FIELDS=("source","event_type","published","url")
SOURCES={"official":"data.gov.il","publisher":"example.org"}
EVENT_TYPES={"notice","award"}
def utc(value):
    d=dt.datetime.fromisoformat(value)
    if d.tzinfo is None: raise ValueError("timezone required")
    return d.astimezone(dt.timezone.utc)

def public_manifest(name, raw, observed_at, now, *, retained=False, max_age_hours=24):
    if name!="public_events.csv": raise ValueError("unknown file")
    if not 0<max_age_hours<=168: raise ValueError("invalid freshness limit")
    age=(utc(now)-utc(observed_at)).total_seconds()
    if age<0: raise ValueError("future source observation")
    reader=csv.DictReader(io.StringIO(raw.decode("utf-8"),newline=""),strict=True)
    if tuple(reader.fieldnames or ())!=FIELDS: raise ValueError("unapproved columns")
    count=0
    for r in reader:
        if None in r or any(v is None for v in r.values()): raise ValueError("malformed row")
        p=urlsplit(r["url"])
        if (r["source"] not in SOURCES or p.scheme!="https" or p.hostname!=SOURCES[r["source"]]
            or p.username or p.password or p.port not in (None,443) or p.query or p.fragment
            or not p.path.startswith(("/dataset/","/notice/")) or not p.path.strip("/")):
            raise ValueError("unapproved public reference")
        if r["event_type"] not in EVENT_TYPES: raise ValueError("unapproved event type")
        date=dt.date.fromisoformat(r["published"])
        if date>utc(now).date(): raise ValueError("future publication")
        count+=1
    return {"file":name,"schema_version":1,"rows":count,"sha256":hashlib.sha256(raw).hexdigest(),
            "observed_at":observed_at,"manifest_generated_at":now,"retained":retained,
            "freshness":"stale" if age>max_age_hours*3600 else "fresh",
            "ready":age<=max_age_hours*3600 and not retained}

def verify_payload(raw,manifest):
    return hashlib.sha256(raw).hexdigest()==manifest["sha256"]
