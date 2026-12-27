import unittest
from signals import signals,gtin,norm,valid,day

def e(s,d='2026-12-01',detail='',ref=None):
    return s,d,ref or s,detail,'','id',d

class Tests(unittest.TestCase):
    def test_join(self):
        for i,(a,b) in enumerate([
            (e('registry',detail='רישום שעבוד'),e('land')),
            (e('ownership'),e('exemption')),
            (e('merger',ref='merger:1'),e('maya_deal',detail='merger:1')),
            (e('allocation'),e('plant')),
            (e('product',detail='4006381333931'),e('price',detail='4006381333931')),
            (e('exemption'),e('order',detail='100')),
            (e('contractor'),e('site')),
            (e('plant'),e('plan')),
            (e('grant'),e('manufacturers')),
            (e('maya_supplier'),e('ownership')),
            (e('trademark'),e('product')),
            (e('management'),e('registry',detail='העברת מניות'))
        ],1):
            with self.subTest(i=i):
                self.assertIn(i,dict(signals([a,b])))
                self.assertNotIn(i,dict(signals([a,a])))
    def test_guards(self):
        for a,b in [(e('charge'),e('land','2025-02-01')),
            (e('merger',ref='merger:1'),e('maya_deal',detail='merger:2')),
            (e('management'),e('registry',detail='סילוק שעבוד')),
            (e('exemption'),e('order',detail='0')),
            (e('product',detail='4006381333931'),e('price',detail='4006381333932'))]:
            self.assertFalse(list(signals([a,b])))
        self.assertFalse(list(signals([e('public'),e('maya_supplier'),e('manufacturers')])))
        self.assertEqual(norm('דוגמה בע"מ'),norm('דוגמה בע~מ'))
        self.assertEqual(day('01/12/2026'),'2026-12-01')
        self.assertFalse(valid('000000000'))
        self.assertFalse(gtin('abc'))
if __name__=='__main__':unittest.main()
