"""Local-only shadow audit for a production extractor and company matcher.

No production imports, network, CRM writes, or company identifiers in output.
Callers supply their own authorized local baseline and matcher. A flag is a
review candidate, NOT an automatic rejection or a truth label.
"""
from urllib.parse import urlsplit
from lxml import html
from article_extraction_lab import (_candidate, c1_related_widgets, clean,
                                    rejected, retention)
from coverage_pilot import usable

def audit_page(raw, url, title, summary, production_body, production_lead, match):
    """match(title, summary, lead, body) -> mapping of opaque IDs to levels.

    Preserve original title/summary/lead. Require validated related-card grid,
    a usable scoped edition, and actual matches in that related content alone.
    Do not apply to unrelated publishers or ambiguous pages.
    """
    report = {"status": "abstain", "production_pairs": 0,
              "review_related_only_pairs": 0, "other_disappeared_pairs": 0,
              "editorial_pairs": 0, "new_editorial_pairs": 0}
    if rejected(raw):
        return report
    host = (urlsplit(url).hostname or "").lower().removeprefix("www.")
    try:
        doc = html.fromstring(raw, parser=html.HTMLParser(
            encoding="utf-8", no_network=True, recover=True))
    except (ValueError, TypeError):
        return report
    grids = c1_related_widgets(doc, host)
    if not grids:
        return report
    related = clean(" ".join(n.text_content() for n in grids))
    scoped, _, _, _, _, _ = _candidate(raw, url)
    if not usable(scoped) or not usable(production_body):
        return report
    # If candidate has substantial content absent from production, do not
    # attribute matching differences solely to removal of non-editorial text.
    if (retention(scoped, production_body) or 0) < .85:
        return report
    baseline = match(title, summary, production_lead, production_body)
    editorial = match(title, summary, production_lead, scoped)
    furniture = match("", "", "", related)
    missing = set(baseline) - set(editorial)
    related_only = missing & set(furniture)
    return {"status": "compared", "production_pairs": len(baseline),
            "review_related_only_pairs": len(related_only),
            "other_disappeared_pairs": len(missing-related_only),
            "editorial_pairs": len(editorial),
            "new_editorial_pairs": len(set(editorial)-set(baseline))}
