"""Independent read-only benchmark of public municipal listings; no private state."""
import datetime as dt
import json
import re
from urllib.parse import urljoin,urlsplit,unquote
from concurrent.futures import ThreadPoolExecutor
from bs4 import BeautifulSoup
from municipal_http import Client

SITES={
 "ashdod":["https://www.ashdod.muni.il/he-il/אתר-העיר/פרוטוקולים/רשימת-פרוטוקולים-לפי-נושא/","https://www.ashdod.muni.il/he-il/אתר-העיר/פרוטוקולים/ועדת-מכרזי-השלושה/"],
 "netanya":["https://www.netanya.muni.il/CityHall/transparency/CommitteesProtocols/Pages/Tenders.aspx"],
 "rehovot":["https://www.rehovot.muni.il/protocols/"],
 "modiin":["https://www.modiin.muni.il/modiinwebsite/ArticlePage.aspx?PageID=1214_3110"],
 "haifa":["https://www.haifa.muni.il/city-and-muni/city-council/committees/auctions/"],
 "hadera":["https://www.hadera.muni.il/protocols/"],
}
TOPIC=re.compile(r"מכרז|התקשר|פטור|שלושה|ועדת רכש|tender|procurement",re.I)
DATE=re.compile(r"(?<!\d)(?:(20\d{2})-(\d{1,2})-(\d{1,2})|(\d{1,2})([./-])(\d{1,2})\5(20\d{2}|\d{2}))(?!\d)")
LEGACY=re.compile(r"(?<!\d)(\d{1,2})[./](\d{1,2})[./](20\d{2}|\d{2})(?!\d)")
NAV=re.compile(r"^(?:20\d{2}|הבא|next|»|\d{1,3})$|ארכיון|עמוד הבא",re.I)
TODAY=dt.date.today()

def date(s,enhanced):
    m=(DATE if enhanced else LEGACY).search(s)
    if not m:return None
    try:
        if not enhanced:d,mo,y=map(int,m.groups())
        elif m[1]:y,mo,d=map(int,m.groups()[:3])
        else:d,mo,y=int(m[4]),int(m[6]),int(m[7])
        x=dt.date(y+2000 if y<100 else y,mo,d)
        return x.isoformat() if dt.date(2015,1,1)<=x<=TODAY else None
    except ValueError:return None

def labelled_rows(soup):
    """Repeated row labels and accessible data-label cells; do not join unrelated rows."""
    found=set()
    for row in soup.select("tr, [role=row]"):
        fields={}
        for cell in row.find_all(["td","th"],recursive=False) or row.select("[role=cell]"):
            label=cell.get("data-label") or cell.get("data-title") or ""
            text=cell.get_text(" ",strip=True).strip("\u200e\u200f")
            for field in ("מספר מכרז","מהות המכרז","שם הזוכה"):
                if label.strip()==field:
                    fields[field]=re.sub("^"+re.escape(field)+r"\s*[:：]?\s*","",text).strip()
                elif text.startswith(field):
                    fields[field]=text[len(field):].lstrip(" :：").strip()
        num=re.sub(r"\s+","",fields.get("מספר מכרז",""))
        winner=fields.get("שם הזוכה","")
        if re.fullmatch(r"\d{1,4}/(?:20)?\d{2}",num) and fields.get("מהות המכרז") and winner not in {"","-","טרם נקבע","לא נקבע"}:
            found.add(num+"|"+winner)
    return found

def parse(raw,page):
    soup=BeautifulSoup(raw,"html.parser")
    base={}; improved={}; nav=[]; awards=set()
    for a in soup.select("a[href]"):
        u=urljoin(page,a["href"])
        if urlsplit(u).hostname!=urlsplit(page).hostname or urlsplit(u).scheme!="https":continue
        label=a.get_text(" ",strip=True); row=a.find_parent("tr")
        context=" | ".join(c.get_text(" ",strip=True) for c in row.find_all(["td","th"],recursive=False)) if row else ""
        decoded=unquote(u)
        if re.search(r"\.pdf(?:$|\?)",decoded,re.I):
            base[u]=date(label+" "+decoded,False)
            improved[u]=date(label+" "+decoded+" "+context,True)
        elif TOPIC.search(label) or (NAV.search(label) and urlsplit(u).path==urlsplit(page).path):
            if u!=page and u not in nav:nav.append(u)
    for table in soup.select("table, [role=table], [role=grid]"):
        header_rows=table.select("tr, [role=row]")
        if not header_rows:continue
        headers=[]
        for hr in header_rows[:4]:
            candidate=[c.get_text(" ",strip=True) for c in hr.select("th,td,[role=columnheader],[role=cell]")]
            if any("שם הזוכה" in h for h in candidate) and any("מספר מכרז" in h for h in candidate):headers=candidate;break
        if not any("שם הזוכה" in h for h in headers) or not any("מספר מכרז" in h for h in headers):continue
        wi=next(i for i,h in enumerate(headers) if "שם הזוכה" in h)
        ni=next(i for i,h in enumerate(headers) if "מספר מכרז" in h)
        for row in header_rows:
            cells=[c.get_text(" ",strip=True).strip("\u200e\u200f") for c in row.select("td,[role=cell]")]
            if len(cells)>max(wi,ni) and re.fullmatch(r"\d{1,4}\s*/\s*(?:20)?\d{2}",cells[ni]) and cells[wi] and cells[wi] not in {"-","טרם נקבע"}:
                awards.add(cells[ni]+"|"+cells[wi])
    awards.update(labelled_rows(soup))
    return base,improved,nav,awards

