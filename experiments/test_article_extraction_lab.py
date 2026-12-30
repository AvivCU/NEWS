import unittest
import json
from unittest.mock import patch
from article_extraction_lab import article_candidate,compare,run,sample_urls,FeedRedirectClient,scope_diagnostics,homepage_entries,corroborated_visible,publication_evidence
LONG="החברה הודיעה על הרחבת הפעילות והקמת מפעל חדש בישראל בשיתוף ספקים מקומיים. "*9
EXTRA="הנהלת החברה פרסמה את פרטי ההשקעה ותוכנית הגדלת כושר הייצור. "*8
def page(inner): return ("<html><body>"+inner+"</body></html>").encode()
class TestExtraction(unittest.TestCase):
    def test_scoped_visible_blocks(self):
        raw=page(f'<article><div itemprop="articleBody"><p>{LONG}</p><ul><li>{EXTRA}</li></ul><div class="related"><p>WRONG COMPANY</p></div><p hidden>HIDDEN</p></div></article>')
        text,kind,blocks=article_candidate(raw)
        self.assertEqual(kind,"itemprop"); self.assertGreaterEqual(blocks,2)
        self.assertIn("כושר הייצור",text); self.assertNotIn("WRONG",text); self.assertNotIn("HIDDEN",text)
    def test_no_whole_page_fallback(self):
        self.assertEqual(article_candidate(page(f"<main><p>{LONG}</p><p>{EXTRA}</p></main>"))[0],"")
    def test_restricted(self):
        raw=page(f'<script type="application/ld+json">{{"isAccessibleForFree":false}}</script><article><p>{LONG}</p><p>{EXTRA}</p></article>')
        self.assertEqual(compare(raw)["status"],"restricted")
    def test_visible_paywall_marker(self):
        raw=page(f'<article><div class="paywall"><p>{LONG}</p></div><p>{EXTRA}</p></article>')
        self.assertEqual(compare(raw)["status"],"restricted")
    def test_ambiguous_articles(self):
        raw=page(f"<article><p>{LONG}</p><p>{EXTRA}</p></article><article><p>{'unrelated text different '*40}</p><p>{'more foreign material '*40}</p></article>")
        self.assertEqual(article_candidate(raw)[1],"ambiguous_scope")
    def test_blocks_do_not_duplicate_nested(self):
        raw=page(f"<article><p>{LONG}</p><blockquote><p>{EXTRA}</p></blockquote></article>")
        text,_,blocks=article_candidate(raw)
        self.assertEqual(blocks,2)
        self.assertEqual(text.count("כושר הייצור"),8)
    def test_candidate_not_automatically_promoted(self):
        a=compare(page(f'<div class="article-body"><p>{LONG}</p><p>{EXTRA}</p></div>'),lambda raw,url:"")
        self.assertTrue(a["candidate_usable"]); self.assertFalse(a["baseline_usable"])
    def test_refusal_stops(self):
        fake=type("Fake",(),{})(); fake.calls=0
        fake.allowed_url=lambda u:True
        def get(u):
            fake.calls+=1
            if fake.calls==1:return b'<urlset><url><loc>https://www.calcalist.co.il/a</loc></url><url><loc>https://www.calcalist.co.il/b</loc></url></urlset>'
            raise ValueError("http_403")
        fake.get=get; fake.feed=get
        with patch("article_extraction_lab.FeedRedirectClient",return_value=fake), patch("article_extraction_lab.time.sleep"):
            r=run("calcalist",20)
        self.assertEqual(r["request_count"],2); self.assertEqual(r["sampled"],1)
        self.assertEqual(r["statuses"],{"http_403":1})
    def test_visible_subtitle_only_before_scoped_body(self):
        lead="תיאור מקורי של התוכנית העסקית החדשה אשר התחילה לאחרונה בענף הבנייה בישראל"
        raw=page(f'<article><h1>כותרת</h1><div class="subtitle">{lead}</div><div itemprop="articleBody"><p>{LONG}</p><p>{EXTRA}</p></div><div class="description">זהו תיאור הכותב בסוף ולא חלק מהכתבה המקורית.</div></article>')
        r=compare(raw,lambda raw,url:LONG+" "+EXTRA)
        self.assertTrue(r["lead_recovered"])
        self.assertTrue(r["lead_missing_from_baseline"])
        self.assertGreater(r["v2_chars"],r["candidate_chars"])
    def test_ambiguous_subtitles_abstain(self):
        raw=page(f'<article><h1>כותרת</h1><div class="subtitle">תיאור מקורי של התוכנית העסקית החדשה בענף הבנייה בישראל</div><div class="summary">הודעה נפרדת לחלוטין שמדברת על ענף אחר ללא כל קשר</div><div itemprop="articleBody"><p>{LONG}</p><p>{EXTRA}</p></div></article>')
        self.assertFalse(compare(raw)["lead_recovered"])
    def test_block_diagnostics(self):
        raw=page(f'<article><p>{LONG}</p><ul><li>{EXTRA}</li></ul><table><tr><td>נתון כספי</td></tr></table></article>')
        r=compare(raw)
        self.assertEqual(r["block_types"],{"p":1,"li":1,"tr":1})
    def test_ice_visible_lead_inside_article(self):
        lead="התוכנית החדשה כוללת השקעה משמעותית ושותפות עסקית עם גורם מקומי בתחום האנרגיה"
        url="https://www.ice.co.il/business/news/article/1"
        raw=page(f'<section id="article-container"><h1>כותרת</h1><div class="art-descr">{lead}</div><div class="paragraph">{LONG}</div><div class="paragraph">{EXTRA}</div></section>')
        r=compare(raw,lambda raw,url:LONG+" "+EXTRA,url)
        self.assertTrue(r["lead_recovered"])
        self.assertTrue(r["lead_missing_from_baseline"])
        raw=page(f'<section id="article-container"><h1>כותרת</h1><div class="paragraph">{LONG}</div><div class="paragraph">{EXTRA}</div><div class="art-descr">{lead}</div></section>')
        self.assertFalse(compare(raw,lambda raw,url:LONG+" "+EXTRA,url)["lead_recovered"])
    def test_ice_multiple_visible_leads_abstain(self):
        lead="התוכנית החדשה כוללת השקעה משמעותית ושותפות עסקית עם גורם מקומי בתחום האנרגיה"
        raw=page(f'<section id="article-container"><h1>כותרת</h1><div class="art-descr">{lead}</div><div class="art-descr">{lead} נוספת</div><div class="paragraph">{LONG}</div><div class="paragraph">{EXTRA}</div></section>')
        self.assertFalse(compare(raw,lambda raw,url:LONG+" "+EXTRA,"https://www.ice.co.il/business/news/article/1")["lead_recovered"])
    def test_c1_related_cards_isolated_inside_body(self):
        from article_extraction_lab import c1_related_widgets
        from lxml import html
        related=f'<div class="elementor-widget-posts"><div class="elementor-posts-container elementor-posts--skin-cards"><p>RELATED COMPANY {LONG}</p></div></div>'
        raw=page(f'<div class="elementor-location-single"><h1>כותרת</h1><div class="elementor-widget-theme-post-content"><p>{LONG}</p>{related}<p>{EXTRA}</p></div></div>')
        doc=html.fromstring(raw)
        self.assertEqual(len(c1_related_widgets(doc,"c1news.co.il")),1)
        self.assertEqual(c1_related_widgets(doc,"example.org"),[])
        text,_,_=article_candidate(raw,"https://c1news.co.il/example")
        self.assertNotIn("RELATED COMPANY",text)
        self.assertIn("כושר הייצור",text)
    def test_c1_ambiguous_body_abstains_from_filter(self):
        from article_extraction_lab import c1_related_widgets
        from lxml import html
        raw=page(f'<div class="elementor-location-single"><h1>כותרת</h1><div class="elementor-widget-theme-post-content"><p>{LONG}</p></div><div class="elementor-widget-theme-post-content"><p>{EXTRA}</p></div><div class="elementor-widget-posts"><div class="elementor-posts-container elementor-posts--skin-cards"><p>{LONG}</p></div></div></div>')
        self.assertEqual(c1_related_widgets(html.fromstring(raw),"c1news.co.il"),[])
    def test_pc_profile_requires_article_context(self):
        url="https://www.pc.co.il/article"
        raw=page(f'<div class="rela"><h1>כותרת</h1><div class="row content"><p>{LONG}</p><p>{EXTRA}</p></div></div><div class="row content"><p>BAD OUTSIDE {LONG}</p><p>{EXTRA}</p></div>')
        t,method,_=article_candidate(raw,url)
        self.assertEqual(method,"pc_content")
        self.assertNotIn("BAD",t)
        self.assertFalse(article_candidate(raw,"https://example.org/article")[0])
    def test_zman_kibbutz_body_is_narrow_and_host_bound(self):
        url="https://zman-kibbutz.co.il/example"
        raw=page(f'<div class="sing_post"><h1>כותרת</h1><div class="cont_wr fz24"><p>{LONG}</p><p>{EXTRA}</p><div class="related"><p>BAD RELATED</p></div></div></div><div class="cont_wr fz24"><p>{LONG} BAD OUTSIDE</p><p>{EXTRA}</p></div>')
        result,method,_=article_candidate(raw,url)
        self.assertEqual(method,"zman_kibbutz_body")
        self.assertNotIn("BAD",result)
        self.assertFalse(article_candidate(raw,"https://example.org/article")[0])
    def test_zman_kibbutz_missing_heading_abstains(self):
        raw=page(f'<div class="sing_post"><div class="cont_wr fz24"><p>{LONG}</p><p>{EXTRA}</p></div></div>')
        self.assertFalse(article_candidate(raw,"https://zman-kibbutz.co.il/example")[0])
    def test_ice_profile_scoped_bare_divs(self):
        raw=page(f'<div class="expanded-menu-body"><div class="paragraph">WRONG MENU {LONG}</div></div><section class="article-container"><div class="paragraph">{LONG}</div><div class="paragraph">{EXTRA}</div></section>')
        self.assertEqual(article_candidate(raw)[0],"")
        text,method,blocks=article_candidate(raw,"https://www.ice.co.il/business/news/article/1")
        self.assertEqual((method,blocks),("ice_container",2))
        self.assertNotIn("WRONG MENU",text)
    def test_ice_id_scope_and_talkback_excluded(self):
        raw=page(f'<section id="article-container"><div class="text floated">{LONG}</div><div class="paragraph">{EXTRA}</div><div class="talkback-content"><p>WRONG COMMENT</p></div></section>')
        text,method,blocks=article_candidate(raw,"https://www.ice.co.il/business/news/article/1")
        self.assertEqual((method,blocks),("ice_container",2))
        self.assertNotIn("WRONG",text)
        self.assertIn("section:id:article-container",scope_diagnostics(raw))
    def test_ynet_id_scopes(self):
        raw=page(f'<div id="article"><div id="articleContainer"><p>{LONG}</p><p>{EXTRA}</p></div></div>')
        self.assertEqual(article_candidate(raw,"https://www.ynet.co.il/economy/article/1")[1],"ynet_container")
    def test_ynet_observed_container(self):
        raw=page(f'<div class="article"><div class="articleContainer"><p>{LONG}</p><p>{EXTRA}</p><div class="related"><p>WRONG</p></div></div></div>')
        self.assertEqual(article_candidate(raw)[0],"")
        text,method,blocks=article_candidate(raw,"https://www.ynet.co.il/economy/article/1")
        self.assertEqual((method,blocks),("ynet_container",2))
        self.assertNotIn("WRONG",text)
    def test_ynet_requires_related_article_container(self):
        raw=page(f'<div class="articleContainer"><p>{LONG}</p><p>{EXTRA}</p></div>')
        self.assertEqual(article_candidate(raw,"https://www.ynet.co.il/economy/article/1")[0],"")
    def test_diagnostics_labels_not_text(self):
        raw=page(f'<div class="ArticleBodyComponent"><div class="text_editor_paragraph">{LONG}</div><div class="related">{EXTRA}</div></div>')
        d=scope_diagnostics(raw)
        self.assertIn("div:class:ArticleBodyComponent",d)
        self.assertIn("div:class:text_editor_paragraph",d)
        self.assertNotIn("כושר",str(d))
    def test_feed_redirect_once(self):
        c=FeedRedirectClient("https://example.org/feed")
        def get(u):
            if u.endswith("/feed"):
                c.redirect_target="https://example.org/feed/"
                raise ValueError("http_301")
            return b"feed"
        with patch.object(c,"get",side_effect=get) as g, patch("article_extraction_lab.time.sleep"):
            self.assertEqual(c.feed("https://example.org/feed"),b"feed")
            self.assertEqual(g.call_count,2)
    def test_feed_refusal_never_followed(self):
        c=FeedRedirectClient("https://example.org/feed")
        with patch.object(c,"get",side_effect=ValueError("http_403")) as g:
            with self.assertRaisesRegex(ValueError,"http_403"):c.feed("https://example.org/feed")
            self.assertEqual(g.call_count,1)
    def test_public_homepage_article_paths(self):
        raw=page('<a href="/sector/חדשות/item/1">valid</a><a href="/sector/%D7%9B%D7%AA%D7%91%D7%95%D7%AA/item/2">valid</a><a href="https://other.example/sector/חדשות/item/3">foreign</a><a href="/about">no</a>')
        self.assertEqual(len(homepage_entries(raw,"https://www.megapro.org.il/")),2)
    def test_v3_visible_corroboration(self):
        reference=LONG+" "+EXTRA
        ld=json.dumps({"@type":"NewsArticle","articleBody":reference},ensure_ascii=False)
        raw=page(f'<script type="application/ld+json">{ld}</script><div class="articleContainer"><div>{LONG}</div><div>{EXTRA}</div><div class="related">wrong</div></div>')
        r=corroborated_visible(raw,"https://www.ynet.co.il/economy/article/1",reference)
        self.assertTrue(r["v3_usable"])
        self.assertEqual(r["v3_reference_retention"],1)
    def test_v3_must_abstain_without_witness(self):
        raw=page(f'<section class="article-container"><div>{LONG}</div><div>{EXTRA}</div></section>')
        r=corroborated_visible(raw,"https://www.ice.co.il/business/news/article/1",LONG)
        self.assertEqual(r["v3_status"],"no_independent_reference")
    def test_v3_rejects_noisy_scope(self):
        ld=json.dumps({"@type":"NewsArticle","articleBody":LONG},ensure_ascii=False)
        raw=page(f'<script type="application/ld+json">{ld}</script><div class="articleContainer"><div>{LONG}</div><div>{"irrelevant nav content "*200}</div></div>')
        self.assertFalse(corroborated_visible(raw,"https://www.ynet.co.il/economy/article/1",LONG)["v3_usable"])
    def test_v3_refusal_not_used(self):
        raw=page('<script type="application/ld+json">{"isAccessibleForFree":false}</script>')
        self.assertFalse(corroborated_visible(raw,"https://www.ynet.co.il/",LONG)["v3_usable"])
    def test_publication_only_explicit(self):
        self.assertEqual(publication_evidence(page('<time datetime="2026-12-30">today</time>')),"unlabelled_time")
        self.assertEqual(publication_evidence(page('<meta property="article:published_time" content="2026-12-30T12:00:00Z">')),"explicit_publication")
        self.assertEqual(publication_evidence(page('<script type="application/ld+json">{"@type":"NewsArticle","datePublished":"2026-12-30"}</script>')),"explicit_publication")
    def test_sample_is_stable_unique(self):
        self.assertEqual(sample_urls(["b","a","a"],2),sample_urls(["a","b"],2))
if __name__=="__main__":unittest.main()
