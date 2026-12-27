"""Offline tests on dated exports. Review data stays outside git."""
import argparse, json, collections, csv, re
from pathlib import Path
from datetime import date
from signals import read,rows,valid,day,money,gtin,norm
from validate import write

def difference(a,b):
    return (date.fromisoformat(a)-date.fromisoformat(b)).days

def charges(data,cut,out):
    S=data/'state';L=data/'latest'
    seen=read(S/'registrar_seen.json')['first_seen']
    public={r['company_number'] for r in rows(L/'registrar_public_companies.csv')}
    co=collections.defaultdict(set); names={}; reg=collections.defaultdict(set)
    for r in rows(L/'registrar_changes_90d_all.csv'):
        h=r['company_number'];d=day(r['change_date']);c=r['change_code']
        if not valid(h) or h in public or not d or d>cut:continue
        first=seen.get('|'.join([h,d,c]),'')
        if not first or first>cut:continue
        names[h]=r['company_name']
        if c=='68':reg[h].add((d,first))
        if c in ('70','3','2','22030'):co[h].add(('same_register',c,d,'',r['label']))
    for r in rows(S/'mr_exemptions_all.csv'):
        if day(r['read'])<=cut:
            co[r['company_number']].add(('exemption',r['id'],day(r['published']),r['amount'],r['publisher']))
    for r in map(json.loads,(S/'regulatory_events.jsonl').open(encoding='utf8')):
        if r['type'] in ('contractor_new','class_up','branch_added','recognized') and r['detected']<=cut:
            co[r['hp']].add(('contractor',r['event_id'],day(r['event_date'] or r['detected']),'',r['type']))
    for kind in ('tenders','exemptions'):
        source=read(S/('procurement/'+kind+'.json.gz'))
        for ref,r in source['items'].items():
            wh={i[0] for i in r.get('w',[]) if i}
            for h,v,ccy,start,end in r.get('f',[]):
                if h in reg and h in wh and ccy=='ILS' and money(v)>0 and day(start) and start<=cut:
                    co[h].add(('archive_'+kind,ref,day(start),v,' / '.join(r['s'])))
        del source
    hits=[]; window=collections.defaultdict(set); lag=[]
    for h,pairs in reg.items():
        for d,t in sorted(pairs):
            lag.append([h,names[h],d,t,difference(t,d)])
            for src,ref,b,v,desc in sorted(co[h]):
                if not b or b>cut:continue
                distances=[difference(b,u) for u in (d,t)]
                if min(map(abs,distances))>90:continue
                hits.append([h,names[h],d,t,src,ref,b,v,desc,*distances])
                for basis,gap in zip(['register_date','first_seen'],distances):
                    for days in (30,60,90):
                        if abs(gap)<=days:
                            window[basis,days,src].add(h)
                            if src!='same_register':
                                window[basis,days,'independent'].add(h)
                                if money(v)>=1_000_000:window[basis,days,'at_least_1m'].add(h)
    write(out,'charges','hp name date first_seen lag',lag)
    write(out,'charge_trace','hp name date first_seen type ref other_date amount detail gap_date gap_seen',hits)
    write(out,'windows','basis days source firms population',[[b,d,s,len(window[b,d,s]),len(reg)] for b in ['register_date','first_seen'] for d in (30,60,90) for s in ['same_register','contractor','exemption','archive_exemptions','archive_tenders','independent','at_least_1m']])

def products(codes,offers):
    index=collections.defaultdict(set)
    for r in offers:
        k=r['barcode']
        if gtin(k) and r['url'].startswith('https://'):
            index[k].add((r['url'],r['status'],r['price']))
    for c in sorted(set(codes)):
        if not gtin(c):yield [c,'invalid','',''];continue
        for url,state,price in sorted(index[c] or {('','not_observed','')}):
            yield [c,state,price,url]

def research(data,private,out):
    cases={r['new']['case']:r['company'] for r in map(json.loads,(data/'state/regulatory_events.jsonl').open(encoding='utf8')) if r['type']=='gazette_merger'}
    linked={}
    for r in rows(private/'deal_inputs.csv'):
        if r['case'] not in cases or not r['url'].startswith('https://mayafiles.tase.co.il/'):raise ValueError('bad case or reference')
        if r['case'] in linked:raise ValueError('duplicate case')
        linked[r['case']]=[r[k] for k in ('status','event','stake','ils_m','url')]
    write(out,'case_review','case parties status event stake ils_m url',[[k,parties,*linked.get(k,['unresolved','','','',''])] for k,parties in cases.items()])
    write(out,'product_check','barcode status price url',products([r['barcode'] for r in rows(private/'codes.csv')],rows(private/'offers.csv')))
    names=collections.defaultdict(set)
    from signals import index
    ids,_,facts=index(data,'9999-12-31')
    for s,n,*rest in facts:names[n].add(s)
    suppliers=[]
    for r in rows(private/'suppliers.csv'):
        n=norm(r['supplier'])
        suppliers.append([*r.values(),'|'.join(sorted(names[n])),next(iter(ids[n])) if len(ids[n])==1 else ''])
    write(out,'supplier_review','reporter customer supplier year role metric url sources possible_hp',suppliers)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ['data','private','output']:p.add_argument(name,type=Path)
    p.add_argument('--cut',required=True,type=date.fromisoformat)
    a=p.parse_args()
    if any((d/'.git/HEAD').is_file() for d in [a.output.resolve(),*a.output.resolve().parents]):raise ValueError('private output required')
    a.output.mkdir(parents=True,exist_ok=True)
    charges(a.data,a.cut.isoformat(),a.output)
    research(a.data,a.private,a.output)
