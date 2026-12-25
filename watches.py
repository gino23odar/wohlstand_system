"""Opt-in checks share the existing lease, retry and stale-write rules."""
import time

import jobs
import strategy


def arm(db, kind, edit, network=True, remove=False):
    ref = strategy.change(db, kind, edit, remove)
    item = ref["id"]
    db.execute("DELETE FROM watch_slot WHERE item=?", (item,))
    if not remove and network:
        db.execute("INSERT INTO watch_slot(item,kind,revision,due) VALUES(?,?,?,0)",
                   (item, kind, ref["version"]))
    return ref


def due(db, now):
    for item, kind, revision, at in db.execute(
            "SELECT item,kind,revision,due FROM watch_slot WHERE due<=? ORDER BY due LIMIT 10", (now,)).fetchall():
        if db.execute("UPDATE watch_slot SET due=? WHERE item=? AND due=? AND revision=?",
                      (now+jobs.DAY, item, at, revision)).rowcount:
            jobs.enqueue(db, kind, item, revision, 2, str(time.time_ns()))


def request_check(db, kind, item):
    if not db.execute("UPDATE watch_slot SET due=0 WHERE item=? AND kind=?", (item,kind)).rowcount:
        raise ValueError("Check is unavailable.")
    due(db, time.time())


def status(db, kind):
    return {r["item"]: dict(r) for r in db.execute("SELECT * FROM watch_slot WHERE kind=?", (kind,))}


def execute(db, job, fetch):
    import discovery
    import signals
    handlers = {"feed": discovery.prepare, "signal": signals.prepare}
    row = db.execute("SELECT revision FROM watch_slot WHERE item=?", (job["item"],)).fetchone()
    if not row or row[0] != job["revision"]:
        return jobs.finish(db, job)
    try:
        conf = strategy.get(db, job["action"], job["item"])
        apply = handlers[job["action"]](db, conf, fetch)
    except Exception as exc:
        return jobs.finish(db, job, error="Check failed. Verify format and address. " + type(exc).__name__)

    def commit(conn):
        count = apply(conn)
        conn.execute("UPDATE watch_slot SET checked=?,message=? WHERE item=?",
                     (time.time(), f"{count} new", job["item"]))

    return jobs.finish(db, job, commit)
