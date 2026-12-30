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
from urllib.parse import urlsplit, urljoin, unquote
import urllib.request as ur
import urllib.error as ue
from lxml import html
from coverage_pilot import extract as public_baseline, usable, Text
from public_http import Client, feed_entries, sitemap_entries, canonical, day, UA, MAX_BYTES

SOURCES = {
    "calcalist": ("https://www.calcalist.co.il/api/google_site_map/2-7-14-13-4", "sitemap"),
    "globes": ("https://www.globes.co.il/webservice/rss/rssfeeder.asmx/FeederNode?iID=2", "feed"),
    "nadlancenter": ("https://www.nadlancenter.co.il/rss/main", "feed"),
    "magdilim": ("https://www.magdilim.co.il/feed", "feed"),
    "ice": ("https://www.ice.co.il/sitemap_news.xml", "sitemap"),
    "ynet": ("https://www.ynet.co.il/Integration/StoryRss6.xml", "feed"),
    "funder": ("https://www.funder.co.il/googNews.xml", "sitemap"),
    "megapro": ("https://www.megapro.org.il/", "home"),
    "maariv": ("https://www.maariv.co.il/Rss/RssFeedsKalkalaBeArez", "feed"),
    "news08": ("https://www.news08.net/feed", "feed"),
    "tlvonline": ("https://tlvonline.co.il/?feed=rss2", "feed"),
    "c1news": ("https://c1news.co.il/feed/", "feed"),
    "zman_kibbutz": ("https://zman-kibbutz.co.il/feed", "feed"),
    "walla": ("https://www.walla.co.il/sitemap/nadlan/today-newsmap.xml", "sitemap"),
    "wheel": ("https://www.wheel.co.il/feed/", "feed"),
    "tashtiot": ("https://www.tashtiot.co.il/feed", "feed"),
    "pc": ("https://www.pc.co.il/feed", "feed"),
    "geektime": ("https://www.geektime.co.il/feed/", "feed"),
    "pnns": ("https://www.pnns.co.il/feed", "feed"),
    "ashdod10": ("https://ashdod10.co.il/feed/", "feed"),
    "hashmalnet": ("https://www.hashmalnet.co.il/feed/", "feed"),
    "haipo": ("https://www.haipo.co.il/feed", "feed"),
}
# Established public category feeds (not access alternatives). No fallback after refusal.
EXTRA_FEEDS = {"maariv": ("https://www.maariv.co.il/Rss/RssFeedsNadlan", "https://www.maariv.co.il/Rss/RssFeedsKalkalaVeAsakim"), "nadlancenter": tuple("https://www.nadlancenter.co.il/rss/category/"+x for x in ("23","24","25","182","398"))}
ICE_SKIP = re.compile(r"/(?:culture|media|sport|sport_news|tv|tv-rating|food|tourism|social|crypto|opinions|financial-gossip)/")
LEAD_TOKEN = re.compile(r"^(?:(?:article|story|post)[-_]?)?(?:sub[-_]?title|sub[-_]?headline|lead|intro|summary|description)(?:[-_]?text)?$",re.I)
JUNK = re.compile(r"(?:related|recommend|read[-_ ]?more|outbrain|taboola|comment|talkback|newsletter|breadcrumb|share|sidebar|advert|banner|promo|teaser|subscription|paywall|tags?[-_ ]?list)", re.I)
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

def node_labels(n):
    return set((n.get("class","")+" "+n.get("id","")).split())

def _profile_scope(n,host):
    labels=node_labels(n)
    if host=="pc.co.il" and n.tag=="div" and {"row","content"}<=labels:
        context=[a for a in n.iterancestors("div") if "rela" in node_labels(a)]
        if len(context)==1 and len(context[0].xpath(".//h1"))==1:
            return "pc_content"
    if host=="zman-kibbutz.co.il" and n.tag=="div" and {"cont_wr","fz24"}<=labels:
        context=[a for a in n.iterancestors("div") if "sing_post" in node_labels(a)]
        if len(context)==1 and len(context[0].xpath(".//h1"))==1:
            return "zman_kibbutz_body"
    if host=="ice.co.il" and n.tag=="section" and "article-container" in labels:
        return "ice_container"
    if host=="ynet.co.il" and n.tag=="div" and "articleContainer" in labels:
        related=any(a.tag=="div" and "article" in node_labels(a) for a in n.iterancestors()) or any(a.tag=="div" and "article" in node_labels(a) for a in n.iterdescendants())
        if related:return "ynet_container"
    return ""

