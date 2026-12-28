"""Research-only benchmarks on a private dated snapshot. No CRM/network writes.

All score outputs are review candidates; no inferred corporate ID is approved.
"""
import argparse, collections, csv, difflib, gzip, hashlib, json, random, re, time
from pathlib import Path
from urllib.parse import urlsplit

from signals import index, norm, rows, valid, day
from validate import write


def load_pairs(data, cut):
    _, _, facts = index(data, cut)
    pairs = {(n, h) for _, n, h, *_ in facts if valid(h) and len(n) >= 5}
    by_name = collections.defaultdict(set)
    for n, h in pairs:
        by_name[n].add(h)
    return sorted((n, h) for n, h in pairs if len(by_name[n]) == 1), facts


def identity(data, out, cut):
    from rapidfuzz import fuzz, process
    from splink import DuckDBAPI, Linker, SettingsCreator, block_on
    from splink.comparison_library import JaroWinklerAtThresholds
    import pandas as pd
    pairs, _ = load_pairs(data, cut)
    by_id = collections.defaultdict(list)
    for n, h in pairs:
        by_id[h].append(n)
    rng = random.Random(2712)
    positives = [(rng.choice(ns), h, True) for h, ns in sorted(by_id.items()) if len(ns) > 1]
    singles = [(ns[0], h, False) for h, ns in sorted(by_id.items()) if len(ns) == 1]
    negatives = rng.sample(singles, min(len(singles), len(positives)))
    queries = sorted(positives + negatives)
    held = {n for n, _, _ in queries}
    ref = [(n, h) for n, h in pairs if n not in held]
    names = [n for n, _ in ref]
    pref = collections.defaultdict(list)
    for n, h in ref:
        pref[n[:5]].append((n, h))
    result = []
    timings = collections.Counter()
    for i, (n, h, exists) in enumerate(queries):
        t = time.perf_counter()
        pool = pref[n[:5]]
        old = sorted([(difflib.SequenceMatcher(None, n, a).ratio()*100, x) for a, x in pool] if len(pool) <= 100 else [], reverse=True)
        old = [x for s, x in old if s >= 65]
        timings['prefix'] += time.perf_counter()-t
        t = time.perf_counter()
        ranked = process.extract(n, names, scorer=fuzz.WRatio, limit=15, score_cutoff=65)
        rapid = list(dict.fromkeys(ref[idx][1] for _, _, idx in ranked))[:5]
        timings['rapid'] += time.perf_counter()-t
        distinct = {}
        for _, score, idx in ranked:
            distinct.setdefault(ref[idx][1], score)
        scores = list(distinct.values())
        result.append([i, n, h, exists, '|'.join(dict.fromkeys(old[:5])), '|'.join(rapid), '', scores[0] if scores else 0, scores[0]-scores[1] if len(scores)>1 else 0])
    def splink_row(i, n):
        words = n.split()
        return dict(unique_id=str(i), name=n, prefix=n[:3], last=words[-1], first=words[0])
    db = DuckDBAPI()
    q = db.register(pd.DataFrame([splink_row(i, n) for i,(n, _, _) in enumerate(queries)]),dataset_display_name='query')
    r = db.register(pd.DataFrame([splink_row(i, n) for i,(n, _) in enumerate(ref)]),dataset_display_name='ref')
    # Illustrative fixed likelihoods only; use rank, not uncalibrated probability.
    # No true IDs or labels are passed to the linkage engine.
    settings = SettingsCreator(link_type='link_only',
        comparisons=[JaroWinklerAtThresholds('name',[.92,.8,.65]).configure(
            m_probabilities=[.5,.25,.15,.07,.03],u_probabilities=[.0001,.001,.01,.08,.9089])],
        blocking_rules_to_generate_predictions=[block_on('prefix'),block_on('first'),block_on('last')])
    t = time.perf_counter()
    prediction = Linker([q,r],settings).inference.predict().as_pandas_dataframe()
    timings['splink'] = time.perf_counter()-t
    matches = collections.defaultdict(list)
    for row in prediction.sort_values(['match_weight','unique_id_r'],ascending=[False,True]).itertuples():
        if row.match_weight < -13: continue
        h = ref[int(row.unique_id_r)][1]
        if h not in matches[int(row.unique_id_l)]:matches[int(row.unique_id_l)].append(h)
    for row in result:row[6]='|'.join(matches[row[0]][:5])
    write(out,'identity','query_id name expected present prefix rapid splink rapid_score rapid_margin',result)
    metrics={}
    for i, k in enumerate(['prefix','rapid','splink'],4):
        pos=[r for r in result if r[3]]
        neg=[r for r in result if not r[3]]
        metrics[k]={'top1':sum(r[2]==r[i].split('|')[0] for r in pos),'top5':sum(r[2] in r[i].split('|') for r in pos),'negative_suggestions':sum(bool(r[i]) for r in neg),'seconds':round(timings[k],3)}
    # Disjoint deterministic calibration and holdout by corporate ID.
    def fold(h):return int(hashlib.sha256(h.encode()).hexdigest(),16)%2
    cal=[r for r in result if fold(r[2])==0];test=[r for r in result if fold(r[2])==1]
    def threshold(rs,s,m):
        accepted=[r for r in rs if r[5] and r[7]>=s and r[8]>=m]
        true=sum(r[3] and r[2]==r[5].split('|')[0] for r in accepted)
        return dict(accepted=len(accepted),correct=true,wrong=len(accepted)-true,positive_total=sum(r[3] for r in rs),negative_total=sum(not r[3] for r in rs))
    options=[]
    for s in (80,85,88,90,92,95,97,99):
        for m in (0,3,5,8,10,15):
            v=threshold(cal,s,m)
            if v['accepted']>=10 and v['correct']/v['accepted']>=.95:options.append((v['correct'],-v['wrong'],s,m))
    tuned=None
    if options:
        _,_,s,m=max(options);tuned=dict(score=s,margin=m,calibration=threshold(cal,s,m),holdout=threshold(test,s,m))
    return dict(known_pairs=len(pairs),reference=len(ref),positives=len(positives),negatives=len(negatives),methods=metrics,calibrated_review_only=tuned)


