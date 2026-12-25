from test_app import Setup
from test_decisions import option


class Simulations(Setup):
    def parameters(self):
        r = self.post("choices", option(chance=100))
        return dict(choice=r["id"],version=r["version"],starting="500",contribution="50",
                    months=12,payout=6,low=0,middle=0,high=0,seed=1)

    def test_cash_vs_valued_time(self):
        data=self.parameters()
        r=self.post("simulate", data)
        self.assertEqual(r["wait"],[1100]*3)
        self.assertEqual(r["selected"],[2000]*3)
        self.assertEqual(r["scenarios"][1]["advantage"],[800]*3)
        self.assertEqual(self.c.get("/api/finance").json()["version"],0)

    def test_paired_reproducibility(self):
        data={**self.parameters(),"low":-20,"high":15,"starting":"0"}
        r=self.post("simulate",data)
        self.assertEqual(r, self.post("simulate",data))
        self.assertEqual(r["shortfall"],100)
        self.assertLess(r["wait"][0],r["wait"][2])

    def test_invalid_settings_and_stale_version(self):
        d=self.parameters()
        for override in ({"payout":13},{"months":0},{"low":4},{"high":1000},{"version":3}):
            self.assertIn(self.c.post("/api/simulate",json={**d,**override}).status_code,(400,422))
