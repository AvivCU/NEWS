"""Private article scan: legal names near a trigger. Retain references, not bodies."""
import re,gzip,json,argparse
from pathlib import Path
from collections import Counter,defaultdict
from signals import index,norm
from validate import write
patterns={
    'grant':r'מענק השקעה|רשות ההשקעות|מענק ממשלתי|מענק.{0,30}משרד הכלכלה',
    'leadership':r'מונתה? (?:לתפקיד |ל)?מנכ|מינוי.{0,15}מנכ|מנכ.ל.{0,35}(?:פורש|התפטר|יסיים|מסיים|נכנס לתפקיד)',
    'brand':r'מותג חדש|יבוא בלעדי|ייבוא בלעדי|זיכיון בלעדי|סימן מסחר',
    'factory':r'הקמת מפעל|הרחבת מפעל|מפעל חדש|מרכז לוגיסטי חדש|מפעל ייצור חדש',
    'funding':r'מחזור חוב|מיחזור חוב|מימון מחדש|הסכם מימון|מסגרת אשראי|גיוס חוב',
    'deal':r'מיזוג|השלימה את רכישת|רכשה את|רכישת מניות|רוכשת את'}
def scan(data,cut,out):
    ids,_,facts=index(data,cut)
    terms=set();sources=defaultdict(set); parties=defaultdict(set)
    for src,n,h,d,ref,t,v,o in facts:
        if n in {'היקף כספי','שם הספק','מועד תחילת ההתקשרות'} or len(n)<9 or len(n.split())<2 or len(ids[n])>1:continue
        if re.search(r'^(מדינת |משרד |ממשלת |רשות |עיריית |עירית |המשרד |בית חולים |המוסד |מועצה |הוועדה )',n):continue
        terms.add(n)
        sources[n].add(src)
        if src=='merger':parties[ref].add(n)
    longest=max(len(n.split()) for n in terms)
    published={}
    for path in sorted((data/'seen').glob('*.gz')):
        if path.name[:10]>cut:continue
        for row in map(json.loads,gzip.open(path,'rt',encoding='utf8')):
            day=str(row.get('d',''))[:10]
            if re.fullmatch(r'20[0-9]{2}-[01][0-9]-[0-3][0-9]',day) and day<=cut:
                published.setdefault(row['l'],day)
    hits={};docs=Counter();seen=set();pairs=set()
    for path in sorted((data/'bodies').glob('*.gz')):
        if path.name[:10]>cut:continue
        for a in map(json.loads,gzip.open(path,'rt',encoding='utf8')):
            url=a['l'];body=a['b']
            if not body or url in seen:continue
            seen.add(url)
            for kind,pattern in patterns.items():
                found=list(re.finditer(pattern,body))
                if not found:continue
                docs[kind]+=1
                for m in found:
                    context=' '+norm(body[max(0,m.start()-160):m.end()+160])+' '
                    words=context.split()
                    cand=set()
                    for i,w in enumerate(words):
                        for j in range(i+2,min(i+longest,len(words))+1):
                            chunk=' '.join(words[i:j])
                            if chunk in terms:cand.add(chunk)
                            if w[0] in 'בלמהושכ' and chunk[1:] in terms:cand.add(chunk[1:])
                    if kind=='deal':
                        for ref,people in parties.items():
                            if len(cand&people)>=2:pairs.add((ref,url))
                    for n in cand:
                        k=(kind,n,url)
                        hits[k]=[kind,n,next(iter(ids[n]),''),','.join(sorted(sources[n])),path.name[:10],url,published.get(url,'')]
    write(out,'contexts','topic name hp sources seen url published',hits.values())
    write(out,'two_party','case url',sorted(pairs))
    write(out,'press_audit','topic docs matched_urls matched_names',[[k,docs[k],len({u for t,n,u in hits if t==k}),len({n for t,n,u in hits if t==k})] for k in patterns])
    print('unique urls',len(seen))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('data',type=Path);p.add_argument('cut');p.add_argument('out',type=Path)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);scan(a.data,a.cut,a.out)
