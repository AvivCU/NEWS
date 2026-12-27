"""Aggregate independent lots once. Exclude joint awards, public names and ambiguous IDs."""
from collections import defaultdict
from signals import rows,index,day,money,norm,read
from validate import write,suffix,status
from datetime import date
import argparse,re
from pathlib import Path

def run(data,cut,out):
    ids,_,facts=index(data,cut)
    pub={h for s,n,h,*rest in facts if s=='public' and h}
    q=read(data/'state/candidates_state.json')
    captures=defaultdict(dict)
    plots=defaultdict(set)
    for r in rows(data/'latest/rmi_winners_90d.csv'):
        plots[r['tender_id'],r['winner'].strip()].add(r['complex'])
    for r in rows(data/'latest/rmi_winners_agg.csv'):
        t=r['tender_id'];name=r['winner'].strip();n=norm(name)
        d=day(r['committee_date'])
        if not t or not d or not 0<=(date.fromisoformat(cut)-date.fromisoformat(d)).days<90:continue
        if not re.search('בע.?מ|שותפות',name) or re.search('[,;]',name) or len(n)<5 or ids[n]&pub or len(ids[n])>1:continue
        k=next(iter(ids[n]),'n:'+n)
        wh=suffix(name)
        keys=[f'rmi:{t}:{wh}']+[f'rmi:{t}:{p}:{wh}' for p in plots[t,name]]
        captures[k][t]=(name,d,money(r['total_cost']),status(q,keys,cut)[0])
    multi=[]
    for h,a in captures.items():
        if len(a)<2:continue
        total=sum(x[2] for x in a.values())
        peak=max(x[2] for x in a.values())
        multi.append([h,next(iter(a.values()))[0],len(a),total,peak,int(peak<30000000<=total),sum(x[3]=='written' for x in a.values()),' | '.join(sorted(a))])
    write(out,'land_portfolio','key company tenders total peak crossed known references',sorted(multi,key=lambda r:-r[3]))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('data',type=Path);p.add_argument('cut');p.add_argument('out',type=Path)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);run(a.data,a.cut,a.out)
