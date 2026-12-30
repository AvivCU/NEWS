"""Offline selection replay over normalized, authorized article observations.

A cohort is a list of dicts with link, available_day, optional published_day
(as known at arrival), and optional hit_known_day. An optional body_review
boolean is an evaluation label, never a ranking input. A row is an eligible,
historically successful read, not a replay of HTTP access or real queue input.
The replay returns aggregate counts only and writes nothing.
"""
from collections import defaultdict, Counter
from yield_rank import rank_category_lane, rank_new_lane, build_rolling_stats, publisher

def replay(cohorts, first_test_day, budget, policy="adaptive"):
    if budget<1 or policy not in {"chronological","fixed","adaptive"}:
        raise ValueError("invalid replay policy or budget")
    groups=defaultdict(list);seen=set()
    for a in sorted(cohorts,key=lambda a:(a["available_day"],a["link"])):
        link=a["link"]
        if link in seen:continue
        seen.add(link);groups[a["available_day"]].append(a)
    history=[];pending={};done=set();totals=Counter();hosts=set();daily=[]
    for day,arriving in sorted(groups.items()):
        if day<first_test_day:
            history.extend({"link":a["link"],"read_day":day,"hit_known_day":a.get("hit_known_day")} for a in arriving)
            continue
        for a in arriving:pending[a["link"]]=a
        key=lambda a:(a.get("published_day") or "",a["link"])
        old=sorted((a for a in pending.values() if a["available_day"]<day),key=lambda a:(a["available_day"],*key(a)))
        fresh=sorted(arriving,key=key,reverse=True)
        reserve=min(len(old),max(1,budget//4));chosen=old[:reserve];room=budget-reserve
        if policy=="chronological":selected=fresh[:room]
        else:
            cut=first_test_day if policy=="fixed" else day
            host_stats,category_stats=build_rolling_stats(history,cut,days=7)
            selected=(rank_new_lane(fresh,room,host_stats) if policy=="fixed"
                      else rank_category_lane(fresh,room,host_stats,category_stats))
        chosen+=selected
        chosen+=old[reserve:reserve+max(0,budget-len(chosen))]
        links={a["link"] for a in chosen}
        assert len(links)==len(chosen)<=budget and not links&done
        for a in chosen:
            pending.pop(a["link"]);done.add(a["link"]);hosts.add(publisher(a["link"]))
            # Outcome only becomes observable after the simulated selection,
            # and not before its original historical recorded label date.
            history.append({"link":a["link"],"read_day":day,"hit_known_day":a.get("hit_known_day")})
        r={"reads":len(chosen),
           "hits":sum(bool(a.get("hit_known_day")) for a in chosen),
           "reviews":sum(bool(a.get("body_review")) for a in chosen),
           "old_reads":sum(a["available_day"]<day for a in chosen)}
        totals.update(r);daily.append({"date":day,**r,"backlog":len(pending)})
    return {"totals":dict(totals),"unread":len(pending),"hosts":len(hosts),"daily":daily}
