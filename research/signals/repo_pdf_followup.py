"""Offline comparison of extraction quality on deterministic pages from cached public filings.
Poppler is an independent machine reference, NOT human ground truth. No raw text exported."""
import argparse, collections, json, re, subprocess, time
from pathlib import Path
import fitz
from docling_parse.pdf_parser import DoclingPdfParser
from signals import valid
from validate import write

TERMS='ספק ספקים לקוחות לקוח רכש רכישה רכישת מכירות הכנסות מהותי מהותית הסכם הסכמים תלות שיעור חברה חברות מניות פעילות יצרן יבואן מפיץ שליטה השקעה'.split()
def extracted(t):
    words=set(re.findall(r'[א-ת]+',t))
    # exact checksum-backed corporate numbers only, not all IDs.
    ids={x for x in re.findall(r'(?<!\d)5\d{8}(?!\d)',t) if valid(x)}
    return words&set(TERMS),ids,len(re.findall('[א-ת]',t))
def main():
    p=argparse.ArgumentParser();p.add_argument('cache',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    if any((p/'.git').exists() for p in (a.out.resolve(),*a.out.resolve().parents)):raise ValueError('private output outside git required')
    a.out.mkdir(parents=True,exist_ok=True)
    parser=DoclingPdfParser();results=[];errors=[]
    for f in sorted(a.cache.glob('*.pdf')):
        try:
            with fitz.open(f) as doc:
                # 4 predetermined locations across document, not chosen by extractor result.
                count=len(doc);pages=sorted({0,count//4,count//2,3*count//4})
                small=fitz.open()
                for page in pages:small.insert_pdf(doc,from_page=page,to_page=page)
                tmp=a.out/'_pdf_subset.pdf';small.save(tmp);small.close()
                t=time.perf_counter();parsed=parser.load(tmp);load_t=time.perf_counter()-t
                for i,page in enumerate(pages):
                    t=time.perf_counter();base=doc[page].get_text();ts=time.perf_counter()-t
                    t=time.perf_counter();enh='\n'.join(c.text for c in parsed.get_page(i+1).textline_cells);td=time.perf_counter()-t
                    ref=subprocess.run(['pdftotext','-f',str(page+1),'-l',str(page+1),str(f),'-'],capture_output=True,check=True,timeout=25).stdout.decode('utf8','replace')
                    rt,ri,rc=extracted(ref);bt,bi,bc=extracted(base);et,ei,ec=extracted(enh)
                    results.append([f.name,page+1,len(rt),len(rt&bt),len(rt&et),len(rt&(bt|et)),len(ri),len(ri&bi),len(ri&ei),len(ri&(bi|ei)),rc,bc,ec,round(ts,5),round(td+load_t/len(pages),5),len(et-rt),len(bt-rt)])
                parsed.unload();tmp.unlink(missing_ok=True)
        except Exception as e:errors.append([f.name,type(e).__name__])
        print(f.name,len(results),flush=True)
    write(a.out,'pdf_sample','file page ref_terms pymupdf_terms docling_terms union_terms ref_ids pymupdf_ids docling_ids union_ids ref_he_chars pymupdf_he_chars docling_he_chars pymupdf_seconds docling_seconds docling_extra_terms pymupdf_extra_terms',results)
    write(a.out,'pdf_errors','file error',errors)
    metrics=dict(files=len({r[0] for r in results}),pages=len(results),errors=len(errors),reference_term_occurrences=sum(r[2] for r in results),pymupdf_same=sum(r[3] for r in results),docling_same=sum(r[4] for r in results),union_same=sum(r[5] for r in results),reference_id_occurrences=sum(r[6] for r in results),pymupdf_ids=sum(r[7] for r in results),docling_ids=sum(r[8] for r in results),union_ids=sum(r[9] for r in results),docling_additional_terms=sum(r[5]-r[3] for r in results),docling_additional_ids=sum(r[9]-r[7] for r in results),pymupdf_seconds=round(sum(r[13] for r in results),3),docling_seconds=round(sum(r[14] for r in results),3))
    (a.out/'pdf_summary.json').write_text(json.dumps(metrics,indent=2));print(metrics)
if __name__=='__main__':main()
