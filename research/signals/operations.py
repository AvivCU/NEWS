"""Private, repeatable evidence run. No board writes."""
import argparse, csv, gzip, hashlib, html, json, os, re, subprocess, tempfile, time
from collections import defaultdict
from datetime import date,timedelta
from pathlib import Path
from xml.etree import ElementTree as ET
from decimal import Decimal
from urllib.parse import urlsplit
from signals import rows, read, gtin, valid, day, norm
from four_trials import charges,research
from pilot_checks import check
from validate import write

INDEX='https://prices.shufersal.co.il/FileObject/UpdateCategory?catID=2&storeId=0&page=1'
MAYA=r'https://mayafiles\.tase\.co\.il/(?:rpdf|rhtm)/\d+-\d+/[PH]\d+(?:-\d+)?\.(?:pdf|htm)'
PRICE=r'https://pricesprodpublic\.blob\.core\.windows\.net/pricefull/PriceFull[0-9-]+\.gz\?[^"\s<>]+'

def fetch(url,target):
    if url!=INDEX and not re.fullmatch(MAYA+'|'+PRICE,url,re.I):
        raise ValueError('Unapproved source')
    time.sleep(1)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        f=Path(tmp)/'transfer'
        result=subprocess.run(['curl','-q','--silent','--fail','--max-time','100',
              '--max-filesize','75000000','-w','%{http_code}','-o',str(f),'--',url],text=True,capture_output=True)
        code=result.stdout if not result.returncode else 'failed'
        if code!='200' or not f.stat().st_size:raise ValueError('Source unavailable')
        if target.suffix=='.gz' and not f.open('rb').read(2)==b'\x1f\x8b':raise ValueError('Bad archive')
        if target.suffix=='.pdf' and not f.open('rb').read(5)==b'%PDF-':raise ValueError('Bad PDF')
        os.replace(f,target)

def manifest(inp):
    urls={r['url'].split('#')[0] for k in ('deal_inputs','suppliers') for r in rows(inp/(k+'.csv'))}
    extra=inp/'filings.txt'
    if extra.exists():urls.update(x.strip() for x in extra.read_text().splitlines() if x.strip())
    if not urls or any(not re.fullmatch(MAYA,u,re.I) for u in urls):raise ValueError('Invalid filing')
    result={u.split('/')[-1]:u for u in sorted(urls)}
    if len(result)!=len(urls):raise ValueError('Document collision')
    return result

def sync(cache,docs):
    for key,url in docs.items():
        if not (cache/key).exists():fetch(url,cache/key)
    fetch(INDEX,cache/'index.html')
    links=dict.fromkeys(html.unescape(x) for x in re.findall(PRICE,(cache/'index.html').read_text(encoding='utf8')))
    if not links:raise ValueError('Empty price index')
    selected=list(links)[:8]
    if len(selected)<8:raise ValueError('Incomplete price listing')
    for url in selected:
        target=cache/Path(urlsplit(url).path).name
        if not target.exists():fetch(url,target)

def sale_recent(value,cut):
    d=day(value)
    return bool(d and 0 <= (cut-date.fromisoformat(d)).days < 30)

def inventory(file,cut):
    with gzip.open(file) as stream:raw=stream.read(90000001)
    if len(raw)>90000000 or b'<!DOCTYPE' in raw.upper():raise ValueError('Invalid XML')
    root=ET.fromstring(raw)
    store=root.findtext('StoreID')
    if not store or root.findtext('ChainID')!='7290027600007' or file.name.split('-')[2]!=store:
        raise ValueError('Store mismatch')
    found={}
    for item in root.iter('Item'):
        code=item.findtext('ItemCode','').strip()
        if not gtin(code):continue
        price=Decimal(item.findtext('ItemPrice','0'))
        if not price.is_finite() or price<=0:continue
        value=(item.findtext('ManufactureName','').strip(),item.findtext('ItemName',''),
               price,day(item.findtext('LastSaleDateTime')))
        if code in found and found[code]!=value:raise ValueError('Inconsistent store row')
        found[code]=value
    if not found:raise ValueError('No valid products')
    return store,found

