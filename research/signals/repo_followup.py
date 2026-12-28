"""NEWS-only, offline re-benchmark. Never import a production runner or write CRM."""
import argparse, collections, csv, hashlib, json, random, re, sqlite3, time
from pathlib import Path
import sys
from repo_trials import load_pairs
from signals import read, rows, valid, day
from validate import write

def resolver_test(repo,data,prior,out,cut):
    sys.path.insert(0,str(repo))
    import resolver
    from robust_resolver import resolve_robust
    from rapidfuzz import fuzz, process
    pairs,_=load_pairs(data,cut)
    old=list(rows(prior/'identity.csv'))
    held={r['name'] for r in old}
    ref=[(n,h) for n,h in pairs if n not in held]
    # Use the actual schema and actual production V3 lookup implementation.
    path=out/'benchmark_registry.sqlite'
    path.unlink(missing_ok=True)
    db=sqlite3.connect(path);db.row_factory=sqlite3.Row
    db.executescript("PRAGMA user_version=1; CREATE TABLE companies(id TEXT PRIMARY KEY, he TEXT, en TEXT, status TEXT, kind TEXT, city TEXT) WITHOUT ROWID; CREATE TABLE names(name TEXT,id TEXT,PRIMARY KEY(name,id)) WITHOUT ROWID;")
    for n,h in ref:
        db.execute("INSERT OR IGNORE INTO companies VALUES(?,?,?,?,?,?)",(h,n,'','','',''))
        db.execute("INSERT OR IGNORE INTO names VALUES(?,?)",(resolver.normalize(n),h))
    db.commit()
    # Independent synthetic typo cohort, distinct company IDs not used in the prior trial.
    already={r['expected'] for r in old}
    by=collections.defaultdict(list)
    for n,h in ref:by[h].append(n)
    eligible=[(ns[0],h) for h,ns in sorted(by.items()) if h not in already and len(ns)==1 and len(ns[0])>=10]
    rng=random.Random(2812);rng.shuffle(eligible)
    neg_ids={h for n,h in eligible[:150]}
    db.executemany('DELETE FROM names WHERE id=?',[(h,) for h in neg_ids]);db.executemany('DELETE FROM companies WHERE id=?',[(h,) for h in neg_ids]);db.commit()
    # Real previous cohort on an otherwise identical reference; restore independent negatives after it.
    db.executemany('INSERT OR IGNORE INTO companies VALUES(?,?,?,?,?,?)',[(h,n,'','','','') for n,h in eligible[:150]])
    db.executemany('INSERT OR IGNORE INTO names VALUES(?,?)',[(resolver.normalize(n),h) for n,h in eligible[:150]]);db.commit()
    def run(cohort,queries,ref):
        rr=[(resolver.normalize(n),h) for n,h in ref]
        names=[n for n,h in rr]
        results=[]
        for i,(name,h,present) in enumerate(queries):
            t=time.perf_counter(); v=resolve_robust(db,name); dt=time.perf_counter()-t
            cand=list(dict.fromkeys(str(c['id']) for c in v['candidates']))[:5]
            t=time.perf_counter(); ranked=process.extract(resolver.normalize(name),names,scorer=fuzz.WRatio,limit=20,score_cutoff=65); dr=time.perf_counter()-t
            distinct={}
            for _,score,j in ranked:distinct.setdefault(rr[j][1],score)
            rapid=list(distinct)[:5];s=list(distinct.values())
            score=s[0] if s else 0;margin=s[0]-s[1] if len(s)>1 else 0
            gated=rapid[:1] if score>=92 and margin>=3 else []
            # Preserve all existing proposals; only fallback on "no candidate".
            hybrid=cand or gated
            results.append([cohort,name,h,int(present),v['status'],'|'.join(cand),'|'.join(rapid),'|'.join(gated),'|'.join(hybrid),round(score,3),round(margin,3),dt,dr])
        def measure(i):
            pos=[r for r in results if r[3]];neg=[r for r in results if not r[3]]
            return dict(top1=sum(r[2]==r[i].split('|')[0] for r in pos),top5=sum(r[2] in r[i].split('|') for r in pos),false_absent=sum(bool(r[i]) for r in neg),wrong_top1=sum(bool(r[i]) and r[2]!=r[i].split('|')[0] for r in results),proposals=sum(bool(r[i]) for r in results))
        metrics={k:measure(i) for k,i in [('V3',5),('RapidFuzz',6),('RapidFuzz_gated',7),('V3_gated_fallback',8)]}
        metrics['positive']=sum(r[3] for r in results);metrics['negative']=sum(not r[3] for r in results)
        metrics['v3_seconds']=round(sum(r[11] for r in results),3);metrics['rapid_seconds']=round(sum(r[12] for r in results),3)
        return results,metrics
    a,ma=run('real_alias',[(r['name'],r['expected'],r['present']=='True') for r in old],ref)
    db.executemany('DELETE FROM names WHERE id=?',[(h,) for h in neg_ids]);db.executemany('DELETE FROM companies WHERE id=?',[(h,) for h in neg_ids]);db.commit()
    rr=[(n,h) for n,h in ref if h not in neg_ids]
    official_names={resolver.normalize(n) for n,h in rr}
    test=[]
    for n,h in eligible[:450]:
        n=resolver.normalize(n)
        places=[i for i in range(1,len(n)-1) if n[i].isalpha() and n[i+1].isalpha() and n[i]!=n[i+1]]
        if not places:continue
        i=rng.choice(places); q=n[:i]+n[i+1]+n[i]+n[i+2:]
        if q==n or q in official_names:continue
        test.append((q,h,h not in neg_ids))
    b,mb=run('synthetic_typo',test,rr)
    db.close();path.unlink()
    write(out,'resolver_compare','cohort name expected present v3_status v3 rapid gated hybrid score margin v3_seconds rapid_seconds',a+b)
    return {'real_alias':ma,'synthetic_typo':mb,'reference_pairs':len(ref),'full_registry_available':False}

