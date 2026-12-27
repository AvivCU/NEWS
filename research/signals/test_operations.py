import tempfile,unittest,gzip
from unittest.mock import patch
from operations import sale_recent, clean, listed, inventory, fetch, sync, date, Path, party

class Operations(unittest.TestCase):
    cut=date(2026,12,27)

    def test_cut(self):
        for d in ('','2026-12-28','2026-11-27','bogus'):
            self.assertFalse(sale_recent(d,self.cut))
        for d in ('2026-12-27','2026-11-28'):
            self.assertTrue(sale_recent(d,self.cut))

    def test_boundaries(self):
        self.assertTrue(listed('אבן גיר',clean('מאבן גיר בע"מ')))
        self.assertFalse(listed('אבן גיר',clean('אבן גירים')))
        self.assertTrue(listed('ac group',clean('AC Groupבישראל')))
        self.assertFalse(listed('',clean('מניה')))

    def test_no_generic(self):
        self.assertFalse(party('שותפות מוגבלת'))
        self.assertFalse(party('חברה בע"מ'))

    def test_hosts(self):
        for url in ['http://mayafiles.tase.co.il/rpdf/1-2/P1.pdf','https://mayafiles.tase.co.il.evil.test/rpdf/1-2/P1.pdf']:
            with self.assertRaises(ValueError):fetch(url,Path('unused'))

    def test_price(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)/'PriceFull7290027600007-001-001-20261227-030000.gz'
            item='<Item><ItemCode>4006381333931</ItemCode><ItemPrice>8.10</ItemPrice></Item>'
            def put(body):
                f.write_bytes(gzip.compress(('<Root><ChainID>7290027600007</ChainID><StoreID>001</StoreID>'+body+'</Root>').encode()))
            put(item*2+item.replace('3931','3932'))
            self.assertEqual(len(inventory(f,self.cut)[1]),1)
            put(item+item.replace('8.10','9.10'))
            with self.assertRaises(ValueError):inventory(f,self.cut)

    def test_price_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            url='https://pricesprodpublic.blob.core.windows.net/pricefull/PriceFull7290027600007-001-001-20261227-030000.gz?a=1&amp;b=2'
            def mock(url_in,f):
                if f.suffix=='.html':f.write_text(''.join('<a href="'+url.replace('-001-001-',f'-001-{i:03d}-')+'">' for i in range(1,9)))
                else:
                    self.assertTrue(url_in.endswith('?a=1&b=2'))
                    f.touch()
            with patch('operations.fetch',side_effect=mock) as fn:
                sync(Path(tmp),{})
                sync(Path(tmp),{})
                self.assertEqual(fn.call_count,10)

    def test_generic_word(self):
        from operations import supplier_match
        self.assertFalse(supplier_match('נטו','רווח נטו והכנסות נטו מספקים'))
        self.assertTrue(supplier_match('נטו','רכישות מקבוצת נטו'))

    def test_mixed_script(self):
        self.assertTrue(listed('ab example', clean('AB Example\u202cבישראל')))

    def test_loose_pdf_spacing(self):
        from operations import listed_loose
        self.assertTrue(listed_loose('ניין מוצרי צריכה', 'נ י י ן מוצרי צריכה'))