def panel(cache,data,inp,out,cut):
    branches={}; products=defaultdict(list)
    for f in sorted(cache.glob('PriceFull*-'+cut.strftime('%Y%m%d')+'-*.gz')):
        branches[f.name.split('-')[2]]=f
    if len(branches)<8:raise ValueError('Fewer than eight stores for requested day')
    for f in branches.values():
        s,items=inventory(f,cut)
        for code,(name,title,price,last) in items.items():
            products[code].append((name,title,price,last,s))
    reg=defaultdict(set)
    for group in ('manufacturers','importers'):
        for row in read(data/'state/food_watch'/(group+'.json'))['records'].values():
            n=norm(row.get('name'))
            if len(n)>=4:reg[n].add((group,row.get('hp','')))
    makers=defaultdict(lambda:[set(),set(),set(),set()])
    panel_rows=[]
    for code,values in sorted(products.items()):
        names={norm(x[0]) for x in values}
        maker=next(iter(names)) if len(names)==1 else ''
        prices=[x[2] for x in values]
        fresh=[x[4] for x in values if sale_recent(x[3],cut)]
        panel_rows.append([code,values[0][1],maker,len(values),len(fresh),min(prices),max(prices),max(x[3] for x in values),','.join(x[4] for x in values)])
        if maker:
            a,b,c,d=makers[maker];a.add(code);b.update(x[4] for x in values)
            if fresh:c.add(code);d.update(fresh)
    write(out,'panel','barcode product label stores recent_stores min_price max_price last_reported store_ids',panel_rows)
    links=[]
    for n,(a,b,c,d) in makers.items():
        if n not in reg:continue
        ids={h for g,h in reg[n] if valid(h)}
        links.append([n,len(a),len(b),len(c),len(d),'|'.join(sorted({g for g,h in reg[n]})),len(ids)])
    write(out,'food_review','label codes stores recent_codes recent_stores registries hp_count',sorted(links,key=lambda x:(-x[4],-x[3],x[0])))
    sample={r['barcode'] for r in rows(inp/'codes.csv')}
    write(out,'sample','barcode branches',[[k,len(products.get(k,[]))] for k in sorted(sample)])
    return dict(stores=len(branches),codes=len(panel_rows),observations=sum(r[3] for r in panel_rows),
                recent=sum(bool(r[4]) for r in panel_rows),sample_hits=len(sample.intersection(products)),
                labels=len(makers),registry_labels=len(links),unique_id_options=sum(x[6]==1 for x in links),broad_recent=sum(x[4]>=5 and x[3]>=3 for x in links),
                varying=sum(x[5]!=x[6] for x in panel_rows),multi=sum(x[3]>1 for x in panel_rows))

def clean(s):
    s=re.sub('[\u200e\u200f\u202a-\u202e]',' ',s)
    s=re.sub(r'(?<=[a-zA-Z])(?=[א-ת])|(?<=[א-ת])(?=[a-zA-Z])',' ',s)
    return re.sub(r'\s+',' ',re.sub('[^א-תa-z0-9 ]','',re.sub(r'\s+',' ',s.lower().replace('ð','נ')))).strip()

def pages(f):
    if f.suffix.lower()=='.htm':
        raw=f.read_bytes()
        t=raw.decode('cp1255' if b'1255' in raw[:4000] else 'utf8',errors='replace')
        text=html.unescape(re.sub('<[^>]+>',' ',t))
    else:
        text=subprocess.check_output(['pdftotext','-layout',str(f),'-'],timeout=90,stderr=subprocess.DEVNULL).decode()
    if len(clean(text))<100:raise ValueError('No text: '+f.name)
    return [clean(t) for t in text.split('\f')]

def party(p):
    tokens=norm(p).split()
    return ' '.join(tokens[:2]) if len(tokens)>1 and tokens[:2]!=['שותפות','מוגבלת'] else ''

def listed(key,text):
    return bool(key and key in text and re.search(r'(?:^| )(?:[במלושה]|ומ)?'+re.escape(key)+r'(?= |$)',text))

def listed_loose(key,text):
    if listed(key,text):
        return True
    compact=lambda s: re.sub(r'(?<=\S) (?=\S)','',s)
    return len(key)>=7 and compact(key) in compact(text)

def supplier_match(n,t):
    if not listed(n,t):return False
    if n in {'נטו','יש','יחד','כלל'}:
        return listed('קבוצת '+n,t) or listed(n+' אחזקות',t)
    return len(n)>3 or t.count(n)>=2 or listed('קבוצת '+n,t)

