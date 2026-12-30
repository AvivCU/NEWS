"""PNNS date evidence: the visible field says updated, not published.
It may corroborate a feed publication date, never establish one by itself.
"""
import datetime as dt
import re
from urllib.parse import urlsplit
from lxml import html
from article_extraction_lab import node_labels, clean, rejected

def pnns_date_evidence(raw, url, feed_published=None):
    if (urlsplit(url).hostname or "").lower().removeprefix("www.")!="pnns.co.il" or rejected(raw):
        return {"status":"abstain","visible_updated":None,"confirmed_feed_date":None}
    try:
        doc=html.fromstring(raw,parser=html.HTMLParser(encoding="utf-8",no_network=True))
    except (ValueError,TypeError):
        return {"status":"abstain","visible_updated":None,"confirmed_feed_date":None}
    roots=[e for e in doc.iter("div") if {"post","type-post","hentry"}<=node_labels(e)
           and len(e.xpath(".//h1"))==1]
    if len(roots)!=1:
        return {"status":"abstain","visible_updated":None,"confirmed_feed_date":None}
    candidates=[e for e in roots[0].iterdescendants("span") if {"post-date","updated"}<=node_labels(e)
                and e.getparent() is not None and {"post-meta","meta-main-img"}<=node_labels(e.getparent())]
    if len(candidates)!=1:
        return {"status":"abstain","visible_updated":None,"confirmed_feed_date":None}
    value=clean(candidates[0].text_content())
    if not re.fullmatch(r"\d{2}/\d{2}/\d{4}",value):
        return {"status":"abstain","visible_updated":None,"confirmed_feed_date":None}
    try: visible=dt.datetime.strptime(value,"%d/%m/%Y").date().isoformat()
    except ValueError:return {"status":"abstain","visible_updated":None,"confirmed_feed_date":None}
    return {"status":"corroborated" if visible==feed_published else "conflict" if feed_published else "updated_only",
            "visible_updated":visible,"confirmed_feed_date":visible if visible==feed_published else None}
