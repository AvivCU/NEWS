import unittest
from yield_replay import replay

def row(host,i,day,hit=None):
    return {"link":f"https://{host}/business/{i}","available_day":day,"published_day":day,"hit_known_day":hit}
class TestReplay(unittest.TestCase):
    def test_no_budget_increase_and_no_duplicate_reads(self):
        a=[row("a.test",i,"2026-12-20", "2026-12-20" if i%3==0 else None) for i in range(10)]
        b=[row("a.test",i,"2026-12-21") for i in range(10,20)]
        c=[row("b.test",i,"2026-12-22") for i in range(20,30)]
        for policy in ("chronological","fixed","adaptive"):
            r=replay(a+b+c+b,"2026-12-21",4,policy)
            self.assertEqual(r["totals"]["reads"],8)
            self.assertEqual(r["totals"]["old_reads"],1)
            self.assertEqual(r["unread"],12)
    def test_future_label_does_not_influence_selection(self):
        a=[row("z.test",i,"2026-12-20","2026-12-28") for i in range(20)]
        b=[row("a.test",i,"2026-12-20") for i in range(20)]
        test=[row("a.test",30,"2026-12-21","2026-12-22"),row("z.test",30,"2026-12-21")]
        original=replay(a+b+test,"2026-12-21",2,"adaptive")
        changed=[dict(x,hit_known_day=None) for x in a]
        comparison=replay(changed+b+test,"2026-12-21",2,"adaptive")
        self.assertEqual(original,comparison)
    def test_spare_goes_to_backlog(self):
        a=[row("a.test",i,"2026-12-21") for i in range(10)]
        b=[row("b.test",99,"2026-12-22")]
        r=replay(a+b,"2026-12-21",4,"adaptive")
        self.assertEqual(r["totals"]["old_reads"],3)
        self.assertEqual(r["unread"],3)
