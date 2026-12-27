"""Second pass: compare event IDs against a private queue snapshot, replay source vintages,
and verify order references against archived government publications. Never invokes scanner code."""
import argparse,csv,hashlib,json,gzip,re
from collections import Counter,defaultdict
from datetime import date,timedelta
from pathlib import Path
from signals import index,rows,read,norm,day,valid,money

def write(out,name,cols,records):
    with (out/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(cols.split())
        for row in records:
            w.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@')) else v for v in row])

def suffix(name):
    n=name.replace('~','"').casefold().translate(dict.fromkeys(map(ord,"\"'`׳״‘’“”„")))
    n=' '.join(re.sub(r'[^\w ]|_',' ',re.sub(r'\(\d{4}\)',' ',n)).split())
    return hashlib.sha1(n.encode()).hexdigest()[:8]

def status(q,keys,cut):
    written=[q['written'][k].get('d','') for k in keys if k in q['written']]
    known=[d for d in written if d and d<=cut]
    if known:return 'written',min(known)
    if written:return 'unknown_date',''
    for bucket in ['pending_candidates','overflow','rule_drops']:
        if set(keys)&set(q.get(bucket,{})):return bucket,''
    return 'no_event_key',''

def event_audit(data,run,cut,out):
    st=data/'state'
    q=read(st/'candidates_state.json')
    obs=read(st/'registrar_seen.json')['first_seen']
    rk=defaultdict(list)
    for e in map(json.loads,(st/'regulatory_events.jsonl').open(encoding='utf8')):
        if e['type'] in ['contractor_new','class_up','branch_added','recognized']:
            rk[e['hp'],e['key'],e['type']].append('rk:'+e['event_id'])
    landkeys=defaultdict(set)
    for r in rows(data/'latest/rmi_winners_90d.csv'):
        t=r['tender_id'];n=r['winner'].strip();h=suffix(n)
        landkeys[t,norm(n)].update([f'rmi:{t}:{h}',f'rmi:{t}:{r["complex"]}:{h}'])
    land=[]
    ids,_,_=index(data,cut)
    for r in rows(run/'land_review.csv'):
        names=[x['winner'] for x in rows(data/'latest/rmi_winners_agg.csv') if x['tender_id']==r['tender'] and money(x['total_cost'])==money(r['cost']) and ids[norm(x['winner'])]=={r['key']}]
        keys=landkeys[r['tender'],norm(names[0])] if len(names)==1 else set()
        a,b=status(q,keys,cut) if names and keys else ('unresolved','')
        land.append([*r.values(),a,b])
    write(out,'land_check','hp name date tender city cost queue written',land)
    pool={r['key']:r for r in rows(run/'review.csv')}
    records=[];counts=Counter();checks=defaultdict(list)
    for r in rows(run/'baseline/ledger.csv'):
        k=r['key'];s=r['source'];d=r['date'];ref=r['reference'];seen=r['observed']
        if s=='registry':
            seen=obs.get('|'.join([k,d,ref]),'')
            counts[d]+=1
        if k not in pool or s not in pool[k]['sources'].split(',') or not d or not 0<=(date.fromisoformat(cut)-date.fromisoformat(d)).days<90:continue
        keys={'exemption':['mr:'+ref],'contractor_change':rk[k,ref,r['detail']]}.get(s,[])
        a,b=status(q,keys,cut) if keys else ('not_comparable','')
        checks[k].append((s,a,seen))
        records.append([k,r['name'],s,d,seen,ref,r['detail'],r['amount'],a,b])
    write(out,'event_trace','hp name source effective observed reference detail amount queue written',records)
    write(out,'registry_dates','effective rows',sorted(counts.items()))
    flags=[]
    for k,v in checks.items():
        modes=set(a for s,a,t in v)
        dates=[t for s,a,t in v if t]
        stage='written' if 'written' in modes else 'unmeasured' if modes=={'not_comparable'} else 'not_in_written_keys'
        flags.append([k,pool[k]['name'],pool[k]['id_only'],stage,max(dates) if len(dates)==len(v) else '',len(v)])
    write(out,'review_check','hp name id_only queue last_observation events',flags)

def refs(cell):
    try:
        for ref in json.loads(cell):
            parts=json.loads(ref) if isinstance(ref,str) else ref
            if isinstance(parts,list) and len(parts)>1 and parts[1] in ('tenders','exemptions'):
                yield str(parts[0]),parts[1]
    except (TypeError,ValueError):return

def orders(data,out):
    orders=list(rows(data/'latest/obudget_contracts_large.csv'))
    ids=Counter(r['order_id'] for r in orders)
    pending=defaultdict(list);stats=Counter();verified=[]
    for r in orders:
        oid=r['order_id'];h=r['entity_id']
        if not oid or ids[oid]!=1:stats['ambiguous_order_rows']+=1;continue
        if not valid(h) or not day(r['order_date']) or money(r['volume'])==int(h) or not re.search('[א-תa-zA-Z]',r['supplier_name']):stats['bad_fields']+=1;continue
        keys=set(refs(r['tender_key']))
        if len(keys)!=1:stats['missing_or_multiple_reference']+=1;continue
        ref,kind=keys.pop()
        pending[kind].append((r,ref))
    for kind,items in pending.items():
        pubs=read(data/('state/procurement/'+kind+'.json.gz'))['items']
        for r,ref in items:
            h=r['entity_id']
            if ref not in pubs:stats['missing_publication']+=1;continue
            if h not in {str(x[0]) for x in pubs[ref].get('w',[]) if x}:stats['supplier_unconfirmed']+=1;continue
            stats['confirmed']+=1
            verified.append([h,r['order_id'],kind,ref,r['order_date'],r['volume'],r['executed']])
        del pubs
    assert sum(stats.values())==len(orders)
    write(out,'orders_checked','hp order type publication date volume executed',verified)
    write(out,'order_funnel','reason rows',sorted(stats.items()))

def coverage(run,out,cut):
    g=defaultdict(lambda:defaultdict(set)); current=defaultdict(set)
    for r in rows(run/'baseline/ledger.csv'):
        k=r['key'];src=r['source'];g[k][src].add(r['reference'])
        if r['date'] and 0<=(date.fromisoformat(cut)-date.fromisoformat(r['date'])).days<90:current[k].add(src)
    tab=[]
    for r in rows(run/'baseline/matches.csv'):
        k=r['key'];s=g[k];i=int(r['signal'])
        if i==8:mode='project' if 'land' in s or 'plan' in s else 'profile'
        elif i==2:mode='recent_event' if current[k]&{'land','exemption','order','plan','contractor_change','merger'} else 'historical'
        elif i==6:mode='counterparty_only'
        else:mode='review'
        tab.append([i,k,r['name'],mode,r['public'],r['method']])
    write(out,'classification','signal key name use public method',tab)

def main(data,run,cut,out):
    out.mkdir(parents=True,exist_ok=True)
    event_audit(data,run,cut,out);orders(data,out);coverage(run,out,cut)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('data','run','cut','out'):p.add_argument(n,type=str if n=='cut' else Path)
    main(**vars(p.parse_args()))
