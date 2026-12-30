"""Permission-checked public HTML replay; only encrypted bytes leave the runner.

No private code or data here. No page text or URLs in logs. Local ephemeral key
never goes to GitHub. Public key is for this particular research session.
"""
import argparse, base64, gzip, hashlib, json, os, time
from pathlib import Path
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from article_extraction_lab import (SOURCES, EXTRA_FEEDS, ICE_SKIP,
    FeedRedirectClient, sample_urls, rejected, feed_entries, sitemap_entries)
from urllib.parse import urlsplit

AAD=b"NEWS-research-replay-v1"
def seal(rows,public_pem):
    pub=serialization.load_pem_public_key(public_pem)
    key=os.urandom(32); nonce=os.urandom(12)
    payload=gzip.compress(json.dumps(rows,separators=(",",":")).encode(),compresslevel=6)
    wrapped=pub.encrypt(key,padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),algorithm=hashes.SHA256(),label=None))
    enc=AESGCM(key).encrypt(nonce,payload,AAD)
    return json.dumps({"version":1,"wrapped":base64.b64encode(wrapped).decode(),"nonce":base64.b64encode(nonce).decode(),"ciphertext":base64.b64encode(enc).decode()},separators=(",",":")).encode()

def collect(source,n,seed):
    from collections import Counter
    endpoint,kind=SOURCES[source]
    client=FeedRedirectClient(endpoint,budget=n+len(EXTRA_FEEDS.get(source,()))+6)
    rows=[]; status=Counter(); discovered=0
    try:
        data=client.feed(endpoint)
        if kind=="sitemap":
            typ,entries=sitemap_entries(data)
            if typ!="urlset":raise ValueError("expected_urlset")
        elif kind=="feed":entries=feed_entries(data)
        else:raise ValueError("unsupported_source")
        for feed in EXTRA_FEEDS.get(source,()):
            time.sleep(2)
            try:entries.update(feed_entries(client.get(feed)))
            except ValueError as e:
                if str(e) in {"http_401","http_403","http_429","robots denied or unavailable"}:raise
                status["category_feed_unavailable"]+=1
            except Exception:status["category_feed_parse_error"]+=1
        urls=[u for u in entries if client.allowed_url(u) and urlsplit(u).path not in {"","/"}]
        if source=="ice":urls=[u for u in urls if not ICE_SKIP.search(urlsplit(u).path)]
        discovered=len(urls)
        for url in sample_urls(urls,n,seed):
            time.sleep(2)
            try:raw=client.get(url)
            except ValueError as e:
                why=str(e)
                status[why if why in {"http_401","http_403","http_429","http_404","robots denied or unavailable","network","response too large"} else "other_request_failure"]+=1
                if why in {"http_401","http_403","http_429","robots denied or unavailable"}:break
                continue
            why=rejected(raw)
            if why:
                status[why]+=1;break
            rows.append({"url":url,"sha256":hashlib.sha256(raw).hexdigest(),"html_b64":base64.b64encode(raw).decode()})
            status["captured"]+=1
    except ValueError as e:
        why=str(e)
        status[why if why in {"http_401","http_403","http_429","http_404","robots denied or unavailable","network","expected_urlset","unsupported_source"} else "source_error"]+=1
    except Exception:status["source_parse_error"]+=1
    return rows,{"source":source,"discovered":discovered,"captured":len(rows),"statuses":dict(status),"requests":client.calls}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--source",choices=("ice","nadlancenter","ynet","maariv","news08","tlvonline","c1news","zman_kibbutz","walla","wheel","tashtiot","pc","geektime","pnns","ashdod10","hashmalnet"),required=True)
    p.add_argument("--sample",type=int,default=12)
    p.add_argument("--seed",default="private-replay-20261230")
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if not 1<=a.sample<=15:p.error("sample 1..15")
    rows,meta=collect(a.source,a.sample,a.seed)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_bytes(seal(rows,Path(__file__).with_name("replay_public_key.pem").read_bytes()))
    print(json.dumps(meta,ensure_ascii=False))
if __name__=="__main__":main()
