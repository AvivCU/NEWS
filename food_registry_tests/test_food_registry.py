import unittest
import tempfile
from pathlib import Path
import food_registry_watch as f
T1="2026-11-01T06:00:00+00:00"
T2="2026-11-02T06:00:00+00:00"
T3="2026-11-03T06:00:00+00:00"
def row(city="חיפה",activity=None,site="1"):
    return {"name":"דוגמה בעמ","identity":"דוגמה בעמ","city":city,"site":site,"type":"מפעל מזון","activity":activity or ["יצור לחם"],"gmp":"0"}
class FoodTests(unittest.TestCase):
    def base(self):
        return f.transition("manufacturers",None,{"1":row()},5000,T1)[0]
    def test_baseline(self):
        self.assertEqual(self.base()["events"],[])
    def test_added_site_confirmed(self):
        current={"1":row(),"2":row("אשדוד",site="2")}
        state,ev=f.transition("manufacturers",self.base(),current,5001,T2)
        self.assertEqual(ev,[])
        self.assertEqual(state["pending"][0]["event_type"],"additional_site_observed")
        state,ev=f.transition("manufacturers",state,current,5001,T3)
        self.assertEqual(len(ev),1)
        self.assertEqual(ev[0]["priority"],"high")
        self.assertIsNone(ev[0]["event_date"])
        self.assertFalse(ev[0]["eligible_for_monday"])
    def test_reissue(self):
        self.assertEqual(f.candidates("manufacturers",{"1":row()},{"2":row()},T2,set())[0]["event_type"],"possible_reissue")
    def test_activity(self):
        self.assertEqual(f.candidates("manufacturers",{"1":row()},{"1":row(activity=["יצור לחם","יצור גלידה"])},T2,set())[0]["event_type"],"licensed_activity_added")
    def test_no_change(self):
        self.assertFalse(f.candidates("manufacturers",{"1":row()},{"1":row()},T2,set()))
    def test_partial(self):
        with self.assertRaises(ValueError):f.transition("manufacturers",self.base(),{},4000,T2)
    def test_transient(self):
        baseline={"1":row(),**{str(i):{**row(),"identity":str(i),"name":"fixture "+str(i)} for i in range(10,30)}}
        base,_=f.transition("manufacturers",None,baseline,5000,T1)
        new={**baseline,"2":row("אשדוד",site="2")}
        s,_=f.transition("manufacturers",base,new,5001,T2)
        _,e=f.transition("manufacturers",s,baseline,5000,T3)
        self.assertEqual(e,[])
    def test_private_identifier(self):
        self.assertEqual(f.hp("123456782"),"")
    def test_renewal_ignored(self):
        base={"_id":1,"license":1,"title":"דוגמה בע\"מ","Addr":"רחוב 1","city":"חיפה","accountType":"מפעל מזון","ProductActivityFoodType":"יצור לחם","gmpstatuscode":0,"expire_date":"2026-12-31"}
        a=f.canonical("manufacturers",[base]);b=f.canonical("manufacturers",[{**base,"expire_date":"2027-12-31"}])
        self.assertEqual(a,b)
    def test_importer_registration(self):
        b={"name":"דוגמה בעמ","identity":"514000000","hp":"514000000","type":"רגיל","naut":"לא","trust":"לא"}
        e=f.candidates("importers",{},{"1":b},T2,set())[0]
        self.assertEqual(e["event_type"],"import_registration_first_observed")
        self.assertEqual(e["priority"],"review")
    def test_duplicate_page(self):
        _,_,fields,_=f.SOURCES["manufacturers"]
        r={k:1 for k in fields}
        def fetch(action,params):return {"total":3000,"records":[r,r],"fields":[{"id":k} for k in fields]}
        with self.assertRaises(ValueError):f.download("manufacturers",fetch)
    def test_portal_partial(self):
        def fetch(method,payload=None):
            return {"totalRows":4909,"pageNumber":0,"manufactors":[]}
        with self.assertRaises(ValueError):f.download_manufacturers(fetch)
    def test_portal_labels(self):
        self.assertEqual(f.portal_labels([{"key":5,"value":"לחם"}]),["לחם"])
    def test_group_addition(self):
        a={**row(),"product_groups":["לחם"]}
        b={**a,"product_groups":["לחם","עוגות"]}
        events=f.candidates("manufacturers",{"1":a},{"1":b},T2,set())
        self.assertEqual([x["event_type"] for x in events],["licensed_product_group_added"])
    def test_same_site_many_licences(self):
        old={"1":row()}
        new={**old,"2":row("אשדוד",site="2"),"3":row("אשדוד",site="2")}
        events=f.coalesce(f.candidates("manufacturers",old,new,T2,set()))
        self.assertEqual(len(events),1)
        self.assertEqual(events[0]["registry_ids"],["2","3"])
        self.assertEqual(len(events[0]["evidence"]),2)
    def test_site_with_no_activity_not_high(self):
        old={"1":row()}
        new={**old,"2":{**row("אשדוד",site="2"),"activity":[]}}
        self.assertNotEqual(f.candidates("manufacturers",old,new,T2,set())[0]["priority"],"high")
    def test_existing_city_not_high(self):
        old={"1":row(),"2":row("אשדוד",site="2")}
        new={**old,"3":row("אשדוד",site="3")}
        self.assertNotEqual(f.candidates("manufacturers",old,new,T2,set())[0]["priority"],"high")
    def test_real_nested_fields(self):
        self.assertEqual(f.portal_labels([{"productActivityFoodType":"אחסון"}]),["אחסון"])
        self.assertEqual(f.portal_labels([{"code":123,"productName":"גלידה"}]),["גלידה"])
    def test_durable_outbox_and_stale_source(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            current={"1":row(),"2":row("אשדוד",site="2")}
            s,_=f.transition("manufacturers",self.base(),current,5001,T2)
            s,confirmed=f.transition("manufacturers",s,current,5001,T3)
            f.atomic(root/"manufacturers.json",s)
            a=f.build_outbox(root,{"manufacturers":{"status":"ok"}},T3)
            b=f.build_outbox(root,{"manufacturers":{"status":"failed"}},"2026-11-04T06:00:00+00:00")
            self.assertEqual(len(a["events"]),1)
            self.assertEqual(a["events"],b["events"])
            self.assertEqual(b["sources"]["manufacturers"]["last_success_at"],T3)
            self.assertEqual(b["sources"]["manufacturers"]["status"],"failed")
            self.assertFalse(b["events"][0]["eligible_for_monday"])
            self.assertEqual(f.build_outbox(root,{},"2026-12-05T06:00:00+00:00")["events"],[])
    def test_outbox_does_not_include_unconfirmed(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            s,_=f.transition("manufacturers",self.base(),{"1":row(),"2":row("אשדוד",site="2")},5001,T2)
            f.atomic(root/"manufacturers.json",s)
            self.assertEqual(f.build_outbox(root,{},T2)["events"],[])
if __name__=="__main__":unittest.main()
