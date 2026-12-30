"""Shadow prioritization of the NEW lane only; no fetching or CRM writes.

Caller supplies the existing chronological ordering and training-only source
statistics. Never mix retry or access-review rows into this lane. Keep a
chronological exploration reserve and return at most the original budget.
"""
from urllib.parse import urlsplit

def publisher(url):
    return (urlsplit(url).hostname or "").lower().removeprefix("www.")

def rank_new_lane(ordered, limit, stats, prior=50, exploration=0.25):
    """Rows are in caller's existing date/link order. Stats map host -> (reads,hits).

    Training labels must have been available strictly before the evaluation
    period. A hit is a unique recognized article, not a count of companies.
    Unknown hosts receive the pooled prior, rather than a zero score.
    """
    if limit<=0:return []
    # Deduplicate without perturbing chronology.
    seen=set();rows=[]
    for a in ordered:
        key=a.get("link")
        if key and key not in seen:
            seen.add(key);rows.append(a)
    if not rows:return []
    if prior<=0 or not 0<exploration<=1:
        raise ValueError("prior and exploration")
    if any(n<0 or h<0 or h>n for n,h in stats.values()):
        raise ValueError("invalid training counts")
    n=sum(a for a,b in stats.values());h=sum(b for a,b in stats.values())
    if not n:return rows[:limit]
    rate=h/n
    def estimate(a):
        n,h=stats.get(publisher(a["link"]),(0,0))
        return (h+prior*rate)/(n+prior)
    reserve=min(len(rows),limit,max(1,int(limit*exploration)))
    priority=sorted(rows[reserve:],key=estimate,reverse=True)
    return rows[:reserve]+priority[:max(0,limit-reserve)]
