import unittest
import fitz
from document_revision_pilot import fingerprint,comparison
class Test(unittest.TestCase):
    def test_metadata_and_text(self):
        with fitz.open() as d:
            p=d.new_page();p.insert_text((50,50),"example")
            a=fingerprint(d.tobytes());d.set_metadata({"title":"changed"})
            b=fingerprint(d.tobytes())
        self.assertFalse(comparison(a,b)["bytes_equal"])
        self.assertTrue(comparison(a,b)["text_equal"])
    def test_invalid(self):
        with self.assertRaises(ValueError):fingerprint(b"<html>error</html>")
    def test_no_text_no_semantic_claim(self):
        with fitz.open() as d:
            d.new_page();a=fingerprint(d.tobytes())
        self.assertIsNone(comparison(a,a)["text_equal"])
if __name__=="__main__":unittest.main()
