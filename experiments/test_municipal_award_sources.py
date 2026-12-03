import unittest
from municipal_award_sources import collect, FIELDS, winner_state, snapshot, fingerprint, compare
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
    def test_same_url_mutation_and_reorder(self):
        a={"1":{"winner":""},"2":{"winner":"A"}}
        self.assertEqual(fingerprint(a),fingerprint(dict(reversed(list(a.items())))))
        self.assertEqual(compare(a,{"1":{"winner":"B"},"2":{"winner":"A"}})["changed"],1)
        with self.assertRaises(ValueError):compare(a,{})
    def test_ambiguous_identity(self):
        def r(n):return {"מספר מכרז":n,"שם מכרז":"example","זוכה במכרז":"example"}
        self.assertEqual(set(snapshot([r("1"),r("1"),r(""),r("2")])),{"2"})
if __name__=="__main__":unittest.main()

