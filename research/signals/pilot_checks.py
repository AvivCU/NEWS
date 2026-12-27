"""Independent checks and deduplication for four_trials.py outputs."""
from collections import defaultdict,Counter
from pathlib import Path
import argparse
from signals import valid,gtin,rows,norm
from validate import write

def approval(target,ref):
    return (norm(target)==norm(ref['company']) and valid(ref['hp'])
            and ref['url'].startswith('https://www.gov.il/') and bool(ref['case']))

def supplier_role(r):
    return 'distribution' if 'מפיץ ולא ספק' in r['role'] else 'supplier'

def channels(rs):
    flags={r['status'] for r in rs}
    if 'retailer' in flags:return 'retailer'
    if 'comparison' in flags:return 'comparison_only'
    if 'marketplace' in flags:return 'marketplace'
    if 'out_of_stock' in flags:return 'unavailable'
    if 'cross_border_multi_upc' in flags:return 'ambiguous'
    return 'unobserved'

def check(inputs,out):
    identities=list(rows(inputs/'identities.csv'))
    links=[]
    for r in rows(out/'supplier_review.csv'):
        ids={p['hp'] for p in identities if approval(r['supplier'],p)}
        links.append([r['reporter'],r['customer'],r['supplier'],r['year'],supplier_role(r),r['sources'],next(iter(ids)) if len(ids)==1 else '',r['url']])
    write(out,'directions','issuer customer counterparty year direction internal_sources corroborated_id reference',links)
    by_code=defaultdict(list)
    for r in rows(out/'product_check.csv'):by_code[r['barcode']].append(r)
    report=[]
    for r in rows(inputs/'codes.csv'):
        k=r['barcode']
        if not gtin(k):raise ValueError('Invalid barcode')
        report.append([k,r['cohort'],channels(by_code[k]),len(set(x['url'].split('/')[2] for x in by_code[k] if x['url'])),r['source']])
    write(out,'channels','barcode cohort channel domains ref',report)
    groups=defaultdict(list)
    for r in rows(out/'charge_trace.csv'):
        if r['type']=='same_register':continue
        groups[r['hp'],r['ref']].append(r)
    merged=[]
    for (h,ref),group in sorted(groups.items()):
        merged.append([h,ref,group[0]['name'],'|'.join(sorted({r['type'] for r in group})),min(r['other_date'] for r in group),max(r['other_date'] for r in group)])
    write(out,'unique_events','hp ref name sources first_date last_date',merged)
    print('Products',Counter(x[2] for x in report),'distinct event references',len(merged))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('inputs',type=Path);p.add_argument('out',type=Path)
    a=p.parse_args();check(a.inputs,a.out)
