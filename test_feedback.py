import app
from test_app import Setup


class Feedback(Setup):
    def report(self):
        return self.c.get("/api/feedback").json()

    def test_opt_in_estimates_and_retained_history(self):
        before=app.make_prompt(self.db,"reliability")
        for minutes in (30,35,180):
            r=self.post("tasks",dict(branch="reliability",title="Repeat",minutes=20,priority=4))
            self.post("done",dict(key=r["id"],done=True))
            current=self.report()["records"][0]
            self.post("feedback",dict(id=current["id"],version=0,actual=minutes,
                                      outcome="met",notes="Private notes"))
        report=self.report()
        self.assertEqual(report["suggested"],175)
        self.assertEqual(report["percent"],100)
        self.assertEqual(report["periods"][0]["planned"],60)
        self.assertEqual(self.home()["tasks"][0]["minutes"],30)
        self.post("feedback/calibrate",dict(percent=175,confirm=True))
        self.assertEqual(self.home()["tasks"][0]["minutes"],53)
        self.assertEqual(self.report()["records"][0]["planned"],20)
        self.assertEqual(before,app.make_prompt(self.db,"reliability"))
        self.assertNotIn("Private notes",self.c.get("/api/events").text)
        self.post("feedback/calibrate",dict(percent=100,confirm=True))
        self.assertEqual(self.home()["tasks"][0]["minutes"],30)

    def test_duplicate_completion_reopen_and_stale_observations(self):
        key=self.home()["tasks"][0]["key"]
        for _ in range(2):
            self.post("done",dict(key=key,done=True))
        report=self.report()
        self.assertEqual(len(report["records"]),1)
        edit=dict(id=report["records"][0]["id"],version=0,actual=75,outcome="partial")
        self.post("feedback",edit)
        self.assertEqual(self.c.post("/api/feedback",json=edit).status_code,400)
        self.post("done",dict(key=key,done=False))
        self.assertEqual(self.report()["periods"][0]["completed"],0)
        self.assertEqual(self.report()["records"][0]["actual"],75)
        self.assertEqual(self.c.post("/api/feedback",json={**edit,"version":1}).status_code,400)

    def test_no_implicit_calibration(self):
        for value, confirm in [(110,True),(100,False)]:
            self.assertEqual(self.c.post("/api/feedback/calibrate",
                json=dict(percent=value,confirm=confirm)).status_code,400)