def interactive_signals(raw):
    soup=BeautifulSoup(raw,"html.parser")
    signals=set()
    for e in soup.select("button, [role=button], a[rel=next], input[type=button]"):
        if e.has_attr("disabled") or e.get("aria-disabled")=="true":continue
        labels=[e.get_text(" ",strip=True),e.get("aria-label",""),e.get("title",""),e.get("value","")]
        if any(re.fullmatch(r"הבא|עמוד הבא|לעמוד הבא|טען עוד|הצג עוד|next(?: page)?|load more|show more|»|›",l.strip(),re.I) for l in labels):
            if e.name!="a" or not e.get("href") or e["href"].startswith(("#","javascript:")):signals.add("interactive_pagination")
    for e in soup.select("select"):
        if sum(bool(re.fullmatch(r"20\d{2}",o.get_text(" ",strip=True))) for o in e.select("option"))>=2:
            signals.add("year_selector")
    return signals

def coverage_status(pages, errors, unvisited, signals):
    if not pages:return "access_unverified"
    if errors or unvisited or signals:return "partial"
    return "inventory_observed_not_independently_verified"

def probe(item):
    name,starts=item; client=Client(starts[0],budget=18)
    report={"source":name,"pages":0,"errors":{},"labelled_rows_on_seed":0}
    base={}; enriched={}; all_docs={}; all_awards=set(); visited=set(); signals=set(); truncated=0
    queue=[(u,0) for u in starts]
    while queue and len(visited)<10:
        u,depth=queue.pop(0)
        if u in visited:continue
        visited.add(u)
        try:
            raw=client.get(u)
            b,e,n,a=parse(raw,u)
            report["pages"]+=1
            signals.update(interactive_signals(raw))
            if depth==0:
                base.update(b);enriched.update(e)
                report["labelled_rows_on_seed"]+=len(labelled_rows(BeautifulSoup(raw,"html.parser")))
            all_docs.update(e);all_awards.update(a)
            candidates=[v for v in n if v not in visited and client.allowed_url(v)]
            if depth<2:
                truncated+=max(0,len(candidates)-6)
                queue.extend((v,depth+1) for v in candidates[:6])
            else:truncated+=len(candidates)
        except Exception as exc:
            k=str(exc)[:60];report["errors"][k]=report["errors"].get(k,0)+1
            if k in {"http_403","http_429"} or k.startswith("robots_"):break
    def latest(rows):return max((v for v in rows.values() if v),default=None)
    report.update(baseline_pdf_links=len(base),baseline_dated=sum(bool(v) for v in base.values()),
      same_pages_enriched_dated=sum(bool(v) for v in enriched.values()),baseline_latest=latest(base),
      expanded_pdf_links=len(all_docs),expanded_dated=sum(bool(v) for v in all_docs.values()),
      expanded_latest=latest(all_docs),extra_pdf_links=len(set(all_docs)-set(base)),
      observed_2026_links=sum(bool(v and v.startswith("2026")) for v in all_docs.values()),
      html_award_rows=len(all_awards),unvisited_routes=len({u for u,d in queue if u not in visited}),
      requests=client.calls,unfollowed_candidates=truncated,interactive_signals=sorted(signals))
    report["coverage"]=coverage_status(report["pages"],report["errors"],report["unvisited_routes"]+truncated,signals)
    return report

def main():
    with ThreadPoolExecutor(max_workers=6) as pool:rows=list(pool.map(probe,SITES.items()))
    print(json.dumps({"municipal_live":rows,"limitations":["Same starting pages for baseline, not the production crawler","HTTP HTML only: no proof of JS pagination completeness","PDF links are candidates, not verified decisions","No full historical backfill or private state updates"]},indent=2))
if __name__=="__main__":main()
