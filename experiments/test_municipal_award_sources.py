import unittest
from municipal_award_sources import collect, FIELDS, winner_state
class Test(unittest.TestCase):
    def test_winner(self):
        self.assertEqual(winner_state("טרם נקבע"),"no_confirmed_winner")
        self.assertEqual(winner_state("חברה לדוגמה בע״מ"),"winner_field_populated")
        self.assertEqual(winner_state("המכרז בוטל לאחר בחינה"),"review")
    def test_pagination(self):
        data=[{"_id":i} for i in range(251)]
        def fetch(o,l):return {"total":251,"fields":[{"id":f} for f in FIELDS],"records":data[o:o+l]}
        self.assertEqual(len(collect(fetch)),251)
    def test_duplicate(self):
        def fetch(o,l):return {"total":2,"fields":[{"id":f} for f in FIELDS],"records":[{"_id":1}]}
        with self.assertRaises(ValueError):collect(fetch)
if __name__=="__main__":unittest.main()
