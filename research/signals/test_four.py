import unittest
from pilot_checks import channels,supplier_role,approval
from four_trials import products,difference
class Four(unittest.TestCase):
    def test_gtin(self):
        self.assertEqual(list(products(['4006381333932'],[]))[0][1],'invalid')
    def test_dupes(self):
        r=dict(barcode='4006381333931',url='https://example.org/item',status='comparison',price='')
        self.assertEqual(len(list(products([r['barcode']]*2,[r,r]))),1)
    def test_retail(self):
        self.assertEqual(channels([{'status':'comparison'},{'status':'retailer'}]),'retailer')
        self.assertNotEqual(channels([{'status':'out_of_stock'}]),'retailer')
    def test_role(self):
        self.assertEqual(supplier_role({'role':'מפיץ ולא ספק'}),'distribution')
    def test_identity(self):
        self.assertFalse(approval('other',dict(company='example',hp='000000000',case='demo',url='')))
    def test_lag(self):
        self.assertEqual(difference('2026-12-05','2026-11-30'),5)
