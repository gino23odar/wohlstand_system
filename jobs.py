"""SQLite task delivery and a separate replayable event journal. No network broker."""
from contextlib import contextmanager
from pathlib import Path
import hashlib
import json
import sqlite3
import threading
import time
import uuid
from math import ceil

ROOT = Path(__file__).parent
DAY = 86400


@contextmanager
def connect(path):
    db = sqlite3.connect(str(path), timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    try:
        yield db
    finally:
        db.close()


def init(path):
    with connect(path) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript((ROOT / "schema.sql").read_text(encoding="utf8"))


def save_text(db, body):
    digest = hashlib.sha256(body.encode()).hexdigest()
    db.execute("INSERT OR IGNORE INTO document VALUES(?,?)", (digest, body))
    return digest


def text_of(db, digest):
    row = db.execute("SELECT body FROM document WHERE digest=?", (digest,)).fetchone()
    if not row:
        raise ValueError("Document is missing")
    return row[0]


def setting(db, k, default):
    row=db.execute("SELECT v FROM settings WHERE k=?", (k,)).fetchone()
    return json.loads(row[0]) if row else default


def set_value(db, k, val):
    db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)",(k,json.dumps(val)))


def emit(db, name, item, rev):
    db.execute("INSERT INTO event(at,name,item,revision) VALUES(?,?,?,?)",
               (time.time(),name,item,rev))


def enqueue(db, action, item, revision, priority=5, suffix=""):
    t=time.time()
    key=f"{action}|{item}|{revision}|{suffix}"
    return db.execute("""INSERT OR IGNORE INTO job
        (key,action,item,revision,priority,created,available) VALUES(?,?,?,?,?,?,?)""",
        (key,action,item,revision,priority,t,t)).rowcount


def claim(db):
    initial=time.perf_counter()
    with db:
        db.execute("BEGIN IMMEDIATE")
        now=time.time()
        db.execute("""UPDATE job SET state=CASE WHEN attempt>=3 THEN 'dead' ELSE 'ready' END,
           lease=NULL,deadline=NULL,err='Expired worker lease',available=?
           WHERE state='running' AND deadline<=?""",(now, now))
        row=db.execute("""SELECT * FROM job WHERE state='ready' AND available<=?
                    ORDER BY priority DESC,available,id LIMIT 1""",(now,)).fetchone()
        if not row:
            return None
        token=uuid.uuid4().hex
        db.execute("""UPDATE job SET state='running', attempt=attempt+1, lease=?,deadline=?,
          started=?, claim_ms=?, wait_ms=? WHERE id=?""",
          (token,now+120,now,1000*(time.perf_counter()-initial),1000*max(0,now-row['available']),row['id']))
    return {**dict(row),"lease":token,"attempt":row["attempt"]+1}


def publish(db, run, draft):
    """Run within the accepted-plan transaction. One event per revision, queue IDs only."""
    for item,kind,raw,_ in draft.entries:
        emit(db,"revised."+kind,item,run)
        if kind!="source" or item.endswith("/brief"):
            continue
        src=json.loads(raw)
        db.execute("""INSERT INTO catalog(item,scope,run_id,active,title,origin,stance,risk)
                    VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(item) DO UPDATE SET
                    run_id=excluded.run_id,active=excluded.active,title=excluded.title,
                    origin=excluded.origin,stance=excluded.stance,risk=excluded.risk""",
                   (item,src["topic"],run,src["active"],src["title"],src["origin"],
                    src["stance"],src["assessment"]["risk"]))
        db.execute("DELETE FROM embedding WHERE item=?",(item,))
        db.execute("DELETE FROM search_index WHERE rowid=(SELECT id FROM catalog WHERE item=?)",(item,))
        db.execute("DELETE FROM monitor WHERE item=?",(item,))
        if src["active"] and src.get("watch"):
            db.execute("INSERT INTO monitor(item,rev,due) VALUES(?,?,?)",
                       (item,run,time.time()+DAY))
        enqueue(db,"index",item,run,8)


def watch_due(db):
    import watches
    with db:
        now=time.time()
        watches.due(db, now)
        for item,rev,due in db.execute("SELECT item,rev,due FROM monitor WHERE due<=? LIMIT 25",(now,)).fetchall():
            if db.execute("UPDATE monitor SET due=? WHERE item=? AND rev=? AND due=?",
                          (now+DAY,item,rev,due)).rowcount:
                enqueue(db,"refresh",item,rev,2,str(int(due)))


