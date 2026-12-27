import unittest,json
from validate import status,refs,suffix
class Checks(unittest.TestCase):
    def test_old_plot_and_new_tender(self):
        keys=['new','legacy']
        q={'written':{'legacy':{'d':'2026-11-30'}}}
        self.assertEqual(status(q,keys,'2026-12-27'),('written','2026-11-30'))
        self.assertEqual(status(q,keys,'2026-10-01')[0],'unknown_date')
    def test_pending(self):
        self.assertEqual(status({'written':{},'pending_candidates':{'a':1}},['a'],'2026-12-27')[0],'pending_candidates')
    def test_lot(self):
        self.assertEqual(suffix('חברת בדיקה (2007) בע"מ'),suffix('חברת בדיקה בעמ'))
    def test_nested(self):
        x=json.dumps([json.dumps(['123','exemptions','none']),json.dumps(['777','office','1'])])
        self.assertEqual(list(refs(x)),[('123','exemptions')])
        self.assertFalse(list(refs('bad')))
if __name__=='__main__':unittest.main()
