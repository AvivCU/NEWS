import unittest
from yield_rank import rank_new_lane
def rows(host,n):return [{"link":f"https://{host}/{i}"} for i in range(n)]
class TestYieldRank(unittest.TestCase):
    def test_preserves_exploration_and_budget(self):
        a=rows("low.test",10);b=rows("high.test",10);stats={"low.test":(1000,0),"high.test":(1000,100)}
        r=rank_new_lane(a+b,8,stats)
        self.assertEqual(r[:2],a[:2]);self.assertEqual(r[2:],b[:6]);self.assertEqual(len(r),8)
    def test_empty_training_keeps_order(self):
        a=rows("low.test",10)
        self.assertEqual(rank_new_lane(a,3,{}),a[:3])
    def test_dedup_and_zero_cap(self):
        a=rows("a.test",3)
        self.assertEqual(rank_new_lane(a+a,8,{}),a)
        self.assertEqual(rank_new_lane(a,0,{}),[])
    def test_invalid_training(self):
        with self.assertRaises(ValueError):rank_new_lane(rows("a.test",2),2,{"a.test":(1,2)})
    def test_unknown_host_has_nonzero_prior(self):
        a=rows("low.test",4);b=rows("unseen.test",4);c=rows("high.test",4)
        r=rank_new_lane(a+b+c,6,{"low.test":(100,0),"high.test":(100,20)})
        self.assertEqual(r[0],a[0]);self.assertEqual(r[1:5],c);self.assertEqual(r[5],b[0])