def finish(db, job, apply=None, error=None):
    """Atomically write result and complete job. Reject expired leases and stale inputs."""
    with db:
        db.execute("BEGIN IMMEDIATE")
        now=time.time()
        owned=db.execute("""SELECT 1 FROM job WHERE id=? AND lease=? AND state='running'
                      AND deadline>?""",(job['id'],job['lease'],now)).fetchone()
        if not owned:
            return False
        if job["action"] in ("feed","signal"):
            current = db.execute("SELECT revision FROM watch_slot WHERE item=?", (job["item"],)).fetchone()
        else:
            current=db.execute("SELECT run_id FROM head WHERE item=?",(job["item"],)).fetchone()
        if not current or current[0]!=job["revision"]:
            state, error="obsolete", None
        elif error:
            state="dead" if job['attempt']>=3 else "ready"
            if state=="dead":
                db.execute("UPDATE watch_slot SET checked=?,message=? WHERE item=?", (now,error,job["item"]))
                db.execute("UPDATE monitor SET message=?,last_check=? WHERE item=?",
                           (error,now,job["item"]))
        else:
            if apply:
                apply(db)
            state="done"
        db.execute("""UPDATE job SET lease=NULL,deadline=NULL,state=?,completed=?,err=?,
                    available=? WHERE id=?""",(state,now if state!='ready' else None,error,
                    now+min(300,4**job["attempt"]),job["id"]))
        return True


def execute(db, job, fetch):
    if job["action"] in ("feed","signal"):
        import watches
        return watches.execute(db, job, fetch)
    from documents import InputError
    item,rev=job["item"],job["revision"]
    row=db.execute("""SELECT r.value_json FROM head h JOIN revision r USING(item,run_id)
                WHERE h.item=? AND h.run_id=?""",(item,rev)).fetchone()
    if not row:
        return finish(db,job)
    src=json.loads(row[0])
    try:
        if job['action']=="index":
            body=text_of(db,src['digest']) if src["active"] else None
            def update(conn):
                conn.execute("DELETE FROM search_index WHERE rowid=(SELECT rowid FROM catalog WHERE item=?)",(item,))
                if body is not None:
                    if conn.execute("SELECT 1 FROM strategy WHERE kind='feed' LIMIT 1").fetchone():
                        import discovery
                        discovery.cross_match(conn, src)
                    conn.execute("""INSERT INTO search_index(rowid,item,title,body)
                         SELECT rowid,item,?,? FROM catalog WHERE item=?""",(src["title"],body,item))
        elif job["action"]=="refresh" and src["watch"] and src["active"]:
            body=fetch(src["locator"])
            def update(conn):
                digest=save_text(conn,body)
                changed=digest!=src["digest"]
                conn.execute("UPDATE monitor SET proposal=?,last_check=?,message=? WHERE item=? AND rev=?",
                         (digest if changed else None,time.time(),"Review new text" if changed else "Unchanged",item,rev))
                if changed:
                    emit(conn,"source.review_requested",item,rev)
        else:
            raise InputError("Unsupported job")
        return finish(db,job,update)
    except InputError as exc:
        return finish(db,job,error=str(exc)[:200])
    except Exception as exc:
        return finish(db,job,error="Worker error · "+type(exc).__name__)


def worker(path, stop:threading.Event):
    from documents import fetch_text
    check=0
    with connect(path) as db:
        while not stop.is_set():
            try:
                if time.monotonic()>=check:
                    watch_due(db)
                    check=time.monotonic()+30
                if db.execute("""SELECT 1 FROM job WHERE (state='ready' AND available<=?)
                            OR (state='running' AND deadline<=?) LIMIT 1""",(time.time(),time.time())).fetchone():
                    job=claim(db)
                    if job:
                        execute(db,job,fetch_text)
                        continue
                stop.wait(1)
            except sqlite3.OperationalError:
                stop.wait(3)


def p95(values):
    return round(sorted(values)[ceil(len(values)*.95)-1],3) if values else None


def metrics(db):
    now=time.time()
    sample=db.execute("""SELECT wait_ms,claim_ms FROM job WHERE completed>=? AND state='done'
                   ORDER BY completed DESC LIMIT 1000""",(now-900,)).fetchall()
    counts=dict(db.execute("SELECT state,count(*) FROM job GROUP BY state"))
    oldest=db.execute("SELECT min(available) FROM job WHERE state='ready' AND available<=?",(now,)).fetchone()[0]
    recent=db.execute("SELECT count(*) FROM event WHERE at>=?",(now-900,)).fetchone()[0]
    failures=[dict(x) for x in db.execute("SELECT id,item,action,err FROM job WHERE state='dead' ORDER BY id DESC LIMIT 15")]
    return dict(counts=counts,samples=len(sample),p95_wait_ms=p95([s[0] for s in sample]),
                p95_claim_ms=p95([s[1] for s in sample]),oldest_sec=round(now-oldest) if oldest else 0,
                events_15m=recent,events_day=db.execute("SELECT COUNT(*) FROM event WHERE at>=?",(now-DAY,)).fetchone()[0],
                failures=failures)
