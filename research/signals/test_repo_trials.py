"""Offline tests. VCR cassette is synthetic, not a claim of live source coverage."""
import tempfile
import unittest
from pathlib import Path
import requests
import vcr
from hypothesis import given, strategies as st, settings
from signals import valid
from repo_trials import checks
from validate import write

class RepoTrialTests(unittest.TestCase):
    @given(st.integers(min_value=0,max_value=9999999),st.integers(min_value=0,max_value=8))
    @settings(max_examples=100,deadline=None)
    def test_hp_single_digit_corruption(self,n,i):
        prefix='5'+str(n).zfill(7)
        hp=next(prefix+str(k) for k in range(10) if valid(prefix+str(k)))
        changed=hp[:i]+str((int(hp[i])+1)%10)+hp[i+1:]
        self.assertFalse(valid(changed))

    def test_schema(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)
            hp=next('50000000'+str(k) for k in range(10) if valid('50000000'+str(k)))
            write(out,'multisource','hp sources',[(hp,2)])
            self.assertEqual(checks(out),{'valid_rows':1,'injected_failures':2})

    def test_vcr_offline_replay(self):
        cassette={'version':1,'interactions':[{'request':{'method':'GET','uri':'https://example.invalid/catalog','body':None,'headers':{}},'response':{'status':{'code':200,'message':'OK'},'headers':{'Content-Type':['application/json']},'body':{'string':'{"items":[]}'}}}]}
        import yaml
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'fixture.yaml'
            p.write_text(yaml.safe_dump(cassette))
            with vcr.use_cassette(str(p), record_mode='none') as c:
                self.assertEqual(requests.get('https://example.invalid/catalog',timeout=1).json(),{'items':[]})
                self.assertEqual(c.play_count,1)

if __name__=='__main__':unittest.main()
