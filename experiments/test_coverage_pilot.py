import unittest
from coverage_pilot import canonical, feed_entries, sitemap_entries, health, extract, usable, Client, sample

class CoverageTests(unittest.TestCase):
    def test_canonical(self):
        self.assertEqual(canonical("https://EXAMPLE.com/a?utm_source=x&id=2#x"),"https://example.com/a?id=2")
    def test_feed(self):
        raw=b"<rss><channel><item><link>https://example.com/a</link><pubDate>Sun, 29 Nov 2026 00:00:00 GMT</pubDate></item></channel></rss>"
        self.assertEqual(feed_entries(raw),{"https://example.com/a":"2026-11-29"})
    def test_non_feed(self):
        with self.assertRaises(ValueError): feed_entries(b"<html/>")
    def test_sitemap_dates(self):
        raw=b'<urlset xmlns:n="http://www.google.com/schemas/sitemap-news/0.9"><url><loc>https://example.com/a</loc><lastmod>2026-11-29</lastmod><n:news><n:publication_date>2026-11-25</n:publication_date></n:news></url><url><loc>https://example.com/b</loc><lastmod>2026-11-29</lastmod></url></urlset>'
        kind, rows=sitemap_entries(raw)
        self.assertEqual(kind,"urlset")
        self.assertEqual(rows["https://example.com/a"],{"published":"2026-11-25","modified":"2026-11-29"})
        self.assertIsNone(rows["https://example.com/b"]["published"])
    def test_health(self):
        self.assertEqual(health({"a":"2026-11-25"},"2026-11-29"),"stale_suspect")
        self.assertEqual(health({"a":None},"2026-11-29"),"undated")
        self.assertEqual(health({},"2026-11-29"),"empty_or_failed")
    def test_body_fallback(self):
        raw=('<html><script type="application/ld+json">{"@type":"NewsArticle","articleBody":"'+("real news words here "*40)+'"}</script><nav><p>'+("menu "*100)+'</p></nav></html>').encode()
        old,new=extract(raw)
        self.assertFalse(usable(old)); self.assertTrue(usable(new))
    def test_preserve_primary(self):
        old,new=extract(("<article><p>"+("a long sentence here "*40)+"</p></article>").encode())
        self.assertTrue(usable(old)); self.assertEqual(old,new)
    def test_host_safety(self):
        c=Client("https://www.example.com/feed")
        for url in ["http://example.com/a","https://example.com.evil.test","https://example.com@evil.test","https://user@example.com","https://example.com:8080/a"]:
            self.assertFalse(c.allowed_url(url))
        self.assertTrue(c.allowed_url("https://example.com/a"))
    def test_recovery_from_observed(self):
        withheld=set(sample(["a","b","c"],2))
        self.assertEqual(len(withheld & {"a","b","c","d"}),2)

if __name__=="__main__": unittest.main()
