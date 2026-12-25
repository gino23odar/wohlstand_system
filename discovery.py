"""Find candidates. A lead is never counted as accepted evidence."""
import hashlib
import json
import re
import time
from urllib.parse import urljoin
from xml.etree import ElementTree as ET

from fastapi import APIRouter, Request
from pydantic import Field, model_validator

import documents
import jobs
import planning
import strategy
import watches

router = APIRouter(prefix="/api/discovery")


class Watch(strategy.Edit):
    branch: planning.Key
    title: planning.Line
    keywords: planning.Line
    url: str = Field(default="", max_length=1500)

    @model_validator(mode="after")
    def validate_watch(self):
        if self.url:
            documents.check_url(self.url)
        if not terms(self.keywords):
            raise ValueError("Enter a keyword.")
        return self


def terms(text):
    return [s.casefold().strip() for s in text.split(",") if s.strip()]


def feed(text, url):
    if re.search(r"<!\s*(doctype|entity)", text, re.I):
        raise ValueError("Use a feed without declarations")
    root = ET.fromstring(text)
    if root.tag.split("}")[-1].lower() not in ("rss","feed","rdf"):
        raise ValueError("Expected RSS or Atom")
    for entry in root.iter():
        if entry.tag.split("}")[-1] not in ("entry","item"):
            continue
        fields = {}
        for node in entry:
            key = node.tag.split("}")[-1]
            fields[key] = node.get("href") or "".join(node.itertext()).strip()
        link = urljoin(url, fields.get("link") or url)
        try:
            documents.check_url(link)
        except ValueError:
            continue
        body = fields.get("summary") or fields.get("description") or fields.get("content") or ""
        page = documents.Page()
        page.feed(body)
        title = fields.get("title") or "Untitled item"
        yield title[:220], link[:1500], (title+"\n"+" ".join(page.parts)).strip()[:2400], documents.check_url(url).hostname[:220]


def insert(db, watch, record):
    title, locator, excerpt, origin = record
    if not any(term in (title+" "+excerpt).casefold() for term in terms(watch["keywords"])):
        return 0
    key = hashlib.sha256(json.dumps(record).encode()).hexdigest()
    n = db.execute("""INSERT OR IGNORE INTO lead(watch,fingerprint,title,locator,excerpt,origin,seen)
                      VALUES(?,?,?,?,?,?,?)""", (watch["id"], key, *record, time.time())).rowcount
    if n:
        jobs.emit(db, "discovery.match", watch["id"], watch["version"])
    return n


def local_record(src):
    return (src["title"], src["locator"], src["excerpt"], src["origin"])


def cross_match(db, src):
    for watch in strategy.entries(db, "feed"):
        if not watch["url"] and watch["branch"] != src["topic"]:
            insert(db, watch, local_record(src))


def prepare(db, watch, fetch):
    if watch["url"]:
        from itertools import islice
        records = list(islice(feed(fetch(watch["url"]), watch["url"]), 100))
        return lambda conn: sum(insert(conn, watch, r) for r in records)

    def local(conn):
        rows = conn.execute("""SELECT r.value_json FROM catalog c JOIN revision r USING(item,run_id)
              WHERE c.active=1 AND c.scope<>? ORDER BY c.run_id DESC LIMIT 250""", (watch["branch"],))
        return sum(insert(conn, watch, local_record(json.loads(r[0]))) for r in rows)
    return local


@router.get("")
def inbox(request: Request, dismissed: bool = False, before: int = 0):
    with strategy.session(request) as db:
        records = db.execute("""SELECT * FROM lead WHERE dismissed=? AND (?=0 OR id<?)
                                ORDER BY id DESC LIMIT 26""", (dismissed, before, before)).fetchall()
        return dict(watches=strategy.entries(db,"feed"), checks=watches.status(db,"feed"),
                    leads=[dict(r) for r in records[:25]], more=len(records)>25)


@router.post("")
def create(request: Request, data: Watch):
    if data.id:
        raise ValueError("Remove and replace an existing watch to change its scope.")
    with strategy.session(request, True) as db:
        ref = watches.arm(db, "feed", data)
        watches.due(db, time.time())
        return ref


@router.post("/check")
def check(request: Request, item: planning.Key):
    with strategy.session(request, True) as db:
        watches.request_check(db, "feed", item)
        return {"queued": True}


@router.post("/remove")
def remove(request: Request, data: strategy.Edit):
    with strategy.session(request, True) as db:
        ref = watches.arm(db, "feed", data, remove=True)
        db.execute("DELETE FROM lead WHERE watch=?", (data.id,))
        return ref


@router.post("/dismiss")
def dismiss(request: Request, item: int, dismissed: bool):
    with strategy.session(request, True) as db:
        if not db.execute("UPDATE lead SET dismissed=? WHERE id=?", (dismissed,item)).rowcount:
            raise ValueError("Lead unavailable")
        return {"ok": True}
