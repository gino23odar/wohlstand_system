from datetime import date, timedelta
import json

import reviews
from test_app import Setup
from test_signals import series
from test_finance import balance
import jobs


class Reviews(Setup):
    def report(self):
        result = self.c.get("/api/reviews")
        self.assertEqual(result.status_code,200,result.text[:180])
        return result.json()

    def acknowledge(self, branch="reliability", action="reviewed"):
        row=next(s for s in self.report()["items"] if s["branch"]==branch)
        data=dict(branch=branch,token=row["token"],action=action)
        self.post("reviews",data)
        return data

    def test_weekly_cycle_and_stale_confirmation(self):
        before=self.home()
        stale=self.acknowledge()
        self.assertEqual(self.report()["due"],0)
        self.assertEqual(self.c.post("/api/reviews",json=stale).status_code,400)
        now=date.fromisoformat(before["days"][0]["date"])
        self.assertFalse(reviews.audit(self.db,before,now+timedelta(days=6))[0]["due"])
        self.assertTrue(reviews.audit(self.db,before,now+timedelta(days=7))[0]["due"])
        self.assertEqual(self.home()["goals"],before["goals"])

    def test_changed_evidence_only_reopens_its_goal(self):
        cfg=self.home()["goals"][0]["config"]
        self.post("apply",dict(operation="brief",scope="other",brief=cfg,base=4))
        self.acknowledge()
        self.acknowledge("other")
        self.post("apply",dict(operation="all",scope="reliability",base=5))
        self.assertEqual(self.report()["due"],0)
        self.post("apply",self.change(active=False))
        r=self.report()
        self.assertEqual(r["due"],1)
        self.assertEqual(r["items"][0]["branch"],"reliability")
        self.assertIn("Accepted evidence changed",r["items"][0]["reasons"])
        self.assertEqual(self.home()["reviews_due"],1)

    def test_new_signal_overrides_deferral_once(self):
        ref=self.post("signals",series())
        self.acknowledge(action="defer")
        def read(x):
            self.post("signals/record",dict(item=ref["id"],value=str(x),origin="observation"))
        read(1)
        self.assertEqual(self.report()["due"],0)
        read(14)
        self.assertEqual(self.report()["due"],1)
        self.acknowledge()
        read(15)
        self.assertEqual(self.report()["due"],0)
        read(2)
        self.assertEqual(self.report()["due"],1)

    def test_changed_inputs_prevent_stale_ack_and_stay_private(self):
        row=self.report()["items"][0]
        p=self.c.get("/api/profile").json()["profile"]
        p.update(name="Private identity",minutes=40)
        self.post("profile",{"profile":p})
        ack=dict(branch="reliability",action="reviewed",token=row["token"])
        self.assertEqual(self.c.post("/api/reviews",json=ack).status_code,400)
        self.acknowledge()
        snapshot=self.db.execute("SELECT snapshot FROM review_state").fetchone()[0]
        self.assertNotIn("Private identity",snapshot)
        self.assertTrue(all(len(v)==64 for v in json.loads(snapshot).values()))

    def test_restart_preserves_checkpoints_and_only_linked_finance_matters(self):
        self.acknowledge()
        self.post("finance",dict(version=0,record=balance()))
        self.assertEqual(self.report()["due"],0)
        p=self.c.get("/api/profile").json()["profile"]
        p.update(wealth_source="net_worth",links={"reliability":"wealth"})
        p["objectives"]["wealth"]=dict(label="Net worth",unit="PEN",direction="at_least",target="1000")
        self.post("profile",{"profile":p})
        self.acknowledge()
        jobs.init(self.path)
        self.assertEqual(self.report()["due"],0)
        self.post("finance",dict(version=1,record=balance(day="2024-03-01",cash="5000")))
        self.assertIn("Linked financial position changed",self.report()["items"][0]["reasons"])

    def test_bias_sensitivity_is_advisory(self):
        self.post("apply",self.change(incentives=2,selection=2,framing=2))
        r=self.report()["items"][0]
        self.assertTrue(any("corroboration" in a["message"] for a in r["actions"]))
        self.assertEqual(self.home()["goals"][0]["decision"]["stage"],"ready")