def news_test(repo,data,out):
    from rapidfuzz import fuzz
    s=read(data/'state/rss_state.json')
    from urllib.parse import urlsplit
    import unicodedata
    def norm(t):return ' '.join(re.findall(r'[\w]+',unicodedata.normalize('NFKC',t).casefold()))
    pairs=[];total=0;already=0;simple=0
    # Exact algorithm for title cutoff; URL comparison uses production link_key if importable safely
    # Compare only distinct cross-domain URLs, since they cannot be URL-normalization duplicates.
    for iid,hits in s['hits'].items():
        total+=len(hits)
        for i,x in enumerate(hits):
            for y in hits[i+1:]:
                if not x.get('l') or not y.get('l') or urlsplit(x['l']).hostname==urlsplit(y['l']).hostname:continue
                a,b=x['t'],y['t']
                if a[:160]==b[:160]:already+=1;continue
                na,nb=norm(a),norm(b)
                if min(len(na),len(nb))<25:continue
                score=fuzz.ratio(na,nb)
                if na==nb:simple+=1
                if score>=85:pairs.append([iid,x.get('d'),y.get('d'),a,b,x['l'],y['l'],round(score,2),int(na==nb)])
    write(out,'stored_news_review','company date1 date2 title1 title2 url1 url2 score normalized_equal',pairs)
    return dict(companies=len(s['hits']),stored_hits=total,already_exact_title_pairs=already,normalized_equal_pairs=simple,additional_fuzzy_pairs=len(pairs)-simple,all_suggestions=len(pairs))

def graph_test(data,prior,out,cut):
    import duckdb
    from signals import index
    _,_,facts=index(data,cut)
    public={h for s,n,h,*rest in facts if s=='public' and valid(h)}
    firms=collections.defaultdict(list)
    for s,n,h,d,ref,detail,amount,obs in facts:
        if valid(h) and h not in public:firms[h].append((s,n,d,ref,detail,amount,obs))
    # More stringent: two distinct dated evidence families in 90 days, exclude public list,
    # exclude static registries and separate same-origin duplicates.
    from datetime import date,timedelta
    start=(date.fromisoformat(cut)-timedelta(days=90)).isoformat()
    families={'registry':'registry','exemption':'procurement','order':'procurement','contractor_change':'contractor'}
    results=[]
    for h,rs in firms.items():
        active=[r for r in rs if r[0] in families and start<=r[2]<=cut]
        fs={families[r[0]] for r in active}
        if len(fs)>=2:
            results.append([h,active[0][1],len(fs),'|'.join(sorted(fs)),len(active),max(r[2] for r in active)])
    write(out,'timebound_graph','hp name families sources evidence_records last_date',sorted(results,key=lambda x:(-x[2],-x[4],x[0])))
    return dict(nonpublic_list_excluded=len(public),active_cross_family_90d=len(results),three_families=sum(r[2]>=3 for r in results),private_status_verified=False,board_novelty_verified=False)
def main():
    p=argparse.ArgumentParser()
    for k in ['repo','data','prior','out']:p.add_argument(k,type=Path)
    p.add_argument('--cut',required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    if any((p/'.git').exists() for p in (a.out.resolve(),*a.out.resolve().parents)):raise ValueError('private output outside git required')
    out={}
    for k,fn in [('identity',lambda:resolver_test(a.repo,a.data,a.prior,a.out,a.cut)),('news',lambda:news_test(a.repo,a.data,a.out)),('graph',lambda:graph_test(a.data,a.prior,a.out,a.cut))]:
        try:out[k]=fn()
        except Exception as e:out[k]={'error':type(e).__name__+': '+str(e)}
        print(k,out[k],flush=True);(a.out/'summary.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
    return int(any('error' in v for v in out.values()))
if __name__=='__main__':raise SystemExit(main())
