"""Run a local, synthetic work-queue and journal probe. Uses a disposable database."""
from argparse import ArgumentParser
from json import dumps
from pathlib import Path
import platform
from sqlite3 import sqlite_version
import tempfile
import time
import jobs
from planning import add_demo,preview,Proposed,Source,get_source


def report(count,events,sources=100):
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'bench.db'
        jobs.init(path)
        with jobs.connect(path) as db:
            add_demo(db)
            while job:=jobs.claim(db):
                jobs.execute(db,job,None)
            with db:
                for n in range(count):
                    jobs.enqueue(db,"probe","src/reliability/a",2,suffix=str(n))
            t=time.perf_counter()
            claims=[]
            for n in range(count):
                job=jobs.claim(db)
                assert job and job["action"]=="probe"
                claims.append(1000*(time.perf_counter()-t))
                assert jobs.finish(db,job)
            duration=time.perf_counter()-t
            waits=[row[0] for row in db.execute("SELECT claim_ms FROM job WHERE action='probe'")]
            assert db.execute("SELECT COUNT(*) FROM job WHERE action='probe' AND state='done'").fetchone()[0]==count
            first=db.execute("SELECT max(id) FROM event").fetchone()[0]
            t=time.perf_counter()
            for start in range(0,events,250):
                with db:
                    for n in range(start,min(start+250,events)):
                        jobs.emit(db,"probe","src/reliability/a",2)
            write=time.perf_counter()-t
            t=time.perf_counter()
            last=first
            total=0
            while rows:=db.execute("SELECT * FROM event WHERE id>? ORDER BY id LIMIT 500",(last,)).fetchall():
                last=rows[-1][0]
                total+=len(rows)
            assert total==events
            replay=time.perf_counter()-t
            # A bulk import, local full-text indexing, then repeated edits to one source.
            from planning import configure,BranchPlanner
            rows={}
            planner=BranchPlanner(db,"reliability")
            with db:
                for n in range(sources):
                    body=f"Sample {n} "+("audit notice technical subscription. "*25)
                    s=Source(title=f"Item {n}",origin=f"Synthetic {n}",excerpt=body,stance="context",locator="Local")
                    jobs.save_text(db,s.excerpt)
                    rows.update(configure(db,Proposed(base=4,operation="source",scope="reliability",
                                                source_id=f"item{n}",source=s)))
            planner.accept(planner.preview(rows),"Batch",jobs.publish)
            t=time.perf_counter()
            for n in range(sources):
                job=jobs.claim(db)
                assert job and job["action"]=="index"
                jobs.execute(db,job,None)
            indexing=time.perf_counter()-t
            assert db.execute("SELECT count(*) FROM search_index WHERE search_index MATCH 'audit'").fetchone()[0]==sources
            s=Source(**get_source(db,"src/reliability/c")["source"])
            elapsed=[]
            for i in range(24):
                s.active=not s.active
                change=Proposed(base=5+i,scope="reliability",operation="source",source=s,source_id="c")
                t=time.perf_counter()
                preview(db,change,True)
                elapsed.append(1000*(time.perf_counter()-t))
            return dict(python=platform.python_version(),sqlite=sqlite_version,requested_jobs=count,
              empty_jobs_per_sec=round(count/duration,1),p95_claim_ms=jobs.p95(waits),
              batch_drain_sec=round(duration,4),synthetic_events=total,
              append_250_batch_sec=round(write,4),read_stream_sec=round(replay,5),
              records_per_sec_read=round(total/replay),indexed_sources=sources,
              indexed_per_sec=round(sources/indexing,1),p95_edit_ms=jobs.p95(elapsed),
              scope="Single worker on a temporary local disk. No model, network or broker. Journal read only, no projection.")


if __name__=="__main__":
    parser=ArgumentParser()
    parser.add_argument("--jobs",type=int,default=2000)
    parser.add_argument("--events",type=int,default=100000)
    parser.add_argument("--sources",type=int,default=1000)
    args=parser.parse_args()
    if min(args.jobs,args.events,args.sources)<1:
        parser.error("Counts must be positive")
    print(dumps(report(args.jobs,args.events,args.sources),indent=2))
