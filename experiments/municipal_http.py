"""Public HTTPS GET client, with bounded, same-site redirects and fail-closed robots checks."""
import time
from urllib import parse as up,request as ur, error as ue,robotparser as rp
UA="MunicipalCoverageResearch/1.0"
class NoRedirect(ur.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
def site(u):return (up.urlsplit(u).hostname or "").lower().removeprefix("www.")
def ascii_url(u):
    p=up.urlsplit(u)
    return up.urlunsplit((p.scheme,p.netloc,up.quote(p.path,safe="/%:@!$&'()*+,;=-._~"),up.quote(p.query,safe="=&%/:?+;,@-._~"),""))
class Client:
    def __init__(self,base,budget=18):
        self.site=site(base);self.budget=budget;self.calls=0;self.rules={}
        self.opener=ur.build_opener(NoRedirect());self.last=0
    def allowed_url(self,u):
        p=up.urlsplit(u)
        return p.scheme=="https" and site(u)==self.site and not p.username and not p.password and p.port in (None,443)
    def once(self,u):
        if not self.allowed_url(u):raise ValueError("outside site")
        if self.calls>=self.budget:raise ValueError("request budget")
        self.calls+=1
        time.sleep(max(0,.6-(time.monotonic()-self.last)));self.last=time.monotonic()
        try:
            with self.opener.open(ur.Request(ascii_url(u),headers={"User-Agent":UA,"Accept-Encoding":"identity"}),timeout=8) as r:
                b=r.read(5_000_001)
                if len(b)>5_000_000:raise ValueError("size limit")
                return b,None
        except ue.HTTPError as e:
            if e.code in (301,302,303,307,308) and e.headers.get("Location"):
                return None,up.urljoin(u,e.headers["Location"])
            raise ValueError("http_"+str(e.code)) from None
        except (ue.URLError,OSError,TimeoutError):raise ValueError("network") from None
    def robots(self,u):
        p=up.urlsplit(u);origin=p.scheme+"://"+p.netloc
        if origin in self.rules:return self.rules[origin]
        robot=origin+"/robots.txt"
        try:
            for _ in range(4):
                b,next_url=self.once(robot)
                if not next_url:break
                if not self.allowed_url(next_url):raise ValueError("robots cross-site redirect")
                robot=next_url
            else:raise ValueError("robots redirect limit")
            text=b.decode("utf-8","replace")
            if "<html" in text[:500].lower():raise ValueError("robots non-text")
            rules=rp.RobotFileParser();rules.parse(text.splitlines())
        except ValueError as e:
            if str(e)=="http_404":rules=rp.RobotFileParser();rules.parse([])
            else:self.rules[origin]=(None,"robots_unavailable:"+str(e));return self.rules[origin]
        self.rules[origin]=(rules,None);return self.rules[origin]
    def get(self,u):
        for _ in range(4):
            if not self.allowed_url(u):raise ValueError("outside site")
            rules,error=self.robots(u)
            if not rules:raise ValueError(error)
            if not rules.can_fetch(UA,u):raise ValueError("robots_disallowed")
            delay=rules.crawl_delay(UA) or rules.crawl_delay("*") or 0
            rate=rules.request_rate(UA) or rules.request_rate("*")
            if rate and rate.requests:delay=max(delay,rate.seconds/rate.requests)
            if delay>5:raise ValueError("crawl delay exceeds pilot")
            time.sleep(max(0,delay-(time.monotonic()-self.last)))
            b,nxt=self.once(u)
            if not nxt:return b
            u=nxt
        raise ValueError("redirect limit")
