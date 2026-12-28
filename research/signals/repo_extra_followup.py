"""Scale, metadata history, and optional bounded barcode follow-up. NEWS only."""
import argparse, collections, json, random, sqlite3, statistics, time
from datetime import date
from pathlib import Path
from signals import rows
from validate import write

def scale(out):
    import duckdb
    import networkx as nx
    # Synthetic stress test, NOT actual companies. 400k keys, 1.2m facts.
    n=400_000
    dq=duckdb.connect(':memory:');sq=sqlite3.connect(':memory:')
    t=time.perf_counter();dq.execute("CREATE TABLE facts AS SELECT i%400000 AS company, (i%400000+i//400000)%7 AS source, i%365 AS day, i*17%100000 AS amount FROM range(1200000) t(i)");dt=time.perf_counter()-t
    t=time.perf_counter();sq.execute('CREATE TABLE facts (company INT,source INT,day INT,amount INT)')
    sq.executemany('INSERT INTO facts VALUES(?,?,?,?)',((i%n,(i%n+i//n)%7,i%365,i*17%100000) for i in range(3*n)));sq.execute('CREATE INDEX i_company ON facts(company)');sq.commit();st=time.perf_counter()-t
    query='SELECT company,count(distinct source),sum(amount) FROM facts WHERE day>=275 GROUP BY company HAVING count(distinct source)>=2 ORDER BY company'
    results={}
    def measure(db,sql):
        t=[];r=[]
        for _ in range(3):
            a=time.perf_counter();r=db.execute(sql).fetchall();t.append(time.perf_counter()-a)
        return r,round(statistics.median(t),4)
    dr,dtime=measure(dq,query);sr,stime=measure(sq,query)
    assert dr==sr
    look='SELECT source,day,amount FROM facts WHERE company=123456 ORDER BY source'
    dlookup,dlt=measure(dq,look);slookup,slt=measure(sq,look);assert dlookup==slookup
    # Graph is not needed for one-hop source membership; test equivalent join and graph output.
    t=time.perf_counter();g=nx.Graph();g.add_edges_from((('c',i),('s',(i+k)%7)) for i in range(n) for k in range(3));gt=time.perf_counter()-t
    assert g.number_of_edges()==3*n and g.degree(('c',123456))==3
    return dict(synthetic=True,companies=n,facts=3*n,matched_companies=len(dr),same_results=True,duckdb_load_seconds=round(dt,3),sqlite_load_index_seconds=round(st,3),duckdb_analytic_seconds=dtime,sqlite_analytic_seconds=stime,duckdb_point_seconds=dlt,sqlite_point_seconds=slt,graph_edges=g.number_of_edges(),graph_build_seconds=round(gt,3))

def catalog(path,out):
    results=[]
    for p in sorted(path.glob('versions*.json')):
        v=sorted(json.loads(p.read_text()),key=lambda x:x['version_number'])
        for i,x in enumerate(v):
            s=x.get('change_summary') or {};meta=s.get('scrape_metadata') or {}
            total=s.get('total_rows',s.get('rows_total'))
            prev=(v[i-1].get('change_summary') or {}) if i else {}
            pt=prev.get('total_rows',prev.get('rows_total'))
            results.append([p.stem.removeprefix('versions-'),x['version_number'],x['detected_at'],total,total-pt if isinstance(total,int) and isinstance(pt,int) else '',s.get('rows_added',''),s.get('rows_closed',''),bool(meta.get('quality_warning')),len(x.get('resources') or [])])
    write(out,'version_deltas','dataset version detected total delta added closed quality_warning resources',results)
    by=collections.defaultdict(list)
    for r in results:by[r[0]].append(r)
    return {k:dict(versions=len(v),row_count_changes=sum(isinstance(r[4],int) and r[4]!=0 for r in v),quality_warnings=sum(r[7] for r in v),latest_total=v[-1][3],latest_resources=v[-1][8]) for k,v in by.items()}

def products(inputs,prior,out):
    from openfoodfacts import API
    from openfoodfacts.types import Flavor
    tested={r['barcode'] for r in rows(prior/'product_external.csv')}
    results=[]
    for cohort in ('food','cosmetics'):
        api=API(user_agent='RosarioResearch/1.0 (public barcode research)',flavor=Flavor.obf if cohort=='cosmetics' else Flavor.off,timeout=12)
        for r in rows(inputs/'codes.csv'):
            if r['cohort']!=cohort or r['barcode'] in tested:continue
            c=r['barcode'];tested.add(c)
            try:
                x=api.product.get(c,fields=['code','brands','product_name','manufacturing_places','countries'])
                if x and str(x.get('code'))!=c:raise ValueError('barcode mismatch')
                results.append([cohort,c,'observed' if x else 'not_found',(x or {}).get('brands',''),(x or {}).get('manufacturing_places','')])
                time.sleep(1)
            except Exception as e:
                results.append([cohort,c,'error:'+type(e).__name__,'','']);break
    write(out,'product_followup','cohort barcode status brand manufacturing_places',results)
    return dict(attempted=len(results),observed=sum(x[2]=='observed' for x in results),brand=sum(bool(x[3]) for x in results),manufacturing_place=sum(bool(x[4]) for x in results),errors=sum(x[2].startswith('error') for x in results),verified_manufacturers=0)

def main():
    p=argparse.ArgumentParser()
    for k in ('catalog','inputs','prior','out'):p.add_argument(k,type=Path)
    p.add_argument('--products',action='store_true');a=p.parse_args()
    if any((p/'.git').exists() for p in (a.out.resolve(),*a.out.resolve().parents)):raise ValueError('private output outside git required')
    a.out.mkdir(parents=True,exist_ok=True);m={}
    fns=[('scale',lambda:scale(a.out)),('catalog',lambda:catalog(a.catalog,a.out))]
    if a.products:fns.append(('products',lambda:products(a.inputs,a.prior,a.out)))
    for k,fn in fns:
        try:m[k]=fn()
        except Exception as e:m[k]={'error':type(e).__name__+': '+str(e)}
        print(k,m[k],flush=True);(a.out/'extra_summary.json').write_text(json.dumps(m,indent=2))
if __name__=='__main__':main()
