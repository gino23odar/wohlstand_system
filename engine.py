"""Small single-user reference engine. All rule functions must be pure."""
from dataclasses import dataclass
from graphlib import TopologicalSorter
import json
from pathlib import Path
import sqlite3
from typing import Callable


def encode(obj):
    return json.dumps(obj, allow_nan=False, ensure_ascii=False, sort_keys=True)


def assess(incentives, selection, framing, reason, *, direction="unknown"):
    """Ordinal rubric. A missing rating remains unknown and never becomes zero."""
    scores = [incentives, selection, framing]
    if any(x is not None and (type(x) is not int or not 0 <= x <= 2) for x in scores):
        raise ValueError("Expected 0, 1, 2 or None")
    if not reason.strip():
        raise ValueError("Record your reason")
    risk = "unknown" if None in scores else ("low" if sum(scores) < 2
            else "moderate" if sum(scores) < 4 else "high")
    return dict(incentives=incentives, selection=selection, framing=framing,
                risk=risk, reason=reason, direction=direction)


@dataclass(frozen=True)
class Rule:
    kind: str
    reads: dict[str, tuple[str, ...]]
    calculate: Callable[[dict], dict]
    topic: str | None = None
    temporal_sources: bool = False


@dataclass(frozen=True)
class Draft:
    base: int
    full: bool
    evaluated: tuple[str, ...]
    # Each entry is (item, kind, proposed JSON value, input field map).
    entries: tuple

    @property
    def changed(self):
        return [item for item, *_ in self.entries]


class Planner:
    def __init__(self, rules: dict[str, Rule], path=":memory:", *, connection=None, scope=None):
        self.rules = rules
        for key, rule in rules.items():
            if key.startswith("src/") or any(p not in rules for p in rule.reads):
                raise ValueError("Reserved name or missing dependency")
        self.order = list(TopologicalSorter(
            {k: tuple(r.reads) for k, r in rules.items()}).static_order())
        self.scope = scope
        self.db = connection if connection is not None else sqlite3.connect(path)
        if connection is not None:
            return
        self.db.executescript(Path(__file__).with_name("schema.sql").read_text(encoding="utf8"))

    def version(self):
        return self.db.execute("SELECT coalesce(max(id), 0) FROM run").fetchone()[0]

    def snapshot(self, version=None):
        if self.scope is not None:
            if version is not None and version != self.version():
                raise ValueError("Stale preview. Preview again.")
            rows = self.db.execute("""SELECT h.item, r.value_json FROM head h
                JOIN revision r USING(item,run_id) WHERE h.scope=?""",(self.scope,))
            return {k: json.loads(v) for k,v in rows}
        if version is None:
            version = self.version()
        rows = self.db.execute("""
          SELECT item, value_json FROM revision WHERE (item,run_id) IN
          (SELECT item,max(run_id) FROM revision WHERE run_id<=? GROUP BY item)
        """, (version,))
        return {k: json.loads(v) for k, v in rows}

    def preview(self, edits=None, *, full=False):
        """Use a consistent historical base. Only pass edited source records."""
        base = self.version()
        before = self.snapshot(base)
        now = dict(before)
        dirty_topics, entries, ran = set(), [], []
        for key, update in sorted((edits or {}).items()):
            if not key.startswith("src/"):
                raise ValueError("Only source edits are accepted")
            rec = json.loads(encode(update))
            if type(rec["active"]) is not bool or not rec["topic"]:
                raise ValueError("Invalid source")
            if any(not rec.get(f) for f in ("locator", "excerpt", "origin", "assessment")):
                raise ValueError("Source needs origin, locator, excerpt and assessment")
            old = before.get(key)
            if rec == old:
                continue
            for data in (old, rec):
                if data and data["active"]:
                    dirty_topics.add(data["topic"])
            now[key] = rec
            entries.append((key, "source", encode(rec), {}))

        for key in self.order:
            rule = self.rules[key]
            fields = dict(rule.reads)
            if not (full or key not in before or rule.topic in dirty_topics or any(
                    parent not in before or any(now[parent][f] != before[parent][f] for f in names)
                    for parent, names in fields.items())):
                continue
            inputs = {p: {f: now[p][f] for f in fs} for p, fs in fields.items()}
            if rule.topic:
                # Subscription also catches brand-new sources. Keep inactive data for history.
                for src, rec in sorted(now.items()):
                    if src.startswith("src/") and rec["active"] and rec["topic"] == rule.topic:
                        inputs[src] = rec
                        fields[src] = ("*",)
            ran.append(key)
            result = rule.calculate(json.loads(encode(inputs)))
            if not isinstance(result, dict):
                raise ValueError("Rules return a JSON object")
            now[key] = json.loads(encode(result))
            # Update provenance for a new input even if the decision stayed the same.
            # Only changes to consumed fields cause propagation to the next rule.
            if rule.temporal_sources:
                # This rule consumes the complete active evidence set at one revision.
                # The application reconstructs it by scope and run, not by copying N edges.
                fields = {p: fs for p, fs in fields.items() if not p.startswith("src/")}
            if full or now[key] != before.get(key) or fields or rule.topic:
                entries.append((key, rule.kind, encode(now[key]), fields))
        return Draft(base, full, tuple(ran), tuple(entries))

    def diff(self, draft):
        previous = self.snapshot(draft.base)
        return {k: (previous.get(k), json.loads(v)) for k, _, v, _ in draft.entries
                if previous.get(k) != json.loads(v)}

    def accept(self, draft, reason, on_publish=None):
        """Pass an internally generated Draft only. Reject concurrent edits."""
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if draft.base != self.version():
                raise ValueError("Stale preview. Preview again.")
            if not draft.entries:
                return draft.base
            run = self.db.execute(
                "INSERT INTO run(reason, mode, evaluated_json) VALUES (?,?,?)",
                (reason, "full" if draft.full else "incremental", encode(draft.evaluated))
            ).lastrowid
            for item, kind, value, parents in draft.entries:
                self.db.execute("INSERT INTO revision VALUES (?,?,?,?)", (item, run, kind, value))
                if self.scope is not None:
                    self.db.execute("INSERT OR REPLACE INTO head VALUES(?,?,?,?)",
                                    (item,run,item.split("/")[1],kind))
                for parent, names in parents.items():
                    parent_run = self.db.execute(
                        "SELECT max(run_id) FROM revision WHERE item=?", (parent,)).fetchone()[0]
                    self.db.execute("INSERT INTO lineage VALUES (?,?,?,?,?)",
                                    (item, run, parent, parent_run, encode(names)))
            if on_publish is not None:
                on_publish(self.db,run,draft)
        return run

    def why(self, item, *, version=None, latest=False):
        """Historical inputs by default. latest=True follows current equivalent inputs."""
        cap = self.version() if version is None else version
        def head(k):
            return self.db.execute(
                "SELECT max(run_id) FROM revision WHERE item=? AND run_id<=?", (k, cap)
            ).fetchone()[0]
        def trace(k, rid):
            if rid is None:
                raise KeyError(k)
            data = self.db.execute("SELECT value_json FROM revision WHERE item=? AND run_id=?",
                                   (k, rid)).fetchone()
            links = self.db.execute(
                "SELECT parent,parent_run,fields_json FROM lineage "
                "WHERE child=? AND child_run=? ORDER BY parent", (k, rid)).fetchall()
            return dict(item=k, revision=rid, value=json.loads(data[0]),
                        inputs=[dict(fields=json.loads(fs), **trace(p, head(p) if latest else rev))
                                for p, rev, fs in links])
        return trace(item, head(item))