def c1_related_widgets(doc, host):
    """Identify a publisher-specific related-posts card grid, never a generic DIV.

    Require one explicit Elementor post scope and exactly one headline in its
    article ancestor. Only elements with both the widget and grid structure
    are isolated; ambiguous or changed pages abstain.
    """
    if host!="c1news.co.il":
        return []
    scopes=[e for e in doc.iter("div") if "elementor-widget-theme-post-content" in node_labels(e)]
    if len(scopes)!=1:
        return []
    scope=scopes[0]
    parents=[a for a in scope.iterancestors("div") if "elementor-location-single" in node_labels(a)]
    if len(parents)!=1 or len(parents[0].xpath(".//h1"))!=1:
        return []
    result=[]
    for e in parents[0].iterdescendants("div"):
        if "elementor-widget-posts" not in node_labels(e) or e in scope.iterancestors():
            continue
        if not any("elementor-posts-container" in node_labels(x) for x in e.iterdescendants("div")):
            continue
        if not any("elementor-posts--skin-cards" in node_labels(x) for x in e.iterdescendants("div")):
            continue
        result.append(e)
    return result

def _candidate(raw,url=""):
    """Return body and safe aggregate diagnostics; text never logged."""
    empty = ("", "no_verified_scope", 0, "", {}, "")

    if rejected(raw): return ("", "restricted_or_challenge", 0, "", {}, "")
    try: doc=html.fromstring(raw, parser=html.HTMLParser(encoding="utf-8",no_network=True,recover=True))
    except (ValueError,TypeError): return ("", "parse_failed", 0, "", {}, "")
    host=(urlsplit(url).hostname or "").lower().removeprefix("www.")
    # C1's explicit related-post card grids can contaminate article matches.
    for n in c1_related_widgets(doc,host):
        if n.getparent() is not None:n.drop_tree()
    # Remove non-editorial and hidden subtrees before any candidate text is computed.
    for n in list(doc.iterdescendants()):
        if bad_node(n) and n.getparent() is not None: n.drop_tree()
    scopes=[]
    for n in doc.iter():
        if not isinstance(n.tag,str): continue
        label=(n.get("class","")+" "+n.get("id","")).split()
        profile=_profile_scope(n,host)
        if profile: rank,kind=2,profile
        elif n.get("itemprop","")=="articleBody": rank,kind=3,"itemprop"
        elif any(BODY_TOKEN.search(x) or x.lower() in {"articlebody","articlecontent","articletext"} for x in label):
            rank,kind=2,"body_class"
        elif n.tag=="article": rank,kind=1,"article"
        else: continue
        parts=[]
        counts=Counter()
        def is_block(b):
            if b.tag in BLOCKS:return True
            # Ice's visible bare DIV paragraphs were observed in 11/11 failing pages.
            # Never read a general content/menu DIV or duplicate child paragraphs.
            return profile=="ice_container" and b.tag=="div" and ("paragraph" in node_labels(b) or {"text","floated"}<=node_labels(b)) and not any(x.tag in BLOCKS for x in b.iterdescendants())
        for b in n.iter():
            if not is_block(b): continue
            ancestors=[]
            for a in b.iterancestors():
                if a is n:break
                ancestors.append(a)
            if any(is_block(a) for a in ancestors):continue
            t=clean(b.text_content())
            linkchars=sum(len(clean(a.text_content())) for a in b.iterdescendants("a"))
            if t and linkchars/max(1,len(t))<.65:
                parts.append(t); counts["div_paragraph" if b.tag=="div" else b.tag]+=1
        text=clean(" ".join(dict.fromkeys(parts)))
        if parts: scopes.append((rank,kind,text,len(parts),n,counts))
    # Prefer explicit body scope, then article; never choose a full page or arbitrary largest div.
    eligible=[v for v in scopes if usable(v[2]) and v[3]>=2]
    if not eligible: return empty
    rank=max(x[0] for x in eligible)
    best=[x for x in eligible if x[0]==rank]
    # Multiple unrelated plausible articles are an ambiguity, not a reason to concatenate them.
    chosen=max(best,key=lambda x:len(x[2]))
    if any(retention(v[2],chosen[2])<.8 for v in best if v!=chosen):
        return ("", "ambiguous_scope", 0, "", {}, "")
    node=chosen[4]
    # Visible article subheading only, within an unambiguous heading-bearing ancestor.
    # Do not import unrelated meta descriptions, hidden text, or other article teasers.
    lead=""
    container=next((a for a in (node,*node.iterancestors())[:4] if a.tag not in ("html","body","main") and len(a.xpath(".//h1"))==1),None)
    if container is not None:
        leads=[]
        order={el:i for i,el in enumerate(container.iter())}
        heading=container.xpath(".//h1")[0]
        for el in container.iter():
            if not order[heading]<order[el]<order[node]: continue
            if not isinstance(el.tag,str) or el is node or node in el.iterancestors(): continue
            if node in el.iterdescendants(): continue
            if not (el.get("itemprop")=="description" or any(LEAD_TOKEN.fullmatch(x) for x in (el.get("class","")+" "+el.get("id","")).split())): continue
            if el.tag not in {"p","h2","h3","div","span"}: continue
            t=clean(el.text_content())
            if 35<=len(t)<=700 and len(tokens(t))>=5 and t not in chosen[2] and retention(t,chosen[2])<.85:
                leads.append(t)
        leads=list(dict.fromkeys(leads))
        if len(leads)==1: lead=leads[0]
    # ICE publishes the subheading inside the article container, before the body DIVs.
    # Accept only its observed explicit label, with a unique preceding headline and
    # an ensuing editorial paragraph. Avoid a duplicate if the body already has it.
    if chosen[1]=="ice_container" and not lead:
        headings=node.xpath(".//h1")
        subtitles=[e for e in node.iterdescendants("div") if "art-descr" in node_labels(e)]
        paragraphs=[e for e in node.iterdescendants("div") if "paragraph" in node_labels(e)]
        order={e:i for i,e in enumerate(node.iter())}
        if len(headings)==len(subtitles)==1 and paragraphs:
            el=subtitles[0]
            t=clean(el.text_content())
            if (order[headings[0]]<order[el]<order[paragraphs[0]]
                    and not any(a in subtitles for a in paragraphs)
                    and 35<=len(t)<=700 and len(tokens(t))>=5
                    and retention(t,chosen[2])<.85):
                lead=t
    # Scope labels are a fixed vocabulary, not publisher article data.
    return chosen[2][:20000],chosen[1],chosen[3],lead,dict(chosen[5]),node.tag

