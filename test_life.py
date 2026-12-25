from datetime import datetime, timedelta

import app
import jobs
import life
import planning
from schedule import schedule, Task
from test_app import Setup


class ProfileTests(Setup):
    def profile(self):
        return self.c.get("/api/profile").json()["profile"]

    def submit(self, profile, confirmed=False):
        return self.c.post("/api/profile", json={"profile": profile, "authorize_intensive": confirmed})

    def test_private_profile_persists_without_changing_evidence_or_prompts(self):
        before = self.home()
        original = app.make_prompt(self.db, "reliability")
        p = self.profile()
        self.assertEqual(len(p["weights"]), 10)
        self.assertIsNone(p["intensive"])
        self.assertEqual(p["links"], {})
        p.update(name="Sample Tester", purpose="Private objective 702")
        p["links"]["reliability"] = "career"
        self.assertEqual(self.submit(p).json(), {"version": 1})
        jobs.init(self.path)
        with jobs.connect(self.path) as db:
            self.assertEqual(life.read(db).purpose, p["purpose"])
            self.assertEqual(app.make_prompt(db, "reliability"), original)
        self.assertEqual(before["goals"], self.home()["goals"])
        self.assertEqual(before["base"], self.home()["base"])
        for route in ("home", "events", "operations"):
            self.assertNotIn(p["purpose"], self.c.get("/api/" + route).text)
        self.assertEqual(self.submit(p).status_code, 400)
        self.assertEqual(self.profile()["version"], 1)

    def test_validation(self):
        for edit in (dict(links={"missing": "career"}), dict(links={"reliability": "other"}),
                     dict(minutes=-1), dict(minutes=10081), dict(minutes=True), dict(weights={}),
                     dict(weights={**life.BASELINE, "wealth": 11}), dict(extra=True)):
            self.assertIn(self.submit({**self.profile(), **edit}).status_code, (400, 422))
        p = self.profile()
        goal = dict(label="Time", unit="h", target="6", direction="at_least")
        for change in (dict(limit="7"), dict(current="NaN"), dict(target="1e3"), dict(target=1.001)):
            p["objectives"]["time"] = {**goal, **change}
            self.assertEqual(self.submit(p).status_code, 422)
        self.assertEqual(self.profile()["version"], 0)

    def test_intensive_needs_new_consent_for_each_period_and_expires(self):
        today = datetime.now(planning.TZ).date()
        start = today + timedelta(days=2)
        p = self.profile()
        p["intensive"] = dict(start=str(start), end=str(start + timedelta(days=28)))
        self.assertEqual(self.submit(p, True).status_code, 422)
        p["intensive"]["end"] = str(start)
        self.assertEqual(self.submit(p).status_code, 400)
        self.assertEqual(self.submit(p, True).status_code, 200)
        strategy = life.Strategy(self.db, today)
        self.assertEqual(strategy.mode(today), "baseline")
        self.assertEqual(strategy.mode(start), "intensive")
        self.assertEqual(strategy.mode(start + timedelta(days=1)), "baseline")
        task = Task("project:one", "First", 30, 6)
        strategy.profile.links["project"] = "wealth"
        first = strategy.rank(task, 0)
        self.assertEqual(strategy.rank(task, 2880), first + 30)
        self.assertEqual(strategy.rank(task, 4320), first)
        p = self.profile()
        p["intensive"]["end"] = str(start + timedelta(days=1))
        self.assertEqual(self.submit(p).status_code, 400)
        p["intensive"] = None
        self.assertEqual(self.submit(p).status_code, 200)
        p = self.profile()
        p["intensive"] = dict(start=str(today - timedelta(days=1)), end=str(today))
        self.assertEqual(self.submit(p, True).status_code, 400)

    def test_limit_checks_and_target_direction(self):
        o = life.Objective(label="Commute", unit="h", target="1.5", direction="at_most", limit="2")
        self.assertEqual([o.status(v) for v in [None, "2.01", "2", "1.50"]],
                         ["check", "protect", "working", "met"])
        self.assertEqual(life.Objective(label="Books", unit="count", target="2",
                                       direction="at_least").status(None), "unknown")

    def test_priority_changes_preserve_research_done_and_prerequisites(self):
        now = datetime.now(planning.TZ).replace(hour=6, minute=0)
        cfg = {**self.home()["goals"][0]["config"], "priority": 1}
        self.post("apply", dict(operation="brief", brief=cfg, scope="rest", base=4))
        self.post("tasks", {"branch": "rest", "title": "Check in", "minutes": 15, "priority": 2})
        p = self.profile()
        p.update(links={"reliability": "wealth", "rest": "time"}, minutes=30,
                 intensive={"start": str(now.date()), "end": str(now.date())})
        self.assertEqual(self.submit(p, True).status_code, 200)
        initial = planning.summary(self.db, now)
        self.assertEqual(initial["strategy"]["mode"], "intensive")
        self.assertTrue(initial["schedule"]["blocks"][0][2].startswith("reliability:"))
        p = self.profile()
        p["objectives"]["time"] = dict(label="Free hours", target="20", limit="8",
                                       current="7", unit="h", direction="at_least")
        self.assertEqual(self.submit(p).status_code, 200)
        changed = planning.summary(self.db, now)
        self.assertEqual(changed["strategy"]["mode"], "protective")
        self.assertEqual(changed["goals"], initial["goals"])
        blocks = changed["schedule"]["blocks"]
        self.assertEqual(len(blocks), 2)
        self.assertTrue(all(key.startswith("rest:") for _, _, key in blocks))
        self.post("done", dict(key=blocks[0][2], done=True))
        p = self.profile()
        p["objectives"]["time"]["current"] = "8"
        p["minutes"] = 0
        self.assertEqual(self.submit(p).status_code, 200)
        after = planning.summary(self.db, now)
        self.assertEqual(after["strategy"]["mode"], "intensive")
        self.assertFalse(after["schedule"]["blocks"])
        self.assertTrue(next(t["done"] for t in after["tasks"] if t["key"] == blocks[0][2]))

    def test_budget_keeps_later_windows_and_checks_pins(self):
        tasks = [Task("a", "Review", 30, 2), Task("b", "Write", 15, 3, ("a",))]
        windows = [(10, 20), (50, 100)]
        self.assertEqual(schedule(tasks, windows, budget=30)["blocks"], [(50, 80, "a")])
        self.assertEqual(schedule(tasks, windows, budget=0, pins={"a": 50})["conflicts"], ["a"])
        with self.assertRaises(ValueError):
            schedule(tasks, windows, budget=-1)
