"""One-shot isolated research run. Do not point out at a git checkout."""
from pathlib import Path
from datetime import date
import argparse
from replay import replay
from validate import main
from portfolio import run
from context_scan import scan
def review(data,extra,cut,out):
    if any((p/'.git').exists() for p in (out.resolve(),*out.resolve().parents)):
        raise ValueError('Choose a private non-git destination')
    replay(data,extra,cut,out)
    checks=out/'checks'
    main(data,out,cut,checks)
    run(data,cut,checks)
    scan(data,cut,checks)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('data','extra','cut','out'):p.add_argument(n,type=date.fromisoformat if n=='cut' else Path)
    a=p.parse_args();review(a.data,a.extra,a.cut.isoformat(),a.out)