def article_candidate(raw,url=""):
    return _candidate(raw,url)[:3]


class FeedRedirectClient(Client):
    """Only one explicit same-origin HTTPS redirect for public feed discovery.

    Recheck robots before the new URL. No redirect for robots or article pages,
    no following cross-origin redirects, and never retry access refusals.
    """
    def request(self,u):
        if not self.allowed_url(u): raise ValueError("outside public source")
        if self.calls>=self.budget: raise ValueError("budget")
        self.calls+=1
        try:
            with self.opener.open(ur.Request(u,headers={"User-Agent":UA,"Accept-Encoding":"identity"}),timeout=8) as r:
                b=r.read(MAX_BYTES+1)
                if len(b)>MAX_BYTES: raise ValueError("response too large")
                return b
        except ue.HTTPError as e:
            if e.code in {301,302,307,308} and urlsplit(u).path!="/robots.txt":
                target=urljoin(u,e.headers.get("Location",""))
                a,b=urlsplit(u),urlsplit(target)
                if a.scheme==b.scheme=="https" and a.netloc==b.netloc and target!=u and self.allowed_url(target):
                    self.redirect_target=target
            raise ValueError("http_"+str(e.code)) from None
        except (ue.URLError,TimeoutError,OSError):
            raise ValueError("network") from None

    def feed(self,u):
        self.redirect_target=None
        try: return self.get(u)
        except ValueError as e:
            target=self.redirect_target
            if str(e) not in {"http_301","http_302","http_307","http_308"} or not target: raise
            self.redirect_target=None
            time.sleep(2)
            return self.get(target)

