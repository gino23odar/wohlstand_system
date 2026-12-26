import app
from test_app import Setup


def option(**changes):
    return {**dict(branch="reliability", title="Pilot", gain="1000", downside="200", chance=70,
                   cost="100", hours="2", hourly="50", reversible=2, compounding=1, quality=1,
                   strategic=1, assumption="Three renewals", reconsider="Renewals decline"), **changes}


class Decisions(Setup):
    def view(self):
        return self.c.get("/api/choices").json()

    def test_costs_and_alternatives(self):
        self.post("choices", option())
        self.post("choices", option(title="Experiment", gain="1500", downside="0", cost="0"))
        r = self.view()
        self.assertEqual(r["items"][0]["net"], "950.00")
        second = r["items"][1]
        self.assertEqual((second["net"],second["worst"],second["best"]), ("440.00","-400.00","800.00"))
        self.assertEqual(second["advantage"], "-510.00")
        self.assertTrue(second["flags"])
        self.assertEqual(second["alternative"], "Experiment")

    def test_evidence_and_time_recheck(self):
        ref = self.post("choices", option(cost="0", downside="0"))
        self.assertEqual(self.view()["leader"], ref["id"])
        self.post("apply", self.change(active=False))
        self.assertIsNone(self.view()["leader"])
        p = self.c.get("/api/profile").json()["profile"]
        self.post("profile", {"profile": {**p,"minutes": 45}})
        self.assertIn("Exceeds", self.view()["items"][0]["flags"][1])

    def test_validation_stale_and_privacy(self):
        before = app.make_prompt(self.db, "reliability")
        ref = self.post("choices",option())
        self.assertEqual(app.make_prompt(self.db, "reliability"), before)
        self.post("choices",option(**ref))
        self.assertEqual(self.c.post("/api/choices/remove", json=ref).status_code, 400)
        self.assertEqual(self.c.post("/api/choices",json=option(chance=101)).status_code, 422)
        self.post("choices/remove", {**ref, "version":2})
        self.assertEqual(self.view()["items"], [])
