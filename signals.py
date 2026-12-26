"""User-defined numerical signals with optional public JSON checks."""
from decimal import Decimal
import json
import time
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import Field, model_validator

import documents
import jobs
import life
import planning
import strategy
import watches

router = APIRouter(prefix="/api/signals")


class Signal(strategy.Edit):
    branch: planning.Key
    title: planning.Line
    category: Literal["economy","technology"]
    unit: str = Field(min_length=1,max_length=32)
    direction: Literal["above","below"]
    threshold: life.Reading
    url: str = Field(default="",max_length=1500)
    path: str = Field(default="",max_length=300)

    @model_validator(mode="after")
    def check(self):
        if self.url:
            documents.check_url(self.url)
        if (self.path and (not self.url or not self.path.startswith("/"))) or self.path.count("/")>16:
            raise ValueError("Use a JSON pointer starting with / for a public data source.")
        return self


class Manual(planning.Form):
    item: planning.Key
    value: life.Reading
    origin: planning.Line


def extract(text, path):
    value = json.loads(text, parse_float=Decimal, parse_int=Decimal)
    for piece in path.split("/")[1:]:
        key = piece.replace("~1","/").replace("~0","~")
        if isinstance(value,list) and key.isascii() and key.isdigit():
            value = value[int(key)]
        elif isinstance(value,dict):
            value = value[key]
        else:
            raise ValueError("Invalid JSON pointer")
    if not isinstance(value,(str,Decimal)) or len(str(value))>64:
        raise ValueError("Expected one number")
    d = Decimal(value)
    if not d.is_finite() or d.adjusted()>17 or d.as_tuple().exponent < -4:
        raise ValueError("Use at most 18 digits before and four digits after the decimal.")
    return format(d,"f") if d else "0"


def matches(conf, value):
    n, target = Decimal(value), Decimal(conf["threshold"])
    return n >= target if conf["direction"]=="above" else n <= target


def observe(db, conf, value, origin):
    key = conf["id"]
    prev = db.execute("SELECT value,active FROM reading WHERE item=? ORDER BY id DESC LIMIT 1",
                      (key,)).fetchone()
    if prev and Decimal(prev["value"]) == Decimal(value):
        return 0
    active = matches(conf, value)
    changed = active != (bool(prev["active"]) if prev else False)
    cur = db.execute("""INSERT INTO reading(item,at,value,origin,active,crossed)
                        VALUES(?,?,?,?,?,?)""",(key,time.time(),value,origin,active,changed))
    event = ("signal.triggered" if active else "signal.cleared") if changed else "signal.updated"
    jobs.emit(db,event,key,cur.lastrowid)
    return 1


def prepare(db, conf, fetch):
    value = extract(fetch(conf["url"]),conf["path"])
    return lambda conn: observe(conn,conf,value,conf["url"])


@router.get("")
def list_signals(request: Request):
    with strategy.session(request) as db:
        result = strategy.entries(db,"signal")
        for s in result:
            s["history"] = [dict(r) for r in db.execute(
                "SELECT * FROM reading WHERE item=? ORDER BY id DESC LIMIT 12",(s["id"],))]
        return dict(items=result,checks=watches.status(db,"signal"))


@router.post("")
def add(request: Request, data: Signal):
    if data.id:
        raise ValueError("Create a new signal for a different series or threshold.")
    with strategy.session(request,True) as db:
        ref = watches.arm(db,"signal",data,network=bool(data.url))
        if data.url:
            watches.due(db,time.time())
        return ref


@router.post("/record")
def record(request: Request, data: Manual):
    with strategy.session(request,True) as db:
        conf = strategy.get(db,"signal",data.item)
        if conf["url"]:
            raise ValueError("Use a separate manual series.")
        return {"changed":bool(observe(db,conf,data.value,data.origin))}


@router.post("/check")
def check(request: Request, item: planning.Key):
    with strategy.session(request,True) as db:
        watches.request_check(db,"signal",item)
        return {"queued":True}


@router.post("/remove")
def remove(request: Request, data: strategy.Edit):
    with strategy.session(request,True) as db:
        ref = watches.arm(db,"signal",data,remove=True)
        db.execute("DELETE FROM reading WHERE item=?",(data.id,))
        return ref
