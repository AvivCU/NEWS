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

def url_category(url):
    """Conservative URL path category; never treat article IDs as classes."""
    import re
    from urllib.parse import unquote
    parts=urlsplit(url).path.strip("/").split("/")
    if len(parts)<2:return ""
    token=unquote(parts[0]).lower()
    return token if re.fullmatch(r"[a-z][a-z_-]{1,30}",token) else ""

def build_rolling_stats(observations, cutoff, days=7):
    """Build as-of stats from previously read URLs only.

    Each observation has link, read_day (ISO YYYY-MM-DD), and optionally
    hit_known_day (first time the known body-match label was available).
    Use one observation per URL, earliest read, and never learn from future
    reads or labels. The caller passes its authorized history, not the queue.
    """
    import datetime as dt
    from collections import Counter
    cut=dt.date.fromisoformat(cutoff);start=cut-dt.timedelta(days=days)
    if days<1:raise ValueError("positive rolling window")
    by={}
    for row in observations:
        if not row.get("link"):continue
        read=dt.date.fromisoformat(row["read_day"])
        if read>=cut:continue
        key=row["link"];hit=row.get("hit_known_day")
        known=dt.date.fromisoformat(hit) if hit else None
        if known is not None and known>=cut:known=None
        if key not in by:by[key]=(read,known)
        else:
            prev,prev_hit=by[key]
            by[key]=(min(read,prev), min(x for x in (known,prev_hit) if x is not None) if known or prev_hit else None)
    nh=Counter();yh=Counter();nc=Counter();yc=Counter()
    for link,(read,known) in by.items():
        if not start<=read<cut:continue
        h=publisher(link);positive=known is not None
        nh[h]+=1;yh[h]+=positive
        if (cat:=url_category(link)):
            nc[h,cat]+=1;yc[h,cat]+=positive
    return {h:(n,yh[h]) for h,n in nh.items()},{k:(n,yc[k]) for k,n in nc.items()}

def rank_category_lane(ordered, limit, host_stats, category_stats,
                       prior=50, category_prior=25, min_category_reads=10,
                       exploration=.25, soft_host_cap=.20):
    """Rank new reads by hierarchical publisher/category yield.

    Keep chronological exploration first. Apply a soft publisher cap to
    exploitation, counting the exploration rows toward it. Fill spare slots
    from the deferred ranked list if diversity is insufficient. The cap is
    NOT a rate limit and does not modify existing per-host access controls.
    """
    from collections import Counter
    if limit<=0:return []
    if (prior<=0 or category_prior<=0 or min_category_reads<1
        or not 0<exploration<=1 or not 0<soft_host_cap<=1):
        raise ValueError("invalid rank parameters")
    if any(n<0 or h<0 or h>n for counts in (host_stats,category_stats) for n,h in counts.values()):
        raise ValueError("invalid training counts")
    seen=set();rows=[]
    for a in ordered:
        key=a.get("link")
        if key and key not in seen:
            seen.add(key);rows.append(a)
    n=sum(n for n,h in host_stats.values());hits=sum(h for n,h in host_stats.values())
    if not n:return rows[:limit]
    rate=hits/n
    def score(a):
        host=publisher(a["link"]);n,h=host_stats.get(host,(0,0))
        base=(h+prior*rate)/(n+prior)
        cn,ch=category_stats.get((host,url_category(a["link"])),(0,0))
        return (ch+category_prior*base)/(cn+category_prior) if cn>=min_category_reads else base
    reserve=min(len(rows),limit,max(1,int(limit*exploration)))
    chosen=rows[:reserve];count=Counter(publisher(a["link"]) for a in chosen)
    soft_cap=max(1,int(limit*soft_host_cap));deferred=[]
    for a in sorted(rows[reserve:],key=score,reverse=True):
        if len(chosen)>=limit:break
        h=publisher(a["link"])
        if count[h]>=soft_cap:deferred.append(a);continue
        chosen.append(a);count[h]+=1
    return (chosen+deferred)[:limit]
