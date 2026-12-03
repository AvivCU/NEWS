import unittest
from municipal_live import date,parse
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
if __name__=="__main__":unittest.main()
