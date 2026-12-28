"""Offline quality checks for link eligibility (not rejection of original source records)."""
import argparse, json
from pathlib import Path
import pandas as pd
import pandera.pandas as pa
from signals import valid,day
from validate import write

def supplier(s):
    try:
        v=json.loads(s)
        return isinstance(v,list) and len(v)>0 and isinstance(v[0],str) and any(c.isalpha() for c in v[0])
    except (ValueError,TypeError):return False

def audit(data,out):
    d=pd.read_csv(data/'latest/obudget_contracts_large.csv',dtype=str,keep_default_na=False)
    # Criteria apply to entity linking / value signals only, not raw data validity.
    val=pd.to_numeric(d.volume,errors='coerce');idnum=pd.to_numeric(d.entity_id,errors='coerce')
    tests={
        'unique_order_key':~d.order_id.duplicated(keep=False)&d.order_id.ne(''),
        'corporate_hp':d.entity_id.map(valid),
        'supplier_text':d.supplier_name.map(supplier),
        'valid_order_date':d.order_date.map(day).ne(''),
        'volume_numeric_positive':val.notna()&val.gt(0),
        'volume_not_identical_to_hp':~val.eq(idnum),
    }
    flags=pd.DataFrame(tests)
    # Pandera schema enforces non-null true values on the decision frame.
    schema=pa.DataFrameSchema({k:pa.Column(bool,checks=pa.Check.eq(True)) for k in flags.columns},strict=True)
    try:schema.validate(flags,lazy=True);fail=0
    except pa.errors.SchemaErrors as e:fail=len(e.failure_cases)
    rejected=~flags.all(axis=1)
    write(out,'quality_review','order_id entity_id reason',[(d.loc[i,'order_id'],d.loc[i,'entity_id'],'|'.join(k for k in flags if not flags.loc[i,k])) for i in flags.index[rejected]])
    return dict(rows=len(d),failed_any_for_enrichment=int(rejected.sum()),passed=int((~rejected).sum()),by_check={k:int((~v).sum()) for k,v in tests.items()},pandera_failure_cases=fail,raw_rows_deleted=0)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('data',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    if any((p/'.git').exists() for p in (a.out.resolve(),*a.out.resolve().parents)):raise ValueError('private output outside git required')
    a.out.mkdir(parents=True,exist_ok=True)
    m=audit(a.data,a.out);(a.out/'quality_summary.json').write_text(json.dumps(m,indent=2));print(m)
