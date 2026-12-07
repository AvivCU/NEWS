import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import municipal_weekly as m

N=1765100000
def doc(now=N):
    return {"first_seen":now,"last_attempt":0,"last_success":0,"next_due":0,
            "status":"pending","sha":None,"revision_pending":None,"attempts":0}
def make(roots,num,now=N):
    d=m.empty()
    for name,root in roots.items():
        s=m.site(d,name);s["last_root_success"]=s["last_root_attempt"]=now
        s["docs"]={root+str(i)+".pdf":doc(now) for i in range(num)}
    return d

class Test(unittest.TestCase):
    def test_fair_48_across_26(self):
        roots={str(i):"https://city"+str(i)+".example/" for i in range(26)}
        with patch.object(m,"ROOTS",roots):
            d=make(roots,20);p=m.allocate(d,N)
            self.assertEqual(sum(map(len,p.values())),48)
            self.assertEqual(len(p),26)
            self.assertLessEqual(max(map(len,p.values())),2)
    def test_blocked_site_does_not_consume_quota(self):
        roots={"a":"https://a.example/","b":"https://b.example/"}
        with patch.object(m,"ROOTS",roots):
            d=make(roots,12);m.site(d,"a")["root_error"]="robots:http_403"
            p=m.allocate(d,N,8)
            self.assertEqual(list(p),["b"]);self.assertEqual(len(p["b"]),8)
            self.assertEqual(len(m.site(d,"a")["docs"]),12)
    def test_weekly_reload_and_friday_arrival(self):
        roots={"a":"https://a.example/","b":"https://b.example/"}
        with patch.object(m,"ROOTS",roots),tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"state.json";d=make(roots,5)
            for day in range(6):
                now=N+day*m.DAY
                for name in roots:
                    s=m.site(d,name);s["last_root_success"]=s["last_root_attempt"]=now
                if day==5:m.site(d,"a")["docs"]["https://a.example/friday.pdf"]=doc(now)
                plan=m.allocate(d,now,2)
                for name,urls in plan.items():
                    for u in urls:m.observe(m.site(d,name)["docs"][u],{"sha":"x","pages":1,"complete":True},now)
                m.save(path,d);d=m.load(path)
            self.assertEqual(m.readiness(d,N+5*m.DAY)["totals"]["baseline"],11)
            self.assertEqual(m.readiness(d,N+5*m.DAY)["status"],"observed_inventory_current")
            self.assertEqual(m.readiness(d,N+7*m.DAY)["status"],"incomplete")
    def test_revision_requires_confirmation(self):
        r=doc();m.observe(r,{"sha":"a","pages":1,"complete":True},N)
        m.observe(r,{"sha":"b","pages":1,"complete":True},N+1)
        self.assertEqual(r["sha"],"a")
        m.observe(r,{"sha":"b","pages":1,"complete":True},N+21601)
        self.assertEqual(r["sha"],"b");self.assertTrue(r["revision_review"])
    def test_unscanned_or_text_review_blocks(self):
        roots={"a":"https://a.example/"}
        with patch.object(m,"ROOTS",roots):
            d=make(roots,1);s=m.site(d,"a")
            self.assertEqual(m.readiness(d,N)["status"],"incomplete")
            r=next(iter(s["docs"].values()))
            m.observe(r,{"sha":"a","pages":2,"complete":False},N)
            self.assertEqual(m.readiness(d,N)["totals"]["review"],1)
            self.assertEqual(m.readiness(d,N)["status"],"incomplete")
    def test_inventory_preserved_when_listing_shrinks(self):
        s=m.site(m.empty(),"a")
        m.register(s,"https://a.example/","https://a.example/",b'<a href="/one.pdf">1</a>',N)
        m.register(s,"https://a.example/","https://a.example/",b'<a href="/two.pdf">2</a>',N+1)
        self.assertEqual(len(s["docs"]),2)
    def test_no_budget(self):
        roots={"a":"https://a.example/"}
        with patch.object(m,"ROOTS",roots):
            self.assertEqual(m.allocate(make(roots,2),N,0),{})
    def test_corrupt_state_not_reset(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"state.json";p.write_text('{"schema":2}')
            with self.assertRaises(ValueError):m.load(p)
    def test_recent_arrival_beats_historical_backlog(self):
        now=N+5*m.DAY
        roots={"a":"https://a.example/"}
        with patch.object(m,"ROOTS",roots):
            d=make(roots,50,now)
            s=m.site(d,"a")
            for r in s["docs"].values():r["date_hint"]="2024-01-01"
            s["docs"]["https://a.example/friday.pdf"]={**doc(now),"new_on_later_root":True}
            plan=m.allocate(d,now,4)
            self.assertEqual(plan["a"][0],"https://a.example/friday.pdf")
            self.assertEqual(len(plan["a"]),4)
            self.assertEqual(m.readiness(d,now)["totals"]["weekly_priority_due"],1)
    def test_access_failure_does_not_consume_all_selected(self):
        class Blocked:
            calls=0
            def __init__(self,*args):pass
            def get(self,*args):
                self.calls+=1
                raise ValueError("robots:http_403")
        roots={"a":"https://a.example/"}
        with patch.object(m,"ROOTS",roots):
            d=make(roots,8);s=m.site(d,"a")
            out=m.process_site("a",s,list(s["docs"]),N,Blocked)
            self.assertEqual(out["attempted"],1)
            self.assertEqual(out["deferred"],7)
            self.assertEqual(sum(r["attempts"] for r in s["docs"].values()),1)
            self.assertEqual(len(s["docs"]),8)
if __name__=="__main__":unittest.main()

