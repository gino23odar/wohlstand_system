"""Keep actual observations independent of new task descriptions and estimates."""
from datetime import datetime, timedelta
from statistics import median
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import Field, StrictBool

import jobs
import planning
import strategy

router = APIRouter(prefix="/api/feedback")


class Observation(planning.Form):
    id: int = Field(strict=True, ge=1)
    version: int = Field(strict=True, ge=0)
    actual: int = Field(strict=True, ge=1, le=10080)
    outcome: Literal["met","partial","missed"]
    notes: str = Field(default="", max_length=500)


class Calibration(planning.Form):
    percent: int = Field(strict=True, ge=50, le=200)
    confirm: StrictBool


def summary(db):
    today = strategy.today()
    start = datetime.combine(today-timedelta(days=6),datetime.min.time(),planning.TZ)
    week = int(start.timestamp())
    periods = []
    for end in (week+604800,week):
        stats = db.execute("""SELECT count(*) completed, count(actual) measured,
            coalesce(sum(actual),0) actual,coalesce(sum(planned) FILTER(WHERE actual IS NOT NULL),0) planned,
            coalesce(sum(outcome='met'),0) met
            FROM work_log WHERE reopened=0 AND completed>=? AND completed<?""",(end-604800,end)).fetchone()
        periods.append(dict(stats))
    ratios = [a/b for a,b in db.execute("""SELECT actual,original FROM work_log
                WHERE reopened=0 AND actual IS NOT NULL ORDER BY completed DESC,id DESC LIMIT 30""")]
    suggested = min(200,max(50,round(100*median(ratios)))) if len(ratios)>=3 else None
    return dict(periods=periods, samples=len(ratios), suggested=suggested,
                percent=jobs.setting(db,"effort_percent",100))


@router.get("")
def report(request: Request, before: int = 0):
    with strategy.session(request) as db:
        rows = db.execute("""SELECT * FROM work_log WHERE (?=0 OR id<?)
                             ORDER BY id DESC LIMIT 21""",(before,before)).fetchall()
        return dict(**summary(db), records=[dict(r) for r in rows[:20]],more=len(rows)>20)


@router.post("")
def record(request: Request, data: Observation):
    with strategy.session(request, True) as db:
        changed = db.execute("""UPDATE work_log SET actual=?,outcome=?,notes=?,version=version+1
                        WHERE id=? AND version=? AND reopened=0""",
                        (data.actual,data.outcome,data.notes,data.id,data.version))
        if not changed.rowcount:
            raise ValueError("The record changed or the task was reopened. Refresh Results.")
        jobs.emit(db,"feedback.recorded",str(data.id),data.version+1)
        return {"ok":True}


@router.post("/calibrate")
def calibrate(request: Request, data: Calibration):
    with strategy.session(request, True) as db:
        if not data.confirm or data.percent not in (100,summary(db)["suggested"]):
            raise ValueError("Confirm the current suggestion or reset to 100%.")
        jobs.set_value(db,"effort_percent",data.percent)
        jobs.emit(db,"feedback.calibrated","effort",0)
        return {"ok":True}