def scope_diagnostics(raw):
    """Structural labels only; never emit text, attributes with data, or URLs."""
    try: doc=html.fromstring(raw,parser=html.HTMLParser(encoding="utf-8",no_network=True,recover=True))
    except (ValueError,TypeError): return {}
    for n in list(doc.iterdescendants()):
        if bad_node(n) and n.getparent() is not None:n.drop_tree()
    labels=Counter()
    for n in doc.iter():
        if not isinstance(n.tag,str) or n.tag not in {"div","article","section","p"}:continue
        valid=[(kind,x) for kind in ("class","id") for x in n.get(kind,"").split()
               if re.fullmatch(r"[A-Za-z][A-Za-z_-]{2,50}",x) and re.search(r"article|story|body|editor|paragraph|content|text",x,re.I)]
        if not valid:continue
        # Require significant visible content; report one occurrence per page.
        if len(clean(n.text_content()))<150:continue
        for kind,x in valid:labels[n.tag+":"+kind+":"+x]=1
    return dict(labels.most_common(40))

def homepage_entries(raw,endpoint):
    """Use the same public Mega Pro article-path family as the production config."""
    if rejected(raw): raise ValueError("restricted_home")
    doc=html.fromstring(raw,parser=html.HTMLParser(encoding="utf-8",no_network=True,recover=True))
    result={}
    for href in doc.xpath("//a/@href"):
        u=urljoin(endpoint,href)
        p=urlsplit(u)
        if p.scheme!="https" or p.username or p.password or p.port not in (None,443):continue
        if (p.hostname or "").lower().removeprefix("www.")!="megapro.org.il":continue
        if re.fullmatch(r"/[^/]+/(?:חדשות|כתבות)/[^/]+/[^/]+/?",unquote(p.path)):
            result[canonical(u)]={}
    return result

def _visible_text(node):
    # Block boundaries are spaces. Keep inline text in order; don't join across whole page.
    return clean(" ".join(node.itertext()))

def corroborated_visible(raw,url,baseline):
    """Shadow V3: compare scoped visible text to independent articleBody metadata.

    No output from structured metadata: it is only an in-memory comparison witness.
    Abstain if the scope is ambiguous, noisy, short or insufficiently corroborated.
    """
    no={"v3_status":"unavailable","v3_chars":0,"v3_usable":False,"v3_baseline_retention":None,
        "v3_reference_retention":None,"v3_scope_precision":None,
        "v3_root_count":0,"v3_root_chars":0,"v3_ld_present":False}
    if rejected(raw):return no
    host=(urlsplit(url).hostname or "").lower().removeprefix("www.")
    if host not in {"ynet.co.il","ice.co.il"}:return no
    try:
        doc=html.fromstring(raw,parser=html.HTMLParser(encoding="utf-8",no_network=True,recover=True))
        p=Text();p.feed(raw.decode("utf-8","replace"))
    except (ValueError,TypeError):return no
    refs=list(dict.fromkeys(clean(t) for t in p.structured if usable(clean(t))))
    # Do not treat several distinct structured articles as a single body.
    ref=max(refs,key=len,default="")
    if ref and any(retention(t,ref)<.8 for t in refs):ref=""
    no["v3_ld_present"]=bool(ref)
    for n in list(doc.iterdescendants()):
        if bad_node(n) and n.getparent() is not None:n.drop_tree()
    roots=[]
    for n in doc.iter():
        if not isinstance(n.tag,str):continue
        labels=node_labels(n)
        if host=="ynet.co.il" and n.tag=="div" and labels & {"articleContainer","article"}:roots.append(n)
        if host=="ice.co.il" and n.tag=="section" and "article-container" in labels:roots.append(n)
    no["v3_root_count"]=len(roots)
    no["v3_root_chars"]=max((len(_visible_text(n)) for n in roots),default=0)
    if not roots:return {**no,"v3_status":"no_root"}
    if not ref:return {**no,"v3_status":"no_independent_reference"}
    variants=[]
    for root in roots:
        variants.append(("root",_visible_text(root)))
        if host=="ice.co.il":
            for n in root.iterdescendants("div"):
                if node_labels(n) & {"content","content-area","text"}:variants.append(("nested",_visible_text(n)))
    scored=[]
    for kind,text in set(variants):
        if not usable(text) or len(text)>20000:continue
        recall=retention(ref,text); precision=retention(text,ref)
        if recall is None or precision is None:continue
        scored.append((recall,precision,text,kind))
    if not scored:return {**no,"v3_status":"no_usable_scope"}
    recall,precision,text,kind=max(scored,key=lambda x:(min(x[0],x[1]),x[0],x[1],-len(x[2]),x[2]))
    if recall<.85 or precision<.85:
        return {**no,"v3_status":"disagreement","v3_reference_retention":recall,"v3_scope_precision":precision}
    return {**no,"v3_status":"corroborated_"+kind,"v3_chars":len(text),"v3_usable":True,
            "v3_baseline_retention":retention(baseline,text),"v3_reference_retention":recall,"v3_scope_precision":precision}

