import tempfile
import unittest
from pathlib import Path
from health_policies import candidate_action, plan_writes, BodyQueue, public_manifest, verify_payload
from health_live import body_outcome

NOW="2026-11-29T12:00:00+00:00"
OLD="2026-11-26T12:00:00+00:00"
PUBLIC=b"source,event_type,published,url\nofficial,notice,2026-11-28,https://data.gov.il/dataset/example\n"

class Policies(unittest.TestCase):
    def test_english_vendor_negative_kept(self):
        self.assertEqual(candidate_action([[]]),"review")
    def test_registry_outage_kept(self):
        self.assertEqual(candidate_action([None]),"keep")
    def test_known_company_kept(self):
        self.assertEqual(candidate_action([["record"],[]]),"keep")
    def test_foreign_subject_needs_review(self):
        self.assertEqual(candidate_action([[]],True),"review_foreign_subject")
    def rows(self):
        return [{"board":"A","id":i,"kind":"change"} for i in range(26)]+[
            {"board":"B","id":99,"kind":"fill","new_lead":True,"verified_empty":True}]
    def test_change_overflow_fills_survive(self):
        result=plan_writes(self.rows(),25,60,complete=True,schema_valid=True)
        self.assertEqual([r["id"] for r in result["allowed"]],[99])
        self.assertTrue(result["change_cap_exceeded"])
    def test_partial_audit_stops_everything(self):
        for a,b in [(False,True),(True,False),(False,False)]:
            self.assertEqual(plan_writes(self.rows(),25,60,complete=a,schema_valid=b)["allowed"],[])
    def test_wiped_board_blocked(self):
        rows=[{"board":"B","id":i,"kind":"fill","verified_empty":True} for i in range(41)]
        self.assertEqual(plan_writes(rows,25,60,complete=True,schema_valid=True)["allowed"],[])
    def test_reason_budget_and_lead_priority(self):
        rows=[{"board":"A","id":i,"kind":"reason_only"} for i in range(26)]
        rows += [{"board":"A","id":99,"kind":"fill","verified_empty":True},
                 {"board":"Z","id":100,"kind":"fill","verified_empty":True,"new_lead":True}]
        self.assertEqual([r["id"] for r in plan_writes(rows,25,1,complete=True,schema_valid=True)["allowed"]],[100])
    def test_unverified_fill_blocked(self):
        self.assertFalse(plan_writes([{"board":"A","id":1,"kind":"fill"}],25,60,complete=True,schema_valid=True)["allowed"])
    def test_queue_reload_and_no_feed(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"queue.json"; q=BodyQueue(p)
            q.discover(["a","b","c"],100); self.assertEqual(q.due(100,1),["a"])
            q.finish("a","usable",100)
            q=BodyQueue(p); q.discover([],101)
            self.assertEqual(q.due(101,10),["b","c"])
            q.finish("b","network",101); q.finish("c","robots",101)
            q=BodyQueue(p); self.assertEqual(q.due(101,10),[])
            self.assertEqual(q.due(7301,10),["b"])
            self.assertEqual(q.rows["c"]["state"],"access_review")
    def test_public_manifest_hash_counts(self):
        m=public_manifest("public_events.csv",PUBLIC,NOW,NOW)
        self.assertTrue(m["ready"]); self.assertEqual(m["rows"],1)
        self.assertTrue(verify_payload(PUBLIC,m)); self.assertFalse(verify_payload(PUBLIC+b"x",m))
    def test_private_column_rejected(self):
        with self.assertRaises(ValueError):
            public_manifest("public_events.csv",PUBLIC.replace(b",url\n",b",url,on_board\n").replace(b"/example\n",b"/example,lead\n"),NOW,NOW)
    def test_wrong_file_rejected(self):
        with self.assertRaises(ValueError): public_manifest("internal.csv",PUBLIC,NOW,NOW)
    def test_free_text_and_query_rejected(self):
        for raw in [PUBLIC.replace(b"notice",b"internal note"), PUBLIC.replace(b"/example",b"/example?private=1")]:
            with self.assertRaises(ValueError): public_manifest("public_events.csv",raw,NOW,NOW)
    def test_stale_retained_not_ready(self):
        m=public_manifest("public_events.csv",PUBLIC,OLD,NOW,retained=True)
        self.assertEqual(m["observed_at"],OLD); self.assertEqual(m["freshness"],"stale"); self.assertFalse(m["ready"])
        self.assertFalse(public_manifest("public_events.csv",PUBLIC,NOW,NOW,retained=True)["ready"])
    def test_no_future_observation(self):
        with self.assertRaises(ValueError): public_manifest("public_events.csv",PUBLIC,NOW,OLD)
    def test_access_denials_not_extracted(self):
        for raw in [b'<title>Just a moment</title>cf-chl-',b'<script>{"isAccessibleForFree":false}</script>']:
            self.assertFalse(body_outcome(raw)[1])
    def test_same_bytes_body_improvement(self):
        raw=('<script type="application/ld+json">{"@type":"NewsArticle","articleBody":"'+("actual public article words "*40)+'"}</script>').encode()
        self.assertEqual(body_outcome(raw),(False,True,"usable"))

if __name__=="__main__": unittest.main()
