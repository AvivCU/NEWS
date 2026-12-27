"""Map permitted CSV/JSON exports to the events schema. Private files only."""
import argparse,csv,json,io,hashlib,os,tempfile
from pathlib import Path
from signals import valid,day,gtin

FIELDS='source hp name date observed ref detail amount'.split()

def convert(spec,root):
    for feed in spec:
        mapping=feed['columns']
        raw=(root/feed['path']).read_bytes()
        if feed.get('sha256') and hashlib.sha256(raw).hexdigest()!=feed['sha256']:
            raise ValueError('Checksum failed')
        text=raw.decode(feed.get('encoding','utf-8-sig'))
        if feed['path'].endswith('.json'):
            records=json.loads(text)
            for k in feed.get('keys',[]):records=records[k]
        else:records=csv.DictReader(io.StringIO(text),delimiter=feed.get('delimiter',','))
        count=0
        for item in records:
            r={k:str(item[mapping[k]] or '').strip() if k in mapping else str(feed.get(k,'')) for k in FIELDS}
            if not valid(r['hp']) or not r['ref'] or not day(r['observed']):raise ValueError('Missing verified ID, observation date or reference')
            if r['date'] and not day(r['date']):raise ValueError('Invalid event date')
            if r['source'] in ('price','product') and not gtin(r['detail']):raise ValueError('Invalid GTIN')
            if r['source']=='maya_deal' and not r['detail'].startswith('merger:'):raise ValueError('No merger reference')
            r['date']=day(r['date']);r['observed']=day(r['observed'])
            yield r
            count+=1
        if count<feed.get('min_rows',1):raise ValueError('Incomplete feed')
        
def main(path,out):
    spec=json.loads(path.read_text(encoding='utf-8-sig'))
    if not spec:raise ValueError('No inputs')
    out.mkdir(exist_ok=True,parents=True)
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=out,mode='w',encoding='utf-8-sig',newline='',delete=False) as f:
            tmp=Path(f.name)
            writer=csv.DictWriter(f,fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(convert(spec,path.parent))
        os.replace(tmp,out/'events.csv')
    finally:
        if tmp:tmp.unlink(missing_ok=True)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('manifest',type=Path)
    p.add_argument('output',type=Path)
    a=p.parse_args()
    main(a.manifest,a.output)