def publication_evidence(raw):
    """Aggregate evidence only; never infer publication date from crawl time."""
    try:doc=html.fromstring(raw,parser=html.HTMLParser(encoding="utf-8",no_network=True,recover=True))
    except (ValueError,TypeError):return "parse_failed"
    for value in doc.xpath("//meta[@property='article:published_time']/@content | //time[@itemprop='datePublished']/@datetime"):
        if day(value):return "explicit_publication"
    values=[]
    for el in doc.xpath("//script[@type='application/ld+json']"):
        try:queue=[json.loads(el.text or "")]
        except (ValueError,TypeError):continue
        while queue:
            obj=queue.pop()
            if isinstance(obj,dict):
                types=obj.get("@type",[])
                if isinstance(types,str):types=[types]
                if isinstance(types,list) and any(t in {"Article","NewsArticle","ReportageNewsArticle","BlogPosting"} for t in types) and isinstance(obj.get("datePublished"),str) and day(obj["datePublished"]):
                    values.append(day(obj["datePublished"]))
                queue.extend(obj.values())
            elif isinstance(obj,list):queue.extend(obj)
    if len(set(values))==1:return "explicit_publication"
    if values:return "ambiguous_publication"
    # An arbitrary time tag is only a lead for later review, never a publication date.
    if doc.xpath("//time[@datetime]"):return "unlabelled_time"
    return "no_explicit_publication"

def compare(raw, baseline=None, url=""):
    reason=rejected(raw)
    if reason: return {"status":reason}
    a=baseline(raw,url) if baseline else public_baseline(raw)[1]
    b, method, blocks, lead, block_types, scope_tag=_candidate(raw,url)
    v2=(lead+" "+b).strip()[:20000] if lead else b
    generic=article_candidate(raw)[0] if method in {"ice_container","ynet_container"} else b
    v3=corroborated_visible(raw,url,a)
    # This is shadow-only; a candidate never replaces the baseline on length alone.
    return {"status":"compared","baseline_chars":len(a),"candidate_chars":len(b),
            "baseline_usable":usable(a),"candidate_usable":usable(b),
            "baseline_token_retention":retention(a,b),"candidate_token_retention":retention(b,a),
            "candidate_method":method,"candidate_blocks":blocks,
            "scope_tag":scope_tag,"block_types":block_types,"lead_recovered":bool(lead),
            "lead_missing_from_baseline":bool(lead and retention(lead,a)<.85),
            "v2_usable":usable(v2),"v2_chars":len(v2),"generic_usable":usable(generic),"generic_chars":len(generic),
            "v2_baseline_retention":retention(a,v2),"v2_candidate_retention":retention(v2,a),
            "scope_diagnostics":scope_diagnostics(raw) if not b else {},
            "publication_evidence":publication_evidence(raw),**v3}

def sample_urls(urls,n,seed=""):
    return sorted(set(urls),key=lambda u:hashlib.sha256((seed+u).encode()).hexdigest())[:n]

