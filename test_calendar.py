from datetime import datetime
import planning
from test_app import Setup


class Calendar(Setup):
    def setUp(self):
        super().setUp()
        self.first,self.second = [t["key"] for t in self.home()["tasks"][:2]]
        self.day = self.home()["days"][1]["date"]
        self.slot = dict(key=self.first,day=self.day,start=1080)

    def test_focus_and_availability_make_conflict_explicit(self):
        self.post("pins", self.slot)
        view=self.home()
        self.assertIn([2520,2550,self.first], view["schedule"]["blocks"])
        cap=view["capacity"]
        cap["overrides"][self.day]=dict(start=1080,minutes=120,focus=15)
        self.post("capacity",cap)
        revised=self.home()
        self.assertIn("focus",revised["schedule"]["reasons"][self.first])
        self.assertIn(self.first,revised["schedule"]["backlog"])
        self.assertEqual(view["goals"],revised["goals"])
        cap["overrides"][self.day]["minutes"]=0
        self.post("capacity",cap)
        self.assertIn("availability",self.home()["schedule"]["reasons"][self.first])
        pin=view["schedule"]["pins"][self.first]
        self.post("pins",dict(key=self.first,token=pin["token"]))
        self.assertEqual(self.home()["schedule"]["conflicts"],[])

    def test_running_pin_holds_only_remaining_time(self):
        self.post("pins",self.slot)
        now = datetime.fromisoformat(self.day+"T18:10:00").replace(tzinfo=planning.TZ)
        running = planning.summary(self.db,now)["schedule"]
        self.assertIn((1090,1110,self.first),running["blocks"])
        self.assertNotIn(self.first,running["conflicts"])
        late = planning.summary(self.db,now.replace(minute=35))["schedule"]
        self.assertIn(self.first,late["conflicts"])

    def test_pin_guards_and_completion(self):
        for edit in [dict(key=self.second),dict(start=0),dict(day="2001-02-03")]:
            self.assertEqual(self.c.post("/api/pins",json={**self.slot,**edit}).status_code,400)
        self.post("pins",self.slot)
        self.assertEqual(self.c.post("/api/pins",json=self.slot).status_code,400)
        self.post("done",dict(key=self.first,done=True))
        self.assertFalse(self.home()["schedule"]["pins"])

    def test_unrelated_work_still_fits_and_retired_pin_is_releasable(self):
        self.post("pins",self.slot)
        self.post("apply",self.change(active=False))
        now=self.home()["schedule"]
        self.assertTrue(now["blocks"])
        self.assertIn("active plan",now["reasons"][self.first])
        self.post("pins",dict(key=self.first,token=now["pins"][self.first]["token"]))

    def test_cannot_displace_existing_pin(self):
        self.post("pins",{**self.slot,"start":1090})
        extra=self.post("tasks",dict(branch="reliability",title="Overlap",minutes=25,priority=10))
        r=self.c.post("/api/pins",json={**self.slot,"key":extra["id"]})
        self.assertEqual(r.status_code,400)
        self.assertEqual(list(self.home()["schedule"]["pins"]),[self.first])
