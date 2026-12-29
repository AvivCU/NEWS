"""NEWS public-only extraction experiment; never a production or CRM writer.

Compare public baseline with a conservative visible article-container candidate.
No article text, URL, private watchlist, or raw HTML is emitted by the live run.
"""
from __future__ import annotations
import argparse
from collections import Counter
import hashlib
import importlib.util
import json
import re
import time
from urllib.parse import urlsplit
from lxml import html
from coverage_pilot import extract as public_baseline, usable
from public_http import Client, feed_entries, sitemap_entries

SOURCES = {
    "calcalist": ("https://www.calcalist.co.il/api/google_site_map/2-7-14-13-4", "sitemap"),
    "globes": ("https://www.globes.co.il/webservice/rss/rssfeeder.asmx/FeederNode?iID=2", "feed"),
    "nadlancenter": ("https://www.nadlancenter.co.il/rss/main", "feed"),
}
JUNK = re.compile(r"(?:related|recommend|read[-_ ]?more|outbrain|taboola|comment|newsletter|breadcrumb|share|sidebar|advert|banner|promo|teaser|subscription|paywall|tags?[-_ ]?list)", re.I)
HIDDEN = re.compile(r"(?:display\s*:\s*none|visibility\s*:\s*hidden)", re.I)
PAYWALL = re.compile(r'"isAccessibleForFree"\s*:\s*(?:false|"false")', re.I)
CHALLENGE = re.compile(r"cf-chl-|captcha-delivery\.com|<title>\s*(?:Access Denied|Just a moment)", re.I)
BODY_TOKEN = re.compile(r"(?:^|[-_])(?:article|story|post)[-_]?(?:body|content|text)(?:$|[-_])", re.I)
BLOCKS = {"p","h2","h3","li","tr","blockquote"}
FORBIDDEN = {"script","style","noscript","template","nav","aside","footer","form","button","iframe","figcaption","svg"}
def clean(s): return " ".join(s.split())
def tokens(s): return Counter(re.findall(r"[\u0590-\u05ffA-Za-z0-9]+", s.lower()))
def retention(a,b):
    t=tokens(a)
    return round(sum((t & tokens(b)).values())/max(1,sum(t.values())),3) if t else None

def rejected(raw):
    page=raw.decode("utf-8","replace")
    if CHALLENGE.search(page): return "challenge"
    if PAYWALL.search(page) or re.search(r'\b(?:class|id)\s*=\s*["\'][^"\']*\b(?:paywall|premium-wall|subscription-wall)\b', page, re.I): return "restricted"
    return ""

def bad_node(node):
    if not isinstance(node.tag,str) or node.tag.lower() in FORBIDDEN: return True
    if "hidden" in node.attrib or node.get("aria-hidden","").lower()=="true" or HIDDEN.search(node.get("style","")): return True
    if JUNK.search(node.get("class","")+" "+node.get("id","")): return True
    return False

def article_candidate(raw):
    if rejected(raw): return "", "restricted_or_challenge", 0
    try: doc=html.fromstring(raw, parser=html.HTMLParser(encoding="utf-8",no_network=True,recover=True))
    except (ValueError,TypeError): return "", "parse_failed", 0
    # Remove non-editorial and hidden subtrees before any candidate text is computed.
    for n in list(doc.iterdescendants()):
        if bad_node(n) and n.getparent() is not None: n.drop_tree()
    scopes=[]
    for n in doc.iter():
        if not isinstance(n.tag,str): continue
        label=(n.get("class","")+" "+n.get("id","")).split()
        if n.get("itemprop","")=="articleBody": rank,kind=3,"itemprop"
        elif any(BODY_TOKEN.search(x) or x.lower() in {"articlebody","articlecontent","articletext"} for x in label):
            rank,kind=2,"body_class"
        elif n.tag=="article": rank,kind=1,"article"
        else: continue
        parts=[]
        for b in n.iter():
            if b.tag not in BLOCKS: continue
            if any(a.tag in BLOCKS for a in b.iterancestors() if a is not n): continue
            t=clean(b.text_content())
            linkchars=sum(len(clean(a.text_content())) for a in b.iterdescendants("a"))
            if t and linkchars/max(1,len(t))<.65: parts.append(t)
        text=clean(" ".join(dict.fromkeys(parts)))
        if parts: scopes.append((rank,kind,text,len(parts)))
    # Prefer explicit body scope, then article; never choose a full page or arbitrary largest div.
    eligible=[v for v in scopes if usable(v[2]) and v[3]>=2]
    if not eligible: return "", "no_verified_scope", 0
    rank=max(x[0] for x in eligible)
    best=[x for x in eligible if x[0]==rank]
    # Multiple unrelated plausible articles are an ambiguity, not a reason to concatenate them.
    chosen=max(best,key=lambda x:len(x[2]))
    if any(retention(v[2],chosen[2])<.8 for v in best if v!=chosen):
        return "", "ambiguous_scope", 0
    return chosen[2][:20000],chosen[1],chosen[3]