def run(source,n,baseline=None,seed=""):
    endpoint,kind=SOURCES[source]
    client=FeedRedirectClient(endpoint,budget=n+len(EXTRA_FEEDS.get(source,()))+6)
    report={"source":source,"requested_sample":n,"discovered":0,"sampled":0,"statuses":{},"methods":{},"pairs":{},"request_count":0,"seconds":0}
    statuses,methods,pairs=Counter(),Counter(),Counter()
    metrics,block_counts,scope_tags,scope_patterns,v3_statuses,date_evidence=Counter(),Counter(),Counter(),Counter(),Counter(),Counter()
    started=time.monotonic()
    try:
        data=client.feed(endpoint)
        if kind=="sitemap":
            typ, entries=sitemap_entries(data)
            if typ!="urlset": raise ValueError("expected public news urlset")
        elif kind=="home": entries=homepage_entries(data,endpoint)
        else: entries=feed_entries(data)
        for feed in EXTRA_FEEDS.get(source,()):
            time.sleep(2)
            try:
                entries.update(feed_entries(client.get(feed)))
            except ValueError as e:
                if str(e) in {"http_401","http_403","http_429","robots denied or unavailable"}: raise
                statuses["category_feed_unavailable"]+=1
            except Exception:
                statuses["category_feed_parse_error"]+=1
        urls=[u for u in entries if client.allowed_url(u) and urlsplit(u).path not in {"","/"}]
        if source=="ice": urls=[u for u in urls if not ICE_SKIP.search(urlsplit(u).path)]
        report["discovered"]=len(urls)
        for u in sample_urls(urls,n,seed):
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
            block_counts.update(r["block_types"])
            scope_patterns.update(r["scope_diagnostics"])
            if r["scope_tag"]: scope_tags[r["scope_tag"]]+=1
            metrics["baseline_chars"]+=r["baseline_chars"]
            metrics["candidate_chars"]+=r["candidate_chars"]
            metrics["v2_chars"]+=r["v2_chars"]
            metrics["generic_chars"]+=r["generic_chars"]
            metrics["generic_usable"]+=int(r["generic_usable"])
            v3_statuses[r["v3_status"]]+=1
            date_evidence[r["publication_evidence"]]+=1
            metrics["v3_usable"]+=int(r["v3_usable"])
            metrics["v3_chars"]+=r["v3_chars"]
            metrics["v3_ld_present"]+=int(r["v3_ld_present"])
            metrics["v3_root_count"]+=r["v3_root_count"]
            metrics["v3_root_max_chars_sum"]+=r["v3_root_chars"]
            if r["v3_usable"] and r["v3_baseline_retention"] is not None and r["v3_baseline_retention"]<.8: metrics["v3_baseline_loss"]+=1
            if r["v3_reference_retention"] is not None: metrics["v3_reference_agreement_ge_85"]+=int(r["v3_reference_retention"]>=.85)
            if r["v3_scope_precision"] is not None: metrics["v3_scope_precision_ge_85"]+=int(r["v3_scope_precision"]>=.85)
            metrics["lead_recovered"]+=int(r["lead_recovered"])
            metrics["lead_missing_from_baseline"]+=int(r["lead_missing_from_baseline"])
            metrics["v2_usable"]+=int(r["v2_usable"])
            if r["v2_baseline_retention"] is not None and r["v2_baseline_retention"]<.8: metrics["v2_review_loss"]+=1
            if r["v2_candidate_retention"] is not None and r["v2_candidate_retention"]<.8: metrics["v2_review_addition"]+=1
            if r["block_types"].get("li"): metrics["with_lists"]+=1
            if r["block_types"].get("tr"): metrics["with_table_rows"]+=1
            if r["block_types"].get("blockquote"): metrics["with_quotes"]+=1
            a,b=r["baseline_usable"],r["candidate_usable"]
            pairs[{(True,True):"both_usable",(True,False):"baseline_only",(False,True):"candidate_only",(False,False):"neither_usable"}[(a,b)]]+=1
            if a and b and r["baseline_token_retention"] is not None and r["baseline_token_retention"]<.8: pairs["review_baseline_loss"]+=1
            if a and b and r["candidate_token_retention"] is not None and r["candidate_token_retention"]<.8: pairs["review_candidate_addition"]+=1
    except (ValueError, OSError) as e:
        s=str(e)
        statuses[s if s.startswith("http_") or s in {"network","robots denied or unavailable","crawl delay exceeds experiment limit"} else "source_error"]+=1
    except Exception:
        statuses["source_parse_error"]+=1
    report.update(statuses=dict(statuses),methods=dict(methods),pairs=dict(pairs),metrics=dict(metrics),block_counts=dict(block_counts),scope_tags=dict(scope_tags),scope_patterns=dict(scope_patterns.most_common(20)),v3_statuses=dict(v3_statuses),date_evidence=dict(date_evidence),request_count=client.calls,seconds=round(time.monotonic()-started,2))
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
    p.add_argument("--sample-seed",default="")
    p.add_argument("--baseline-file",help="authorized local article_text.py only; never upload private code")
    args=p.parse_args()
    if not 1<=args.sample<=25: p.error("sample must be 1..25")
    baseline=load_private_baseline(args.baseline_file) if args.baseline_file else None
    print(json.dumps(run(args.source,args.sample,baseline,args.sample_seed),ensure_ascii=False,indent=2))
if __name__=="__main__": main()
