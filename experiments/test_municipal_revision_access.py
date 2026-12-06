import unittest
from unittest.mock import Mock
from municipal_revision_access import Access,redirect,allowed,discover
class Test(unittest.TestCase):
    def test_redirect(self):
        self.assertEqual(redirect("https://www.example.org/","https://www.example.org/a","https://example.org/b"),"https://example.org/b")
        for u in ("https://evil.org/x","http://example.org/x","https://user@example.org/x","https://example.org:81/x"):
            with self.assertRaises(ValueError):redirect("https://example.org/","https://example.org/a",u)
    def test_destination_robots(self):
        c=Access("https://www.example.org/",True)
        c.robot=Mock();c.once=Mock(side_effect=[(None,"https://example.org/a"),(b"data",None)])
        self.assertEqual(c.get("https://www.example.org/a")[0],b"data")
        self.assertEqual([x.args[0] for x in c.robot.call_args_list],["https://www.example.org/a","https://example.org/a"])
    def test_disallow(self):
        c=Access("https://example.org/",True)
        c.once=Mock(return_value=(b"User-agent: *\nDisallow: /private\n",None))
        with self.assertRaisesRegex(ValueError,"disallowed"):c.get("https://example.org/private")
        self.assertEqual(c.once.call_count,1)
    def test_discovery(self):
        pdf,nav=discover(b'<a href="/1.pdf">x</a><a href="https://evil.org/x.pdf">y</a>',"https://example.org/","https://example.org/")
        self.assertEqual(pdf,["https://example.org/1.pdf"])
if __name__=="__main__":unittest.main()
