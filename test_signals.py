import jobs
import signals
from test_app import Setup


def series(**kw):
    return {**dict(branch="reliability",title="Orders",unit="units",category="economy",
                   direction="above",threshold="12"),**kw}


class Signals(Setup):
    def test_threshold_crossings_and_dedupe(self):
        ref=self.post("signals",series())
        for v in ["10","12","12.0","13","8"]:
            self.post("signals/record",dict(item=ref["id"],value=v,origin="test reading"))
        history=self.c.get("/api/signals").json()["items"][0]["history"]
        self.assertEqual([x["crossed"] for x in history], [1,0,1,0])
        self.assertEqual(self.home()["base"],4)
        self.assertNotIn("test reading",self.c.get("/api/events").text)
        self.post("signals/remove",ref)
        self.assertFalse(self.c.get("/api/signals").json()["items"])

    def test_fetch_and_checked_value(self):
        ref=self.post("signals",series(url="https://example.org/data",path="/metrics/0/a~1b",
                                       direction="below",category="technology"))
        self.drain(lambda url:'{"metrics":[{"a/b":11.5}]}')
        report=self.c.get("/api/signals").json()
        self.assertEqual(report["items"][0]["history"][0]["value"],"11.5")
        self.assertTrue(report["items"][0]["history"][0]["active"])
        self.assertTrue(report["checks"][ref["id"]]["checked"])
        manual=dict(item=ref["id"],value="7",origin="test")
        self.assertEqual(self.c.post("/api/signals/record",json=manual).status_code,400)

    def test_invalid_and_stale_inputs(self):
        for body in ('true','1.123456','1e9999','NaN','{}'):
            with self.assertRaises(ValueError):
                signals.extract(body,"")
        self.assertEqual(self.c.post("/api/signals",json=series(url="http://local")).status_code,422)
        self.drain()
        ref=self.post("signals",series(url="https://example.org/data"))
        job=jobs.claim(self.db)
        self.post("signals/remove",ref)
        jobs.execute(self.db,job,lambda url:"50")
        self.assertFalse(self.db.execute("SELECT * FROM reading").fetchall())
