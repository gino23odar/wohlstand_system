"""Small owner-only records and defensive edits shared by the strategy views."""
from contextlib import contextmanager
from datetime import datetime
import json
import time
from uuid import uuid4

from pydantic import Field

import jobs
import planning


def today():
    return datetime.now(planning.TZ).date()


@contextmanager
def session(request, write=False):
    with jobs.connect(request.app.state.dbpath) as db, db:
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db


class Edit(planning.Form):
    id: planning.Key | None = None
    version: int = Field(default=0, strict=True, ge=0)


def entries(db, kind):
    return [dict(id=i, version=v, **json.loads(body)) for i, v, body in db.execute(
        "SELECT id,version,body FROM strategy WHERE kind=? ORDER BY modified DESC", (kind,))]


def get(db, kind, key):
    row = db.execute("SELECT version,body FROM strategy WHERE kind=? AND id=?", (kind, key)).fetchone()
    if not row:
        raise ValueError("Record no longer exists. Reload the page.")
    return dict(id=key, version=row[0], **json.loads(row[1]))


def change(db, kind, edit, remove=False):
    item = edit.id or uuid4().hex
    if edit.id:
        if get(db, kind, item)["version"] != edit.version:
            raise ValueError("An earlier edit changed this record. Reopen it.")
    elif remove or edit.version or len(entries(db, kind)) >= 100:
        raise ValueError("Check the record or remove an unused entry. Limit 100 per category.")
    if remove:
        db.execute("DELETE FROM strategy WHERE kind=? AND id=?", (kind, item))
    else:
        body = edit.model_dump(mode="json", exclude={"id", "version"})
        if body.get("branch") not in planning.branches(db):
            raise ValueError("Choose an existing goal.")
        db.execute("INSERT OR REPLACE INTO strategy VALUES(?,?,?,?,?)",
                   (kind, item, edit.version + 1, json.dumps(body), time.time()))
    jobs.emit(db, kind + (".removed" if remove else ".saved"), item, edit.version + 1)
    return dict(id=item, version=edit.version + 1)
