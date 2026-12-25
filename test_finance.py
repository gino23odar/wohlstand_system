from datetime import date, timedelta

import app
import finance
import jobs
from test_app import Setup


def balance(day="2024-02-29", cash="500", debt="120", usd=None, rate=None):
    return dict(kind="balance", period=day, rate=rate,
                amounts=dict(liquid=dict(pen=cash, usd=usd), investments=dict(pen="50.05"),
                             other=dict(pen="0"), debt=dict(pen=debt)))


def flow(month="2024-02", income="2000", expenses="800"):
    return dict(kind="flow", period=month,
                amounts=dict(income=dict(pen=income), expenses=dict(pen=expenses)))


class FinanceTests(Setup):
    def view(self):
        return self.c.get("/api/finance").json()

    def add(self, record, version, original=None):
        return self.post("finance", dict(record=record, version=version, original=original))

    def remove(self, period, version):
        return self.post("finance/remove", dict(kind="balance", period=period, version=version))

    def test_no_data_and_zero_have_distinct_meanings(self):
        v = self.view()
        self.assertEqual(v["version"], 0)
        self.assertFalse(v["balance"]["items"])
        self.assertFalse(v["flow"]["items"])
        self.assertIsNone(v["runway"])
        self.add(balance(cash="0"), 0)
        self.assertEqual(self.view()["runway"]["reason"], "missing")
        self.add(flow(income="0", expenses="0"), 1)
        v = self.view()
        self.assertEqual(v["runway"], dict(month="2024-02", reason="zero", months=None))
        self.assertEqual(v["balance"]["items"][0]["totals"]["net"], "-69.95")
        self.assertIsNone(v["flow"]["items"][0]["totals"]["savings"])
        self.assertNotIn("change", v["balance"]["items"][0])

    def test_fx_history_order_and_signed_changes(self):
        self.add(balance(usd="10", rate="3.9"), 0)
        self.add(balance("2024-01-10", usd="10", rate="4.0"), 1)
        self.add(flow(expenses="2500"), 2)
        v = self.view()
        latest, previous = v["balance"]["items"]
        self.assertEqual(latest["totals"]["net"], "469.05")
        self.assertEqual(previous["totals"]["net"], "470.05")
        self.assertEqual(latest["change"], "-1.00")
        self.assertEqual(latest["since"], "2024-01-10")
        self.assertEqual(v["flow"]["items"][0]["totals"]["cashflow"], "-500.00")
        self.assertEqual(v["flow"]["items"][0]["totals"]["savings"], "-25.00")
        self.assertEqual(v["runway"]["months"], "0.22")

    def test_half_up_and_usd_only(self):
        record = balance(cash=None, usd="0.01", rate="3.500000")
        record["amounts"]["debt"] = {"usd": "1.01"}
        self.add(record, 0)
        self.assertEqual(self.view()["balance"]["items"][0]["totals"]["net"], "46.55")
        monthly = flow()
        monthly["amounts"]["income"] = {"pen": "90.03", "usd": "1"}
        monthly["rate"] = "3.25"
        self.add(monthly, 1)
        self.assertEqual(self.view()["flow"]["items"][0]["totals"]["income"], "93.28")

    def test_runway_excludes_later_or_partial_expenses(self):
        self.add(balance("2024-03-15"), 0)
        self.add(flow("2024-03", expenses="1"), 1)
        self.assertEqual(self.view()["runway"]["reason"], "missing")
        self.add(flow("2024-02", expenses="125"), 2)
        self.assertEqual(self.view()["runway"]["months"], "4.00")
        self.add(balance("2024-03-31"), 3)
        self.assertEqual(finance.dashboard(self.db, date(2024, 3, 31))["runway"]["month"], "2024-02")
        self.assertEqual(self.view()["runway"]["month"], "2024-03")

    def test_invalid_amounts_dates_and_missing_rate(self):
        wrong = flow()
        del wrong["amounts"]["income"]
        tomorrow = str(date.fromisoformat(self.view()["today"]) + timedelta(days=1))
        for record in [wrong, balance(day="2023-02-29"), balance(day="20240101"), balance(day=tomorrow),
                       flow("2024-13"), flow("2024-02-01"), balance(usd="2"), balance(rate="0"),
                       balance(rate="3.0000001"), balance(cash=None), balance(cash="NaN"),
                       flow(income=1.1), balance(debt="0.001"), balance(debt="-1"),
                       balance(cash="1000000000000"), flow(income="1e12")]:
            res = self.c.post("/api/finance", json=dict(record=record, version=0))
            self.assertIn(res.status_code, (400, 422), record)
        self.assertEqual(self.view()["version"], 0)

    def test_correct_move_and_delete_with_version_checks(self):
        self.add(balance(), 0)
        self.add(balance("2024-02-28"), 1)
        for original, version in [(None, 2), ("2024-02-28", 2), ("2020-01-01", 2), (None, 1)]:
            res = self.c.post("/api/finance", json=dict(record=balance(), version=version, original=original))
            self.assertEqual(res.status_code, 400)
        self.assertEqual(len(self.view()["balance"]["items"]), 2)
        self.add(balance("2024-02-27", cash="60"), 2, "2024-02-28")
        self.add(balance("2024-02-27", cash="90"), 3, "2024-02-27")
        self.assertEqual(self.c.post("/api/finance/remove", json=dict(
            version=3, kind="balance", period="2024-02-29")).status_code, 400)
        self.remove("2024-02-29", 4)
        jobs.init(self.path)
        with jobs.connect(self.path) as db:
            self.assertEqual(finance.latest_net(db), "20.05")
            self.assertEqual(finance.version(db), 5)

    def test_linked_wealth_uses_latest_balance_only_when_requested(self):
        before = self.home()
        prompt = app.make_prompt(self.db, "reliability")
        self.add(balance(cash="987654.32", debt="0"), 0)
        self.assertFalse(self.view()["linked"])
        self.assertEqual(self.home()["strategy"], before["strategy"])
        self.assertEqual(app.make_prompt(self.db, "reliability"), prompt)
        for name in ("home", "events", "operations"):
            self.assertNotIn("987654", self.c.get("/api/" + name).text)
        p = self.c.get("/api/profile").json()["profile"]
        p.update(wealth_source="net_worth", links={"reliability": "wealth"})
        p["objectives"]["wealth"] = dict(label="Net worth", unit="PEN", direction="at_least",
                                         target="1000000", limit="1000")
        self.post("profile", {"profile": p})
        self.assertTrue(self.view()["linked"])
        self.assertEqual(self.c.get("/api/profile").json()["values"]["wealth"], "987704.37")
        self.assertEqual(self.home()["strategy"]["mode"], "baseline")
        self.add(balance("2024-03-01"), 1)
        self.assertEqual(self.home()["strategy"]["mode"], "protective")
        self.remove("2024-03-01", 2)
        self.assertEqual(self.home()["strategy"]["mode"], "baseline")
        self.remove("2024-02-29", 3)
        self.assertEqual(self.c.get("/api/profile").json()["status"]["wealth"], "check")
        self.assertEqual(app.make_prompt(self.db, "reliability"), prompt)
        self.assertEqual(self.home()["goals"], before["goals"])
        for name in ("home", "events", "operations"):
            self.assertNotIn("987654", self.c.get("/api/" + name).text)

    def test_target_gap_handles_missing_negative_and_above_target_values(self):
        p = self.c.get("/api/profile").json()["profile"]
        p["wealth_source"] = "net_worth"
        p["objectives"]["wealth"] = dict(label="Net worth", unit="PEN", direction="at_least",
                                         target="100.00")
        self.post("profile", {"profile": p})
        self.assertIsNone(self.view()["gap"])
        self.add(balance(cash="0"), 0)
        self.assertEqual(self.view()["gap"], "169.95")
        self.add(balance(), 1, "2024-02-29")
        self.assertEqual(self.view()["gap"], "0.00")
        self.assertEqual(self.c.get("/api/profile").json()["status"]["wealth"], "met")

    def test_link_rejects_wrong_units_or_conflicting_readings(self):
        p = self.c.get("/api/profile").json()["profile"]
        p["wealth_source"] = "net_worth"
        self.assertEqual(self.c.post("/api/profile", json={"profile": p}).status_code, 422)
        for unit, reading in [("PEN", "12"), ("USD", None)]:
            p["objectives"]["wealth"] = dict(label="Net worth", unit=unit, direction="at_least",
                                             target="100", current=reading)
            self.assertEqual(self.c.post("/api/profile", json={"profile": p}).status_code, 422)

    def test_cursor_and_comparison_at_page_boundary(self):
        for n in range(finance.PAGE + 1):
            self.add(balance(str(date(2024, 1, 1) + timedelta(days=n)), cash=str(n)), n)
        first = self.view()["balance"]
        self.assertEqual(len(first["items"]), finance.PAGE)
        self.assertEqual(first["items"][-1]["change"], "1.00")
        last = self.c.get("/api/finance/history", params={"kind": "balance", "before": first["before"]}).json()
        self.assertEqual(last["items"][0]["record"]["period"], "2024-01-01")
        self.assertIsNone(last["before"])
        self.assertEqual(last["version"], finance.PAGE + 1)

    def test_local_access_controls_cover_finance(self):
        self.assertEqual(self.c.get("/api/finance", headers={"x-planner": ""}).status_code, 403)
        self.assertEqual(self.c.post("/api/finance", headers={"origin": "https://example.org"},
                                     json=dict(record=flow(), version=0)).status_code, 403)
        self.assertEqual(self.c.get("/api/finance").headers["Cache-Control"], "no-store")
