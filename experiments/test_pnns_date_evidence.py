import unittest
from pnns_date_evidence import pnns_date_evidence
URL="https://www.pnns.co.il/article"
def page(date="28/12/2026",extra=""):
    return f'<div class="post type-post hentry"><h1>Title</h1><p class="post-meta meta-main-img"><span class="post-date updated">{date}</span></p>{extra}</div><span class="post-date">29/12/2026</span>'.encode()
class TestDate(unittest.TestCase):
    def test_requires_feed_agreement(self):
        self.assertEqual(pnns_date_evidence(page(),URL,"2026-12-28")["confirmed_feed_date"],"2026-12-28")
        self.assertEqual(pnns_date_evidence(page(),URL,"2026-12-27")["status"],"conflict")
        self.assertIsNone(pnns_date_evidence(page(),URL)["confirmed_feed_date"])
    def test_invalid_and_other_publisher(self):
        self.assertEqual(pnns_date_evidence(page("31/02/2026"),URL)["status"],"abstain")
        self.assertEqual(pnns_date_evidence(page(),"https://other.example/article")["status"],"abstain")
    def test_ambiguous_date_abstains(self):
        extra='<p class="post-meta meta-main-img"><span class="post-date updated">27/12/2026</span></p>'
        self.assertEqual(pnns_date_evidence(page(extra=extra),URL)["status"],"abstain")
