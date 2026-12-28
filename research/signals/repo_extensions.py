"""Additional experiments. Private inputs/outputs only. External lookups are opt-in."""
import argparse, collections, csv, gzip, json, re, subprocess, time
from pathlib import Path
from signals import rows, norm, valid
from validate import write
from operations import clean, listed_loose, party, manifest


def grounded_docs(cache, inputs, out):
    from docling_parse.pdf_parser import DoclingPdfParser
    from langextract.resolver import Resolver
    from langextract.data import Extraction
    import fitz
    parser=DoclingPdfParser()
    resolver=Resolver()
    references=[]
    for row in rows(inputs/'suppliers.csv'):
        if 'ולא ספק' not in row['role']:
            references.append(('supplier',row['supplier'],row['url']))
    # Supplier ground truth selected in the PREVIOUS manually reviewed pilot.
    # This tests PDF page text availability and alignment, not automated discovery.
    results=[]
    for kind,name,url in references:
        url,_,page=url.partition('#page=')
        f=cache/url.rsplit('/',1)[-1];p=int(page or 1)
        if f.suffix!='.pdf':continue
        t=time.perf_counter()
        with fitz.open(f) as doc:base=doc[p-1].get_text()
        base_time=time.perf_counter()-t
        t=time.perf_counter()
        d=parser.load(f)
        docling='\n'.join(c.text for c in d.get_page(p).textline_cells)
        d.unload()
        docling_time=time.perf_counter()-t
        target=norm(name)
        old=listed_loose(target,clean(base));new=listed_loose(target,clean(docling))
        # Ground a manually known target in the extracted document using real LangExtract.
        # Exact spans only; no LLM inference and no guessed roles.
        aligned=list(resolver.align([Extraction(extraction_class='supplier_name',extraction_text=name)],docling,0,enable_fuzzy_alignment=False))
        exact=any(x.char_interval is not None and docling[x.char_interval.start_pos:x.char_interval.end_pos].casefold()==name.casefold() for x in aligned)
        results.append([name,url,p,int(old),int(new),int(exact),round(base_time,4),round(docling_time,4)])
    write(out,'pdf_alignment','label document page pymupdf docling_parse langextract_exact pymupdf_seconds docling_seconds',results)
    return dict(cases=len(results),pymupdf=sum(x[3] for x in results),docling_parse=sum(x[4] for x in results),exact_spans=sum(x[5] for x in results),docling_unique=sum(x[4] and not x[3] for x in results),model_inference=False)


def geo(catalog,out):
    import geopandas as gpd
    f=catalog/'xplan.geojson'
    x=gpd.read_file(f)
    if x.crs is None or x.crs.to_epsg()!=2039 or not x.is_valid.all() or x.geometry.is_empty.any():raise ValueError('Invalid or unexpected geometry')
    x=x.reset_index(drop=True)
    pairs=gpd.sjoin(x[['pl_number','geometry']],x[['pl_number','geometry']],predicate='intersects',how='inner')
    report=[]
    for i,r in pairs.iterrows():
        j=r['index_right']
        if i>=j:continue
        area=x.geometry.iloc[i].intersection(x.geometry.iloc[j]).area
        if area>0:report.append([x.iloc[i].pl_number,x.iloc[j].pl_number,round(area,1),round(area/min(x.geometry.iloc[i].area,x.geometry.iloc[j].area),4)])
    write(out,'plan_overlaps','plan1 plan2 area_m2 fraction_smaller',report)
    return dict(valid_plan_polygons=len(x),positive_plan_overlaps=len(report),rmi_parcel_polygons=0,developer_matches=0)


def annotation(data,out):
    # Existing rejection hints support annotation logistics, not outcome training.
    st=json.loads((data/'state/rss_state.json').read_text())
    items=[dict(record_id=str(i),text=r.get('t',''),company=r.get('n',''),date=r.get('d',''),url=r.get('l',''),existing_rule_label=r.get('lv',''),human_label=None) for i,r in enumerate(st['review'])]
    (out/'annotation.jsonl').write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in items),encoding='utf8')
    return dict(records=len(items),existing_levels=dict(collections.Counter(r['existing_rule_label'] for r in items)),human_outcome_labels=sum(x['human_label'] is not None for x in items),model_trained=False)


def products(inputs,out):
    from openfoodfacts import API
    from openfoodfacts.types import Flavor
    # Public sample barcodes only; stop on service error, no proxy or retry.
    group=collections.defaultdict(list)
    for r in rows(inputs/'codes.csv'):group[r['cohort']].append(r['barcode'])
    data=[];errors=[]
    for cohort,barcodes in sorted(group.items()):
        api=API(user_agent='RosarioResearch/1.0 (public barcode research)',flavor=Flavor.obf if cohort=='cosmetics' else Flavor.off,timeout=12)
        for code in barcodes[:5]:
            try:
                x=api.product.get(code,fields=['code','brands','product_name','manufacturing_places','countries'])
                if x and str(x.get('code',''))!=code:raise ValueError('Barcode mismatch')
                data.append([cohort,code,'observed' if x else 'not_found',(x or {}).get('brands',''),(x or {}).get('product_name',''),(x or {}).get('manufacturing_places','')])
                time.sleep(1)
            except Exception as e:
                errors.append([cohort,code,type(e).__name__]);break
    write(out,'product_external','cohort barcode status brand product manufacturing_places',data)
    write(out,'product_errors','cohort barcode error',errors)
    return dict(attempted=len(data)+len(errors),observed=sum(x[2]=='observed' for x in data),brands=sum(bool(x[3]) for x in data),errors=len(errors),verified_manufacturers=0)


def main():
    p=argparse.ArgumentParser()
    for k in ['data','cache','inputs','catalog','out']:p.add_argument(k,type=Path)
    p.add_argument('--online-products',action='store_true')
    a=p.parse_args(); out=a.out.resolve()
    if any((p/'.git').exists() for p in (out,*out.parents)):raise ValueError('private output outside Git required')
    out.mkdir(parents=True,exist_ok=True,mode=0o700)
    metrics={}
    funcs=[('pdf',lambda:grounded_docs(a.cache,a.inputs,out)),('geo',lambda:geo(a.catalog,out)),('annotation',lambda:annotation(a.data,out))]
    if a.online_products:funcs.append(('products',lambda:products(a.inputs,out)))
    for k,fn in funcs:
        try:metrics[k]=fn()
        except Exception as e:metrics[k]={'error':type(e).__name__+': '+str(e)[:300]}
        print(k,metrics[k],flush=True)
        (out/'extension_summary.json').write_text(json.dumps(metrics,ensure_ascii=False,indent=2))
    return int(any('error' in v for v in metrics.values()))


if __name__=='__main__':raise SystemExit(main())
