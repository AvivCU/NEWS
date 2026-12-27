"""Local-only cross-source research. No credentials, writes to CRM or network."""
import csv, gzip, json, re, argparse, unicodedata
from collections import defaultdict, Counter
from datetime import date, timedelta
from pathlib import Path

def norm(s):
    s=unicodedata.normalize('NFKC',str(s or '')).lower()
    s=re.sub(r'[^a-z0-9א-ת ]','',s)
    return re.sub(r'\s+',' ',re.sub(r'\s+בעמ\s*$','',s)).strip()

def valid(h):
    h=str(h or '')
    return bool(re.fullmatch('5[0-9]{8}',h)) and sum((int(c)*(1+i%2)-1)%9+1 if c!='0' else 0 for i,c in enumerate(h))%10==0

def rows(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        yield from csv.DictReader(f)

def read(path):
    with (gzip.open if path.suffix=='.gz' else open)(path,'rt',encoding='utf-8-sig') as f:
        return json.load(f)

def day(x):
    x=str(x or '')[:10]
    try:return date.fromisoformat('-'.join(x.split('/')[::-1]) if '/' in x else x).isoformat()
    except ValueError:return ''

def gtin(s):
    return len(s) in (8,12,13,14) and s.isascii() and s.isdigit() and sum(int(c)*(1 if i%2==0 else 3) for i,c in enumerate(s[::-1]))%10==0

def money(s):
    try:return float(str(s).replace(',',''))
    except ValueError:return 0

def index(data,cut):
    latest=data/'latest'
    state=data/'state'
    names=defaultdict(set)
    labels={}
    facts=set()
    def add(src,name,h='',d='',ref='',detail='',amount='',observed=''):
        n=norm(name)
        h=str(h or '').strip()
        d=day(d)
        if d>cut or day(observed)>cut:return
        if not valid(h):h=''
        if not n or not re.search('[a-zא-ת]',n):return
        if not h and (len(n)<5 or n in {'עירונית','אחזקות','השקעות','לא ידוע','לא רלוונטי'}):return
        if h:
            names[n].add(h)
            labels[h]=name
        if n:labels[n]=name
        facts.add((src,n,h,d,str(ref),str(detail),str(amount),day(observed)))
    for r in rows(latest/'registrar_changes_90d_all.csv'):
        add('registry',r['company_name'],r['company_number'],r['change_date'],r['change_code'],r['label'])
    for r in rows(latest/'registrar_public_companies.csv'):
        add('public',r['company_name'],r['company_number'])
    for r in rows(state/'mr_exemptions_all.csv'):
        txt=' '.join(r[k] for k in ('reason','title','list_title'))
        add('exemption',r['supplier'],r['company_number'],r['published'],r['id'],txt[:280],r['amount'],r['read'])
    orders=defaultdict(list)
    for r in rows(latest/'obudget_contracts_large.csv'):
        if r['order_id']:orders[r['order_id']].append(r)
    for k,group in orders.items():
        if len(group)!=1:continue  # duplicate order ids have ambiguous allocations
        r=group[0]
        if not valid(r['entity_id']) or not day(r['order_date']):continue
        if not re.search('[a-zA-Zא-ת]', json.loads(r['supplier_name'])[0]):continue
        if money(r['volume'])==int(r['entity_id']):continue
        add('order',json.loads(r['supplier_name'])[0],r['entity_id'],r['order_date'],k,r['executed'],r['volume'])
    for r in rows(latest/'rmi_winners_agg.csv'):
        if re.search('בע.?מ|שותפות',r['winner']):
            add('land',r['winner'],'',r['committee_date'],r['tender_id'],r['city_name'],r['total_cost'])
    for r in read(state/'regulatory/contractors.json.gz').values():
        if valid(r['MISPAR_YESHUT']):add('contractor',r['SHEM_YESHUT'],r['MISPAR_YESHUT'],'',r['MISPAR_KABLAN'])
    for key in read(state/'regulatory/environment.json.gz'):
        parts=key.split('|')
        if len(parts)>=3 and 'בעמ' in norm(parts[2]+' x'):add('permit',parts[2],'','',parts[0],parts[1])
    for kind in ['manufacturers','importers']:
        for k,r in read(state/('food_watch/'+kind+'.json'))['records'].items():
            add(kind,r.get('name'),r.get('hp'),'',k,r.get('city',''))
    for r in map(json.loads,open(state/'regulatory_events.jsonl',encoding='utf8')):
        if r['type']=='gazette_merger':
            for n in r['new']['parties']:add('merger',n,'',r['event_date'],r['key'],' | '.join(r['new']['parties']),observed=r['detected'])
        elif r['type'] in ('class_up','branch_added','recognized','contractor_new'):
            add('contractor_change',r['company'],r['hp'],r.get('event_date') or r['detected'],r['key'],r['type'],observed=r['detected'])
    developers=read(state/'mavat_developers.json')
    for r in map(json.loads,open(state/'xplan_events.jsonl',encoding='utf8')):
        dev=developers.get(r['plan_number'],{})
        if r['type']=='changed' and dev.get('private') and dev.get('status')=='ok':
            for n in dev['companies']:add('plan',n,'',r['observed_at'],r['plan_number'],'review role',observed=max(dev['checked'],r['observed_at'][:10]))
    bdi={}
    for r in rows(data/'bdi/bdi_rows.csv'):
        owner=json.loads(r['columns_json']).get('בעלות עיקרית','')
        if not owner or len(norm(owner))<5 or int(r['year'])>int(cut[:4]):continue
        if r['year']>bdi.get(norm(r['name']),{}).get('year',''):
            bdi[norm(r['name'])]=dict(r,owner=owner)
    for r in bdi.values():add('ownership',r['name'],'','',r['url'],r['year']+' '+r['owner'])
    return names,labels,facts

def news(data,cut):
    seen=set()
    patterns={'grant_press':'מענק.{0,50}(מפעל|השקע|תעשיי)|רשות ההשקעות',
              'management_press':'מונה למנכ|מונתה למנכ|מינוי.{0,10}מנכ|מנכ.ל.{0,30}(פורש|התפטר|יסיים)',
              'brand_press':'מותג חדש|זיכיון בלעדי|יבוא בלעדי|סימן מסחר',
              'deal_press':'רכישת|רכשה את|מיזוג|רוכשת את|רכשה [0-9]+%',
              'expansion_press':'הקמת מפעל|מרכז לוגיסטי|מרלו.ג|הרחבת המפעל|מפעל חדש'}
    for path in sorted((data/'seen').glob('*.gz')):
        observed=path.name[:10]
        if observed>cut:continue
        for r in map(json.loads,gzip.open(path,'rt',encoding='utf8')):
            title=r.get('t') or ''
            if not title or title in seen:continue
            seen.add(title)
            for kind,pattern in patterns.items():
                if re.search(pattern,title):
                    yield kind,title,r.get('l',''),observed,day(r.get('d'))
    
def link(data,extra,cut):
    names,labels,facts=index(data,cut)
    path=extra/'events.csv'
    if path.exists():
        for r in rows(path):
            if r['source'] not in 'allocation grant ownership management trademark product price plant site charge maya_deal maya_supplier registry order exemption public merger plan contractor land permit importers manufacturers contractor_change'.split():raise ValueError('Unknown source')
            h=r['hp'].strip()
            if (not valid(h) and not (r['source']=='maya_deal' and r['detail'].startswith('merger:') and len(norm(r['name']))>=8)) or not r['ref'] or not day(r['observed']):raise ValueError('Missing verified input '+str(r))
            if day(r['observed'])>cut or day(r['date'])>cut:continue
            n=norm(r['name'])
            labels[h or n]=r['name']
            if n and h:names[n].add(h)
            facts.add((r['source'],n,h,day(r['date']),r['ref'],r['detail'],r['amount'],day(r['observed'])))
    groups=defaultdict(list)
    tokens=defaultdict(set)
    for s,n,h,d,k,t,v,o in sorted(facts):
        key=h or (next(iter(names[n])) if len(names[n])==1 else 'n:'+n)
        if not h and len(names[n])>1:continue
        groups[key].append((s,d,k,t,v,'id' if h else 'name',o))
        if len(n)>=9 and len(n.split())>=2 and len(names[n])<2:tokens[n.split()[0]].add((n,key))
    mentions=Counter()
    for s,title,url,o,d in news(data,cut):
        mentions[s]+=1
        phrase=' '+norm(title)+' '
        for w in set(phrase.split()):
            for n,key in tokens[w]:
                if ' '+n+' ' in phrase:groups[key].append((s,d,url,title,'','title',o))
    return groups,labels,mentions

def signals(g):
    by=defaultdict(list)
    for row in g:by[row[0]].append(row)
    def reg(term):return [r for r in by['registry'] if term in r[3]]
    def emit(i,left,right):
        if left and right:yield i,list(dict.fromkeys(left+right))
    business=by['land']+by['exemption']+by['order']+by['plan']+by['contractor_change']
    for a in reg('רישום שעבוד')+by['charge']:
        if a[1]:
            yield from emit(1,[a],[b for b in business if b[1] and abs((date.fromisoformat(a[1])-date.fromisoformat(b[1])).days)<=90])
    yield from emit(2,by['ownership'],business+by['merger'])
    for a in by['merger']:
        yield from emit(3,[a],[b for b in by['maya_deal'] if b[3]==a[2]])
    land=[r for r in by['exemption'] if re.search('הקצאת קרקע|מקרקעין גובלים|הרחבת מפעל',r[3])]
    yield from emit(4,land+by['allocation'],by['permit']+by['manufacturers']+by['plant'])
    for r in by['product']:
        yield from emit(5,[r],[p for p in by['price'] if gtin(p[3]) and p[3]==r[3] and p[2]!=r[2]])
    yield from emit(6,by['exemption'],[r for r in by['order'] if money(r[3])>0])
    yield from emit(7,by['contractor'],by['site']+by['plan']+by['land'])
    yield from emit(8,by['permit']+by['plant'],by['plan']+by['land']+by['manufacturers'])
    yield from emit(9,by['grant']+by['grant_press'],by['manufacturers']+by['permit']+business)
    if 'public' not in by:
        yield from emit(10,by['maya_supplier'],business+by['ownership']+by['merger']+by['manufacturers']+by['importers'])
    yield from emit(11,by['trademark']+by['brand_press'],by['importers']+by['product'])
    for a in by['management']+by['management_press']:
        if a[1]:
            yield from emit(12,[a],[r for r in reg('מניות')+reg('מיזוג')+by['merger'] if r[1] and abs((date.fromisoformat(a[1])-date.fromisoformat(r[1])).days)<=90])

def run(data,extra,cut,out):
    out.mkdir(exist_ok=True,parents=True)
    groups,labels,mentions=link(data,extra,cut)
    matches=[]; evidence=[];multi=[];freq=Counter();trials=[];cohort=set()
    research=[]
    for key,g in sorted(groups.items()):
        name=labels.get(key.removeprefix('n:'),key)
        flags=set(r[0] for r in g)
        public='public' in flags
        freq.update(flags)
        recent=[r for r in g if r[1] and 0<=(date.fromisoformat(cut)-date.fromisoformat(r[1])).days<90 and r[0] in ('land','exemption','registry','plan','contractor_change','merger','order','grant','management')]
        if len(recent)>=2 and len({r[0] for r in recent})>=2 and not public and key.startswith(('51','52')):
            research.append([key,name,len(recent),len(set(r[0] for r in recent)),','.join(sorted({r[0] for r in recent})),max(r[1] for r in recent),all(r[5]=='id' for r in recent)])
        ids=set()
        merged=defaultdict(list)
        for i,rset in signals(g):merged[i].extend(rset)
        for i,rset in merged.items():
            rs=list(dict.fromkeys(rset))
            if i in ids:continue
            ids.add(i)
            mode='id' if all(r[5]=='id' for r in rs) else 'review'
            matches.append([i,key,name,mode,public,len(rs),','.join(sorted({r[0] for r in rs})),max(r[1] for r in rs)])
            for r in rs:evidence.append([i,key,name,*r])
        if len(ids)>1:multi.append([key,name,public,len(ids),','.join(map(str,sorted(ids)))])
    if (extra/'outcomes.csv').exists():
        for r in rows(extra/'outcomes.csv'):
            h=r['hp'];anchor=day(r['anchor'])
            if not valid(h) or not anchor or anchor>cut or r['meeting'] not in ('0','1'):raise ValueError('Invalid cohort')
            if (h,anchor) in cohort:raise ValueError('duplicate outcome')
            cohort.add((h,anchor))
            for window in [30,90,180]:
                start=(date.fromisoformat(anchor)-timedelta(days=window)).isoformat()
                past=[a for a in groups[h] if a[5]=='id' and start<=a[6]<anchor and start<=a[1]<anchor]
                triggered={i for i,_ in signals(past)}
                for i in range(1,13):trials.append([h,anchor,r['meeting'],window,i,int(i in triggered),len(past)])
    counts=Counter(r[0] for r in matches)
    summaries=[]
    for i in range(1,13):
        data_i=[r for r in matches if r[0]==i]
        summaries.append([i,counts[i],sum(r[3]=='id' for r in data_i),sum(r[4] for r in data_i),sum(r[1] not in {x[0] for x in multi} for r in data_i)])
    metrics=[]
    for window in [30,90,180]:
        for i in range(1,13):
            cohort_rows=[r for r in trials if r[3:5]==[window,i] and r[-1]]
            a=[int(r[2]) for r in cohort_rows if r[5]]
            b=[int(r[2]) for r in cohort_rows if not r[5]]
            if cohort_rows:metrics.append([window,i,len(a),sum(a),len(b),sum(b),sum(a)/len(a)-sum(b)/len(b) if a and b else ''])
    for file,header,body in [
        ('recent','key name rows families sources last id_only',research),
        ('metrics','days signal exposed meetings_exposed control meetings_control difference',metrics),
        ('ledger','key name source date reference detail amount method observed',([k,labels.get(k.removeprefix('n:'),k),*r] for k,g in groups.items() for r in g)),
        ('summary','signal matched id_only public only_signal',summaries),
        ('matches','signal key name method public rows sources latest',matches),
        ('evidence','signal key name source date reference detail amount method observed',evidence),
        ('overlap','key name public count signals',multi),
        ('prior','hp anchor meeting window signal triggered available',trials),
        ('coverage','source entities',sorted(freq.items())),
        ('press','topic titles',sorted(mentions.items()))]:
        with (out/(file+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f);w.writerow(header.split())
            for row in body:w.writerow(["'"+x if isinstance(x,str) and x.lstrip().startswith(('=','+','-','@')) else x for x in row])
    print('Entities',len(groups),'Matched',len({r[1] for r in matches}),'Overlap',len(multi))
    print('Cohort supplied:',(extra/'outcomes.csv').exists())
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('data',type=Path);p.add_argument('extra',type=Path)
    p.add_argument('cutoff',type=date.fromisoformat);p.add_argument('out',type=Path)
    a=p.parse_args();run(a.data,a.extra,a.cutoff.isoformat(),a.out)
