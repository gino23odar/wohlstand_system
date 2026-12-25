"""Hypothetical receipts. No real customers, credentials or network requests."""
import argparse
from dataclasses import asdict
import json
from engine import Planner, Rule, assess
from schedule import Task, schedule

OUTCOME = "monthly API reliability report"


def receipt(customer, recurring=True, active=True, outcome=OUTCOME):
    cadence = "recurring" if recurring else "one-off"
    return dict(topic="payments", origin=customer, active=active,
                locator=f"Illustrative ledger / account {customer} / service line",
                excerpt=f"{customer} paid for {outcome} ({cadence})",
                outcome=outcome, recurring=recurring, paid=True,
                assessment=assess(0, 0, 0, "Synthetic ledger entry for this account only"))


def seed():
    sources = {"src/" + c: receipt(c) for c in "ABC"}
    sources["src/threshold"] = dict(
        active=True, topic="rule", origin="illustrative preference",
        locator="Example policy for a software pilot",
        excerpt="Review software only after three customers pay for the same recurring outcome.",
        threshold=3, assessment=assess(None, None, None, "A configurable policy, not empirical evidence"))
    sources["src/goal"] = dict(
        active=True, topic="aim", origin="example owner", locator="Illustrative personal goal",
        excerpt="Grow recurring service revenue.",
        assessment=assess(None, None, None, "An illustrative preference"))
    return sources


def count_payments(records):
    # Two receipts from one buyer are one signal. Do not guess between conflicting entries.
    buyers = {}
    for rec in records.values():
        if rec["outcome"] != OUTCOME:
            continue
        buyers.setdefault(rec["origin"], set()).add((rec["paid"], rec["recurring"]))
    qualifying = sorted(c for c, states in buyers.items() if states == {(True, True)})
    return dict(count=len(qualifying), customers=qualifying,
                disputed=sorted(c for c, states in buyers.items() if len(states) > 1))


def policy(records):
    values = {s["threshold"] for s in records.values()}
    if len(values) != 1:
        return {"threshold": None}
    value = values.pop()
    if type(value) is not int or value < 1:
        raise ValueError("Threshold must be a positive integer")
    return {"threshold": value}


def decide(inputs):
    claim, threshold = inputs["claim"], inputs["policy"]["threshold"]
    if threshold is None or claim["disputed"]:
        return {"state": "review"}
    return {"state": "eligible" if claim["count"] >= threshold else "validate"}


STEPS = {
    "eligible": ("Map the shared workflow", "Review a small prototype", "Document one repeatable workflow",
                 "Compare customer inputs", "Map the common steps", "Draft a prototype checklist"),
    "validate": ("Find another repeat buyer", "Continue manual delivery", "Test demand with another buyer",
                 "Shortlist repeat buyers", "Draft a tailored offer", "Prepare discovery questions"),
    "review": ("Resolve the evidence gap", "Hold the prototype decision", "Reconcile the evidence",
               "Inspect conflicting inputs", "Verify the decision rule", "Write a review note")
}


def plan_text(parent, index):
    def apply(inputs):
        state = inputs[parent]["state"]
        return {"state": state, "title": STEPS[state][index]}
    return apply


def task_list(inputs):
    state = inputs["week"]["state"]
    a, b, c = STEPS[state][3:]
    return {"tasks": [asdict(t) for t in [
        Task(state + "-1", a, 30, 80),
        Task(state + "-2", b, 45, 70, (state + "-1",)),
        Task(state + "-3", c, 30, 60, (state + "-2",))]]}


def rules():
    return {
        "claim": Rule("claim", {}, count_payments, "payments"),
        "policy": Rule("decision rule", {}, policy, "rule"),
        "decision": Rule("conclusion", {"claim": ("count", "disputed"),
                                        "policy": ("threshold",)}, decide),
        "short": Rule("2027-28", {"decision": ("state",)}, plan_text("decision", 0)),
        "medium": Rule("2029-31", {"decision": ("state",)}, plan_text("decision", 1)),
        "long": Rule("2032-36", {}, lambda x: {
            "title": next(iter(x.values()))["excerpt"] if len(x) == 1 else "Review long-term goal"
        }, "aim"),
        "week": Rule("weekly milestone", {"short": ("state",)}, plan_text("short", 2)),
        "backlog": Rule("task proposals", {"week": ("state",)}, task_list),
        "delivery": Rule("standing commitment", {}, lambda _: {
            "task": asdict(Task("delivery", "Review delivery notes", 15, 100))})
    }


def tasks(snapshot):
    return [Task(**snapshot["delivery"]["task"])] + [
        Task(**record) for record in snapshot["backlog"]["tasks"]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--third", choices=["repeat", "one-off", "exclude", "conflict"], default="one-off")
    parser.add_argument("--minutes", type=int, default=90)
    parser.add_argument("--full", action="store_true", help="Recompute every rule in the second run")
    parser.add_argument("--why", choices=list(rules()), help="Trace a node to exact accepted source records")
    args = parser.parse_args()
    if args.minutes < 0:
        parser.error("--minutes must be nonnegative")
    g = Planner(rules())
    g.accept(g.preview(seed()), "Synthetic starting point")
    updates = {"repeat": {}, "one-off": {"src/C": receipt("C", False)},
               "exclude": {"src/C": receipt("C", active=False)},
               "conflict": {"src/C2": receipt("C", False)}}[args.third]
    draft = g.preview(updates, full=args.full)
    print("Evaluated:", ", ".join(draft.evaluated) or "nothing")
    print("Changed values:", ", ".join(g.diff(draft)) or "none")
    g.accept(draft, "Accept example in this temporary database")
    state = g.snapshot()
    print("Confirmed customers:", state["claim"]["count"])
    for key in ("short", "medium", "long", "week"):
        print(key, "->", state[key]["title"])
    work = tasks(state)
    titles = {t.key: t.title for t in work}
    day = schedule(work, [(0, args.minutes)] if args.minutes else [])
    for start, end, item in day["blocks"]:
        print(f"  minutes {start:>3}-{end:>3}  {titles[item]}")
    print("Later:", ", ".join(titles[key] for key in day["backlog"]) or "nothing")
    if args.why:
        print(json.dumps(g.why(args.why, latest=True), indent=2, ensure_ascii=False))
    g.db.close()


if __name__ == "__main__":
    main()