def compare(raw, baseline=None, url=""):
    reason=rejected(raw)
    if reason: return {"status":reason}
    a=baseline(raw,url) if baseline else public_baseline(raw)[1]
    b, method, blocks=article_candidate(raw)
    # This is shadow-only; a candidate never replaces the baseline on length alone.
    return {"status":"compared","baseline_chars":len(a),"candidate_chars":len(b),
            "baseline_usable":usable(a),"candidate_usable":usable(b),
            "baseline_token_retention":retention(a,b),"candidate_token_retention":retention(b,a),
            "candidate_method":method,"candidate_blocks":blocks}

def sample_urls(urls,n):
    return sorted(set(urls),key=lambda u:hashlib.sha256(u.encode()).hexdigest())[:n]

def run(source,n,baseline=None):
    endpoint,kind=SOURCES[source]
    client=Client(endpoint,budget=n+5)
    report={"source":source,"requested_sample":n,"discovered":0,"sampled":0,"statuses":{},"methods":{},"pairs":{},"request_count":0,"seconds":0}
    statuses,methods,pairs=Counter(),Counter(),Counter()
    started=time.monotonic()
    try:
        data=client.get(endpoint)
        if kind=="sitemap":
            typ, entries=sitemap_entries(data)
            if typ!="urlset": raise ValueError("expected public news urlset")
        else: entries=feed_entries(data)
        urls=[u for u in entries if client.allowed_url(u) and urlsplit(u).path not in {"","/"}]
        report["discovered"]=len(urls)
        for u in sample_urls(urls,n):
            report["sampled"]+=1
            try:
                # One network fetch; both extractors consume identical bytes.
                time.sleep(2)
                r=compare(client.get(u),baseline,u)
            except ValueError as e:
                reason=str(e)
                statuses[reason if reason.startswith("http_") or reason in {"network","robots denied or unavailable","crawl delay exceeds experiment limit","budget","response too large"} else "request_or_parse_error"]+=1
                if reason in {"http_401","http_403","http_429","robots denied or unavailable"}: break
                continue
            statuses[r["status"]]+=1
            if r["status"] in {"restricted","challenge"}: break
            if r["status"]!="compared": continue
            methods[r["candidate_method"]]+=1
            a,b=r["baseline_usable"],r["candidate_usable"]
            pairs[{(True,True):"both_usable",(True,False):"baseline_only",(False,True):"candidate_only",(False,False):"neither_usable"}[(a,b)]]+=1
            if a and b and r["baseline_token_retention"] is not None and r["baseline_token_retention"]<.8: pairs["review_baseline_loss"]+=1
            if a and b and r["candidate_token_retention"] is not None and r["candidate_token_retention"]<.8: pairs["review_candidate_addition"]+=1
    except (ValueError, OSError) as e:
        s=str(e)
        statuses[s if s.startswith("http_") or s in {"network","robots denied or unavailable","crawl delay exceeds experiment limit"} else "source_error"]+=1
    except Exception:
        statuses["source_parse_error"]+=1
    report.update(statuses=dict(statuses),methods=dict(methods),pairs=dict(pairs),request_count=client.calls,seconds=round(time.monotonic()-started,2))
    return report

def load_private_baseline(path):
    # Optional local comparison against an authorized production checkout. Never used by public CI.
    spec=importlib.util.spec_from_file_location("private_reference",path)
    module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return lambda raw,url:module.extract_body(raw.decode("utf-8","replace"),url)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--source",choices=SOURCES,default="calcalist")
    p.add_argument("--sample",type=int,default=20)
    p.add_argument("--baseline-file",help="authorized local article_text.py only; never upload private code")
    args=p.parse_args()
    if not 1<=args.sample<=25: p.error("sample must be 1..25")
    baseline=load_private_baseline(args.baseline_file) if args.baseline_file else None
    print(json.dumps(run(args.source,args.sample,baseline),ensure_ascii=False,indent=2))
if __name__=="__main__": main()
