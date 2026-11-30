import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import food_registry_tase_screen as s

class TaseFoodTests(unittest.TestCase):
    def test_empty_never_calls_api(self):
        with tempfile.TemporaryDirectory() as d:
            a,b,c,e=[Path(d)/x for x in ("events","registry","private","status")]
            a.write_text('{"events":[]}')
            def fail(p):raise AssertionError("must not refresh")
            self.assertEqual(s.run(a,b,c,e,refresh=fail)["stage"],"skipped_no_events")
            self.assertFalse(c.exists())
    def test_missing_key_does_not_remove_events(self):
        with tempfile.TemporaryDirectory() as d:
            a,b,c,e=[Path(d)/x for x in ("events","registry","private","status")]
            original='{"events":[{"event_id":"a","company_name":"fixture"}]}'
            a.write_text(original)
            with patch.dict("os.environ",{"TASE_API_KEY":""}):
                report=s.run(a,b,c,e)
            self.assertEqual(report["stage"],"unavailable")
            self.assertEqual(a.read_text(),original)
            self.assertFalse(c.exists())
    def test_licensed_details_ephemeral(self):
        with tempfile.TemporaryDirectory() as d:
            a,b,c,e=[Path(d)/x for x in ("events","registry","private","status")]
            a.write_text('{"events":[{"event_id":"a","company_name":"fixture","hp":"123"}]}')
            decision={"action":"reject_public_equity","evidence":{"security_ids":["LICENSED"]}}
            with patch.dict("os.environ",{"TASE_API_KEY":"fixture"}),patch.object(s.guard,"check",return_value=decision):
                report=s.run(a,b,c,e,refresh=lambda p:0)
            self.assertEqual(report["screening_summary"],{"reject_public_equity":1})
            self.assertNotIn("LICENSED",e.read_text())
            self.assertIn("LICENSED",c.read_text())
            self.assertFalse(json.loads(c.read_text())["events"][0]["eligible_for_monday"])
if __name__=="__main__":unittest.main()