def archive_graph(data,out,cut):
    import duckdb, networkx as nx, pandas as pd
    _, facts = load_pairs(data,cut)
    # Edges are evidence links, NOT inferred ownership or trading relationships.
    records=[(s,h,d,str(ref)) for s,n,h,d,ref,*_ in facts if valid(h)]
    frame=pd.DataFrame(records,columns=['source','hp','event_date','ref']).drop_duplicates()
    con=duckdb.connect(':memory:')
    con.register('facts',frame)
    t=time.perf_counter()
    sql=con.execute('select hp,count(distinct source) as n from facts group by hp order by hp').fetchall()
    dt=time.perf_counter()-t
    grouped=collections.defaultdict(set)
    t=time.perf_counter()
    for s,h,*_ in records:grouped[h].add(s)
    py=sorted((h,len(s)) for h,s in grouped.items())
    pt=time.perf_counter()-t
    assert sql==py
    g=nx.Graph()
    for h,sources in grouped.items():
        for s in sources:g.add_edge('company:'+h,'source:'+s,kind='evidence')
    assert len([n for n in g if n.startswith('company:')])==len(grouped)
    write(out,'multisource','hp sources',[(h,n) for h,n in sql if n>1])
    con.execute('COPY facts TO ? (FORMAT PARQUET, COMPRESSION ZSTD)',[str(out/'evidence.parquet')])
    return dict(facts=len(frame),companies=len(grouped),multi_source=sum(n>1 for _,n in sql),evidence_edges=g.number_of_edges(),duckdb_seconds=round(dt,4),python_seconds=round(pt,4),same_results=True)