def scan(cache,docs,inp,out,data):
    directory=defaultdict(set)
    for k in ('manufacturers','importers'):
        for r in read(data/('state/food_watch/'+k+'.json'))['records'].values():
            n=norm(r.get('name'))
            if len(n)>=7 and len(n.split())>=2:directory[n.split()[0]].add(n)
    discovery=set()
    cases={r['case']:[party(x) for x in r['parties'].split(' + ')] for r in rows(out/'case_review.csv')}
    aliases=defaultdict(set)
    if (inp/'aliases.csv').exists():
        for r in rows(inp/'aliases.csv'):
            if r['case'] in cases and norm(r['alias']):aliases[r['case'],norm(r['key'])].add(norm(r['alias']))
    supplier={norm(r['supplier']) for r in rows(inp/'suppliers.csv') if 'ולא ספק' not in r['role']}
    offer=re.compile('ספקים|ספק יחיד|ספק מהותי|מספקת|הסכם הפצה|תלות בספק|רכישות מ|הסכם אספקה')
    deal=re.compile('רכיש|מיזוג|עסקה|השלמ|מניות|השקע|זיכרון דברים')
    signals=[];links=[];unknown=[];found=set();pairs=set();total=0
    for key,url in docs.items():
        for i,t in enumerate(pages(cache/key),1):
            if not t:continue
            total+=1
            if deal.search(t):
                for case,keys in cases.items():
                    if len(set(keys))>=2 and all(x and any(listed_loose(q,t) for q in aliases[case,x]|{x}) for x in keys):
                        signals.append([case,' + '.join(keys),url,i]);found.add((case,url,i))
            cue=offer.search(t)
            if cue:
                for word in set(t.split()):
                    for token in (word,word[1:] if word[:1] in 'במלושה' else ''):
                        for candidate in directory.get(token,()):
                            if candidate not in supplier and listed(candidate,t):
                                discovery.add((candidate,url,i))
                names=[n for n in sorted(supplier) if supplier_match(n,t)]
                for n in names:
                    links.append([n,cue[0],url,i]);pairs.add((n,url,i))
                if not names and re.search('ספק יחיד|ספקים מהותיים|תלות בספק',t):
                    unknown.append([url,i,cue[0]])
    write(out,'discovery','label document page',sorted(discovery))
    write(out,'deal_suggestions','case names document page',signals)
    write(out,'supplier_suggestions','name cue document page',links)
    write(out,'unnamed_review','document page cue',unknown)
    validation=[]
    for k,field,obs in [('deal_inputs','case',found),('suppliers','supplier',pairs)]:
        for r in rows(inp/(k+'.csv')):
            if 'ולא ספק' in r.get('role',''):continue
            url,_,p=r['url'].partition('#page=')
            target=r[field] if field=='case' else norm(r[field])
            validation.append([field,target,url,int(p or 1),int((target,url,int(p or 1)) in obs)])
    write(out,'recall','kind target document page hit',validation)
    return dict(discovery=len(discovery),documents=len(docs),pages=total,deal_pages=len(signals),supplier_pages=len(links),
                unknown=len(unknown),deal_hits=sum(x[-1] for x in validation if x[0]=='case'),
                supplier_hits=sum(x[-1] for x in validation if x[0]=='supplier'))

def additional(data,out,cut):
    reg=defaultdict(set)
    for r in rows(out/'charges.csv'):reg[r['hp']].add(date.fromisoformat(r['date']))
    hits=set()
    def consider(h,d,ref,src):
        if h in reg and day(d) and day(d)<=cut and any(abs((date.fromisoformat(day(d))-x).days)<=90 for x in reg[h]):
            hits.add((h,src,ref,day(d)))
    for r in rows(data/'latest/obudget_contracts_large.csv'):
        consider(r['entity_id'],r['order_date'],r['order_id'],'orders')
    with (data/'state/public_awards_events.jsonl').open(encoding='utf8') as f:
        for r in map(json.loads,f):
            if day(r.get('first_seen')) and day(r['first_seen'])<=cut:
                consider(r['hp'],r['date'],r['event_id'],'awards')
    write(out,'extra_charge','hp source reference date',sorted(hits))
    base={r['hp'] for r in rows(out/'charge_trace.csv') if r['type']!='same_register' and abs(int(r['gap_date']))<=90}
    return dict(original=len(base),extra=len({x[0] for x in hits}-base),population=len(reg))

def run(data,inp,cache,root,cut,online):
    for folder in (cache,root):
        if any((p/'.git').exists() for p in (folder.resolve(),*folder.resolve().parents)):
            raise ValueError('Use a private folder outside git')
        folder.mkdir(parents=True,exist_ok=True,mode=0o700)
    docs=manifest(inp)
    if online:sync(cache,docs)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        out=Path(tmp)
        charges(data,cut.isoformat(),out)
        research(data,inp,out)
        check(inp,out)
        metrics=additional(data,out,cut.isoformat())
        metrics.update(panel(cache,data,inp,out,cut))
        metrics.update(scan(cache,docs,inp,out,data))
        metrics['cut']=cut.isoformat()
        if not metrics['population'] or not metrics['pages']:raise ValueError('Missing coverage')
        files=[cache/k for k in docs]+sorted(cache.glob('PriceFull*-'+cut.strftime('%Y%m%d')+'-*.gz'))
        write(out,'provenance','file sha256',[[f.name,hashlib.sha256(f.read_bytes()).hexdigest()] for f in files])
        (out/'summary.json').write_text(json.dumps(metrics,indent=2),encoding='utf8')
        digest=hashlib.sha256()
        for f in sorted(out.iterdir()):digest.update(f.read_bytes())
        name=cut.isoformat()+'-'+digest.hexdigest()[:16]
        if not (root/name).exists():os.replace(out,root/name)
        with tempfile.NamedTemporaryFile(mode='w',dir=root,delete=False) as pointer:pointer.write(name)
        os.replace(pointer.name,root/'LATEST')
        print(name,metrics)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('data','inputs','cache','output'):p.add_argument(k,type=Path)
    p.add_argument('--cut',type=date.fromisoformat,required=True)
    p.add_argument('--online',action='store_true')
    a=p.parse_args()
    run(a.data,a.inputs,a.cache,a.output,a.cut,a.online)
