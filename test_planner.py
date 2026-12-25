from graphlib import CycleError
from itertools import product
import tempfile
from pathlib import Path
import unittest

from engine import Planner, Rule, assess
from example import receipt, rules, seed, tasks
from schedule import schedule, Task


class EngineChecks(unittest.TestCase):
    def setUp(self):
        self.g = Planner(rules())
        self.addCleanup(self.g.db.close)
        self.g.accept(self.g.preview(seed()), "baseline")

    def apply(self, edits):
        d = self.g.preview(edits)
        self.g.accept(d, "test")
        return d

    def test_preview_does_not_publish(self):
        d = self.g.preview({"src/C": receipt("C", False)})
        self.assertEqual(self.g.snapshot()["decision"]["state"], "eligible")
        self.assertEqual(self.g.diff(d)["decision"][1]["state"], "validate")
        self.assertNotIn("long", d.evaluated)
        self.assertNotIn("delivery", d.evaluated)
        self.assertIn("medium", d.evaluated)
        self.assertIn("backlog", d.evaluated)

    def test_history_survives_exclusion(self):
        self.apply({"src/C": receipt("C", active=False)})
        self.assertEqual(self.g.snapshot(1)["claim"]["count"], 3)
        self.assertEqual(self.g.snapshot()["claim"]["count"], 2)
        self.assertEqual(self.g.why("long")["revision"], 1)
        self.assertEqual(len(self.g.why("claim")["inputs"]), 2)
        self.assertEqual(len(self.g.why("claim", version=1)["inputs"]), 3)
        self.apply({"src/C": receipt("C")})
        self.assertEqual(self.g.snapshot(), self.g.snapshot(1))

    def test_duplicate_is_not_another_buyer(self):
        d = self.apply({"src/extra": receipt("A")})
        self.assertEqual(d.evaluated, ("claim",))
        self.assertEqual(self.g.snapshot()["claim"]["count"], 3)
        self.assertEqual(len(self.g.why("claim")["inputs"]), 4)

    def test_new_source_and_early_stop(self):
        d = self.apply({"src/D": receipt("D")})
        self.assertEqual(self.g.snapshot()["claim"]["count"], 4)
        self.assertEqual(d.evaluated, ("claim", "decision"))
        self.assertEqual(self.g.why("backlog")["revision"], 1)
        self.assertEqual(self.g.why("short")["inputs"][0]["revision"], 1)
        self.assertEqual(self.g.why("short", latest=True)["inputs"][0]["revision"], 2)

    def test_changed_topic_removes_old_contribution(self):
        d = self.apply({"src/A": dict(receipt("A"), topic="other")})
        self.assertIn("claim", d.evaluated)
        self.assertEqual(self.g.snapshot()["claim"]["count"], 2)

    def test_wrong_outcome_is_not_counted(self):
        self.apply({"src/A": receipt("A", outcome="weekly training")})
        self.assertEqual(self.g.snapshot()["claim"]["count"], 2)

    def test_conflict_is_reviewable(self):
        self.apply({"src/other": receipt("B", False)})
        self.assertEqual(self.g.snapshot()["claim"]["disputed"], ["B"])
        self.assertEqual(self.g.snapshot()["decision"]["state"], "review")

    def test_changed_policy(self):
        d = self.apply({"src/threshold": dict(seed()["src/threshold"], threshold=4,
                                              excerpt="Updated review threshold of four")})
        self.assertEqual(self.g.snapshot()["decision"]["state"], "validate")
        self.assertNotIn("claim", d.evaluated)
        self.assertNotIn("long", d.evaluated)

    def test_no_policy(self):
        self.apply({"src/threshold": dict(seed()["src/threshold"], active=False)})
        self.assertEqual(self.g.snapshot()["decision"]["state"], "review")

    def test_noop(self):
        self.assertFalse(self.apply(seed()).evaluated)
        self.assertEqual(self.g.version(), 1)

    def test_full_refresh_is_equivalent(self):
        for a, b, c in product((True, False, None), repeat=3):
            self.apply({"src/" + k: receipt(k, flag is True, active=flag is not None)
                        for k, flag in zip("ABC", (a, b, c))})
            d = self.g.preview(full=True)
            self.assertEqual(set(d.evaluated), set(rules()))
            self.assertEqual(self.g.diff(d), {})
        self.g.accept(d, "full")
        self.assertEqual(self.g.why("long")["revision"], self.g.version())

    def test_reject_stale_draft(self):
        d = self.g.preview({"src/A": receipt("A", False)})
        self.apply({"src/B": receipt("B", False)})
        with self.assertRaises(ValueError):
            self.g.accept(d, "wrong version")
        self.assertEqual(self.g.snapshot()["claim"]["customers"], ["A", "C"])

    def test_failed_rule_has_no_partial_effect(self):
        with self.assertRaises(ValueError):
            self.g.preview({"src/threshold": dict(seed()["src/threshold"], threshold=0)})
        self.assertEqual(self.g.version(), 1)

    def test_cyclic_rules(self):
        with self.assertRaises(CycleError):
            Planner({"a": Rule("goal", {"b": ("x",)}, dict),
                     "b": Rule("goal", {"a": ("x",)}, dict)})

    def test_assessment(self):
        self.assertEqual(assess(2, 1, 1, "Seller's case study")["risk"], "high")
        self.assertEqual(assess(0, None, 1, "Missing sample data")["risk"], "unknown")
        with self.assertRaises(ValueError):
            assess(3, 1, 0, "invalid")
        d = self.apply({"src/A": dict(receipt("A"), assessment=assess(2, 1, 2, "Review"))})
        self.assertEqual(d.evaluated, ("claim",))

    def test_reopen(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "project.db"
            g = Planner(rules(), path)
            g.accept(g.preview(seed()), "baseline")
            g.db.close()
            h = Planner(rules(), path)
            try:
                self.assertEqual(h.snapshot(), self.g.snapshot())
                self.assertEqual(h.db.execute("PRAGMA foreign_key_check").fetchall(), [])
                self.assertEqual(h.db.execute("SELECT count(*) FROM current_item").fetchone()[0],
                                 len(h.snapshot()))
            finally:
                h.db.close()


class SchedulingChecks(unittest.TestCase):
    def setUp(self):
        self.g = Planner(rules())
        self.addCleanup(self.g.db.close)
        self.g.accept(self.g.preview(seed()), "baseline")
        self.work = tasks(self.g.snapshot())

    def test_availability_only(self):
        for minutes in range(1, 151):
            day = schedule(self.work, [(0, minutes)])
            self.assertTrue(all(0 <= a < b <= minutes for a,b,_ in day["blocks"]))
            self.assertTrue(all(a[1] <= b[0] for a,b in zip(day["blocks"], day["blocks"][1:])))
            self.assertEqual(len(day["blocks"]) + len(day["backlog"]), len(self.work))
        self.assertEqual(self.g.version(), 1)
        self.assertEqual(len(schedule(self.work, [(0,45)])["blocks"]), 2)

    def test_no_time(self):
        self.assertFalse(schedule(self.work, [])["blocks"])

    def test_done_and_pinned(self):
        result = schedule(self.work, [(0, 120)], done={"eligible-1"}, pins={"delivery": 50})
        self.assertIn((50, 65, "delivery"), result["blocks"])
        self.assertIn((0, 45, "eligible-2"), result["blocks"])
        self.assertNotIn("eligible-1", str(result))

    def test_invalid_pin(self):
        result = schedule(self.work, [(0, 30)], pins={"delivery": 20})
        self.assertEqual(result["conflicts"], ["delivery"])
        self.assertFalse(result["blocks"])

    def test_multiple_days_and_prerequisites(self):
        out = schedule(self.work, [(0, 45), (1440, 1515)])
        self.assertEqual(out["blocks"], [(0,15,"delivery"),(15,45,"eligible-1"),
                                         (1440,1485,"eligible-2"),(1485,1515,"eligible-3")])

    def test_conflicting_windows(self):
        with self.assertRaises(ValueError):
            schedule(self.work, [(0,50),(40,80)])

    def test_blocked_work(self):
        result = schedule([Task("b", "blocked", 15, 1, ("a",))], [(0,30)])
        self.assertEqual(result["backlog"], ["b"])

    def test_task_cycles(self):
        with self.assertRaises(CycleError):
            schedule([Task("a","A",20,1,("b",)), Task("b","B",10,1,("a",))], [])


if __name__ == "__main__":
    unittest.main()