def headlines(data,out,cut):
    from datasketch import MinHash,MinHashLSH
    items={}
    for p in sorted((data/'seen').glob('*.gz')):
        if p.name[:10]>cut:continue
        for line in gzip.open(p,'rt',encoding='utf8'):
            a=json.loads(line)
            if a.get('l') and a.get('t') and day(a.get('d'))<=cut:items.setdefault(a['l'],a)
    def tokens(s):
        text=' '.join(re.findall(r'[א-תa-z0-9]+',s.lower()))
        return {text[i:i+4] for i in range(len(text)-3)} if len(text)>=35 else set()
    # Fixed chronological sample bounded for reproducible runtime.
    business=re.compile('רכיש|רכש|מיזוג|מכרז|השקע|מימון|מניות|מפעל|הסכם|הנפק|גיוס|מנכ|נדל|שוק ההון|ייבוא|יבוא|הפצה')
    cohort=sorted(((u,a) for u,a in items.items() if business.search(a['t'])),key=lambda p:(p[1].get('d',''),p[0]))[-6000:]
    lsh=MinHashLSH(threshold=.72,num_perm=64)
    known={}; suggestions=[]
    exact=collections.Counter()
    for i,(u,a) in enumerate(cohort):
        tok=tokens(a['t'])
        if not tok:continue
        exact[' '.join(a['t'].split())]+=1
        h=MinHash(num_perm=64,seed=27);h.update_batch([x.encode() for x in sorted(tok)])
        for k in lsh.query(h):
            j=int(k); old_u,old_a=cohort[j]; old_tok=known[j]
            sim=len(tok&old_tok)/len(tok|old_tok)
            if sim>=.80 and a['t']!=old_a['t'] and urlsplit(u).hostname!=urlsplit(old_u).hostname:
                suggestions.append([old_u,u,old_a['t'],a['t'],round(sim,3)])
        lsh.insert(str(i),h);known[i]=tok
    write(out,'headline_review','url1 url2 title1 title2 jaccard',sorted(suggestions,key=lambda r:-r[-1]))
    return dict(available=len(items),sample=len(cohort),exact_duplicate_excess=sum(n-1 for n in exact.values()),near_cross_domain_pairs=len(suggestions),auto_merge=False)


def catalog_metrics(catalog,out,data,cut):
    import pandas as pd
    items={}
    for p in catalog.glob('*.json'):
        if p.name.startswith('versions-'):continue
        obj=json.loads(p.read_text())
        for row in obj['items']:items[row['id']]=row
    write(out,'catalog','id title versions first_party_url',[(r['id'],r['title'],r['version_count'],r['source_url']) for r in items.values()])
    versions=[]
    for p in catalog.glob('versions-*.json'):
        id=p.stem.removeprefix('versions-'); v=json.loads(p.read_text())
        if v:versions.append([id,len(v),v[-1]['detected_at'],v[0]['detected_at'],len(v[0].get('resources',[])),v[0].get('change_summary',{}).get('total_rows','')])
    write(out,'catalog_versions','dataset versions oldest newest downloadable_resources latest_reported_rows',versions)
    return dict(datasets=len(items),multi_version=sum(r['version_count']>1 for r in items.values()),version_histories=len(versions))


def checks(out):
    import pandas as pd, pandera.pandas as pa
    schema=pa.DataFrameSchema({'hp':pa.Column(str,checks=pa.Check(lambda x:x.map(valid))), 'sources':pa.Column(int,checks=pa.Check.ge(2))},strict=True)
    data=pd.read_csv(out/'multisource.csv',dtype={'hp':str})
    schema.validate(data)
    bad=pd.DataFrame([{'hp':'INVALID','sources':0}])
    try:schema.validate(bad,lazy=True)
    except pa.errors.SchemaErrors as e:return {'valid_rows':len(data),'injected_failures':len(e.failure_cases)}
    raise AssertionError('Schema accepted invalid values')


def main():
    p=argparse.ArgumentParser()
    for k in ('data','catalog','out'):p.add_argument(k,type=Path)
    p.add_argument('--cut',required=True)
    a=p.parse_args();out=a.out.resolve()
    if any((p/'.git').exists() for p in (out,*out.parents)):raise ValueError('private output outside Git required')
    out.mkdir(exist_ok=True,parents=True,mode=0o700)
    result={}
    for label,fn in [('identity',lambda:identity(a.data,out,a.cut)),('graph',lambda:archive_graph(a.data,out,a.cut)),('news',lambda:headlines(a.data,out,a.cut)),('catalog',lambda:catalog_metrics(a.catalog,out,a.data,a.cut)),('validation',lambda:checks(out))]:
        try:result[label]=fn()
        except Exception as e:result[label]={'error':type(e).__name__+': '+str(e)[:500]}
        print(label,result[label],flush=True)
        (out/'summary.json').write_text(json.dumps(result,indent=2,ensure_ascii=False))
    return int(any('error' in v for v in result.values()))


if __name__=='__main__':raise SystemExit(main())
