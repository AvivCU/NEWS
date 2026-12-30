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

from yield_rank import url_category, build_rolling_stats, rank_category_lane
class TestHierarchicalYield(unittest.TestCase):
    def test_category_vs_numeric_path(self):
        self.assertEqual(url_category("https://www.example.com/real-estate/123"),"real-estate")
        self.assertEqual(url_category("https://example.com/123/456"),"")
        self.assertEqual(url_category("https://example.com/article"),"")
    def test_asof_no_future_labels_or_reads(self):
        rows=[
            {"link":"https://a.test/business/1","read_day":"2026-12-20","hit_known_day":"2026-12-21"},
            {"link":"https://a.test/business/2","read_day":"2026-12-21","hit_known_day":"2026-12-25"},
            {"link":"https://a.test/business/3","read_day":"2026-12-25","hit_known_day":"2026-12-25"},
            {"link":"https://a.test/business/4","read_day":"2026-12-01","hit_known_day":"2026-12-02"},
        ]
        h,c=build_rolling_stats(rows,"2026-12-24")
        self.assertEqual(h,{"a.test":(2,1)})
        self.assertEqual(c,{("a.test","business"):(2,1)})
    def test_dedup_across_training_snapshots(self):
        rows=[{"link":"https://a.test/article/1","read_day":"2026-12-20"},
              {"link":"https://a.test/article/1","read_day":"2026-12-21","hit_known_day":"2026-12-22"}]
        self.assertEqual(build_rolling_stats(rows,"2026-12-24")[0],{"a.test":(1,1)})
    def test_category_prior_and_exploration(self):
        a=[{"link":f"https://a.test/sport/{i}"} for i in range(10)]
        b=[{"link":f"https://a.test/business/{i}"} for i in range(10)]
        stats={"a.test":(200,20)}
        categories={("a.test","sport"):(100,0),("a.test","business"):(100,20)}
        r=rank_category_lane(a+b,8,stats,categories,soft_host_cap=1)
        self.assertEqual(r[:2],a[:2]);self.assertEqual(r[2:],b[:6])
    def test_diversity_cap_is_soft(self):
        a=rows("a.test",16);b=rows("b.test",16);c=rows("c.test",16)
        stats={"a.test":(500,100),"b.test":(500,5),"c.test":(500,1)}
        r=rank_category_lane(a+b+c,10,stats,{},soft_host_cap=.4)
        self.assertEqual(r[:2],a[:2]);self.assertEqual(sum(x in a for x in r),4)
        self.assertEqual(len(r),10)
        self.assertEqual(len(rank_category_lane(a,10,stats,{})),10)
    def test_untrained_preserves_order_and_empty_limit(self):
        a=rows("a.test",5);b=rows("b.test",5)
        self.assertEqual(rank_category_lane(a+b,4,{},{}),a[:4])
        self.assertEqual(rank_category_lane(a,0,{},{}),[])
