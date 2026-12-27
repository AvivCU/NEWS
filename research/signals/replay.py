"""Run both arms locally and produce an auditable shortlist and coverage comparison."""
from pathlib import Path
from datetime import date
import csv,argparse,tempfile,re
from collections import defaultdict
from signals import run,rows,norm,money

def replay(data,extra,cut,out):
    if out.exists() and any(out.iterdir()):raise ValueError('Use a new directory for each evaluation')
    base=out/'baseline';full=out/'results'
    with tempfile.TemporaryDirectory() as tmp:run(data,Path(tmp),cut,base)
    run(data,extra,cut,full)
    def keys(d,i):
        return set(r['key'] for r in rows(d/'matches.csv') if int(r['signal'])==i)
    def write(name,header,items):
        with (out/name).open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f);w.writerow(header.split());w.writerows(items)
    diff=[]
    for i in range(1,13):
        a,b=keys(base,i),keys(full,i)
        diff.append([i,len(a),len(b),len(b-a),len(a-b)])
    write('delta.csv','signal baseline augmented added removed',diff)
    owners=defaultdict(set)
    links=defaultdict(list)
    for r in rows(full/'ledger.csv'):
        links[r['key']].append(r)
        if r['source']=='ownership' and r['detail'][:4]>=str(int(cut[:4])-1):
            label=norm(r['detail'][5:])
            if len(label)>=6 and not re.search('מדינת ישראל|ציבור|פרטי|שותפים|משקיעים|בעלי מניות|עובדים',label):
                owners[label].add(r['key'])
    clusters=[]
    for owner,keys_ in owners.items():
        if len(keys_)<2:continue
        for k in sorted(keys_):
            for r in links[k]:
                if r['source']=='ownership':clusters.append([owner,k,r['name'],r['detail'],r['reference']])
    write('owner_hypotheses.csv','label key company vintage ref',clusters)
    shortlist=[]
    for r in rows(full/'recent.csv'):
        if re.search('חל[״"]?צ|עמותה|ממשלתית|אוניברסיט',r['name']):continue
        shortlist.append(list(r.values()))
    write('review.csv','key name rows families sources last id_only',shortlist)
    land=[]
    for r in rows(full/'evidence.csv'):
        if r['signal']=='7' and r['source']=='land' and money(r['amount'])>=30_000_000:
            if not any(q['source']=='public' for q in links[r['key']]):
                land.append([r[k] for k in ['key','name','date','reference','detail','amount']])
    write('land_review.csv','key name date tender city cost',land)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ('data','extra','cut','out'):p.add_argument(n,type=date.fromisoformat if n=='cut' else Path)
    a=p.parse_args();replay(a.data,a.extra,a.cut.isoformat(),a.out)
