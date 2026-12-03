import unittest
from municipal_live import date,parse,interactive_signals,coverage_status
class TestMunicipal(unittest.TestCase):
    def test_dates(self):
        for s in ("16-02-26","2026-02-16","16/02/2026","16.02.26"):
            self.assertEqual(date(s,True),"2026-02-16")
        self.assertIsNone(date("16-02-26",False))
        self.assertIsNone(date("30-02-26",True))
    def test_context(self):
        b,e,n,a=parse('<table><tr><td>ועדת התקשרויות</td><td>04.11.2026</td><td><a href="/file.pdf">מסמך</a></td></tr></table>',"https://example.org/protocols/")
        self.assertEqual(b,{"https://example.org/file.pdf":None})
        self.assertEqual(e,{"https://example.org/file.pdf":"2026-11-04"})
    def test_awards(self):
        raw='<table><tr><th>מספר מכרז</th><th>מהות המכרז</th><th>שם הזוכה</th></tr><tr><td>17/26</td><td>שירות</td><td>דוגמה</td></tr></table>'
        b,e,n,a=parse(raw,"https://example.org/protocols/")
        self.assertEqual(len(b),0);self.assertEqual(len(a),1)
    def test_navigation(self):
        b,e,n,a=parse('<a href="?year=2026">2026</a><a href="https://other.org/protocols/">מכרזים</a>',"https://example.org/protocols/")
        self.assertEqual(n,["https://example.org/protocols/?year=2026"])
    def test_mobile_rows(self):
        raw='<table><tr><td>מספר מכרז 17/26</td><td>מהות המכרז שירות</td><td>שם הזוכה דוגמה</td></tr></table>'
        self.assertEqual(len(parse(raw,"https://example.org/protocols/")[3]),1)
    def test_coverage_not_certified(self):
        self.assertEqual(coverage_status(0,{},0,set()),"access_unverified")
        self.assertEqual(coverage_status(1,{},1,set()),"partial")
        self.assertEqual(coverage_status(1,{},0,{"year_selector"}),"partial")
        self.assertEqual(coverage_status(1,{},0,set()),"inventory_observed_not_independently_verified")
    def test_interactive_controls(self):
        self.assertEqual(interactive_signals('<button aria-label="הבא">→</button><select><option>2025</option><option>2026</option></select>'),{"interactive_pagination","year_selector"})
        self.assertFalse(interactive_signals('<button disabled>הבא</button>'))
if __name__=="__main__":unittest.main()

