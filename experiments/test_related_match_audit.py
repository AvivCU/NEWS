import unittest
from related_match_audit import audit_page
LONG="החברה הודיעה על הרחבת הפעילות והקמת מפעל חדש בישראל בשיתוף ספקים מקומיים. "*9
BODY=LONG+" EDITORIAL"
GRID=f'<div class="elementor-widget-posts"><div class="elementor-posts-container elementor-posts--skin-cards"><p>{LONG} RELATED</p></div></div>'
PAGE=f'<div class="elementor-location-single"><h1>כותרת</h1><div class="elementor-widget-theme-post-content"><p>{BODY}</p><p>{LONG}</p></div>{GRID}</div>'.encode()
URL="https://c1news.co.il/article"
def match(t,s,l,b):
    text=" ".join([t,s,l,b])
    return {x:"in" for x in ("EDITORIAL","RELATED","EXTERNAL","TITLE") if x in text}
class TestAudit(unittest.TestCase):
    def test_related_only_flag_and_other_disappearance(self):
        r=audit_page(PAGE,URL,"TITLE","",BODY+" "+LONG+" RELATED EXTERNAL","",match)
        self.assertEqual(r["status"],"compared")
        self.assertEqual(r["review_related_only_pairs"],1)
        self.assertEqual(r["other_disappeared_pairs"],1)
        self.assertEqual(r["editorial_pairs"],2)
        self.assertNotIn("RELATED",str(r))
    def test_lead_match_is_not_flagged(self):
        r=audit_page(PAGE,URL,"","",BODY+" "+LONG+" RELATED","RELATED",match)
        self.assertEqual(r["review_related_only_pairs"],0)
    def test_unknown_host_or_incomplete_baseline_abstains(self):
        self.assertEqual(audit_page(PAGE,"https://other.example/a","","",BODY+" "+LONG,"",match)["status"],"abstain")
        self.assertEqual(audit_page(PAGE,URL,"","","short","",match)["status"],"abstain")
if __name__=="__main__":unittest.main()
