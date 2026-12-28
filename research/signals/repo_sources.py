"""Opt-in public metadata/geometry collector. No browser, bypass, or resource downloads."""
import argparse
import json
import re
import time
from pathlib import Path
import requests

ORGS = (
    'def13d86-927d-4cbb-bbaa-fb82f9efbf6b','9b182253-1e73-4196-9815-24d287e5f506',
    'c2939d57-4006-448c-b3f8-82b6460b9886','893fdacc-7d0a-4c2d-a883-0bf6ba893f57',
    '978476c7-ddfd-4be4-971b-be85a37b91a7','bdd6bbba-f2bf-4f72-8571-4fb0bcb1c706',
)
DATASETS = (
    'cc6286ac-5bd5-4930-a7a2-44df22863e77','1e5207a8-8f3e-4df5-bdf4-49214b13821b',
    'e58e1d92-d4a6-42c9-8e7f-e56d095ea73e','9fc5bcdc-1a98-4b66-9c08-1965005216e7',
    '8a4f2b47-29d6-44b9-86ab-351109873ab4',
)
BASE='https://over.org.il/api/v1/datasets'
XPLAN='https://ags.iplan.gov.il/arcgisiplan/rest/services/PlanningPublic/Xplan/MapServer/1/query'

def fetch(url, params):
    if url not in (BASE,XPLAN) and url not in {f'{BASE}/{i}/versions' for i in DATASETS}:
        raise ValueError('Host/path not permitted')
    with requests.get(url,params=params,timeout=30,allow_redirects=False,stream=True,
                      headers={'User-Agent':'RosarioResearch/1.0 public metadata'}) as r:
        if r.status_code!=200:raise RuntimeError(f'HTTP {r.status_code}; stopped')
        b=bytearray()
        for chunk in r.iter_content(65536):
            b.extend(chunk)
            if len(b)>20_000_000:raise ValueError('response exceeds bound')
    data=json.loads(b)
    if isinstance(data,dict) and data.get('error'):raise ValueError('API reported error')
    time.sleep(1)
    return data

def collect_catalog(out):
    for org in ORGS:
        data=fetch(BASE,{'organization_id':org,'limit':100})
        if data['total']!=len(data['items']):raise ValueError('partial catalog; pagination requires review')
        if any(x['organization']['id']!=org for x in data['items']):raise ValueError('wrong organization')
        (out/f'{org}.json').write_text(json.dumps(data,ensure_ascii=False))
    for id in DATASETS:
        data=fetch(f'{BASE}/{id}/versions',{})
        if not isinstance(data,list):raise ValueError('unknown schema')
        (out/f'versions-{id}.json').write_text(json.dumps(data,ensure_ascii=False))

def collect_geo(out,plans):
    if not 1<=len(plans)<=12 or any(not re.fullmatch(r'[א-ת0-9/ -]{1,32}',s) for s in plans):
        raise ValueError('Require 1–12 valid exact plan numbers')
    where='pl_number IN ('+','.join("'"+s+"'" for s in plans)+')'
    data=fetch(XPLAN,{'where':where,'outFields':'pl_number','returnGeometry':'true','outSR':'2039','f':'geojson'})
    if data.get('type')!='FeatureCollection' or any(x['properties']['pl_number'] not in plans for x in data['features']):
        raise ValueError('unexpected geometry response')
    (out/'xplan.geojson').write_text(json.dumps(data,ensure_ascii=False))

def main():
    p=argparse.ArgumentParser()
    p.add_argument('out',type=Path)
    p.add_argument('--catalog',action='store_true')
    p.add_argument('--plans',nargs='+')
    a=p.parse_args();out=a.out.resolve()
    if not a.catalog and not a.plans:p.error('select --catalog and/or --plans')
    if any((p/'.git').exists() for p in (out,*out.parents)):raise ValueError('private output outside Git required')
    out.mkdir(parents=True,exist_ok=True,mode=0o700)
    if a.catalog:collect_catalog(out)
    if a.plans:collect_geo(out,a.plans)

if __name__=='__main__':main()
