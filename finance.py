"""Dated, manual PEN/USD records. Monetary arithmetic uses exact decimal inputs."""
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP, localcontext
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

import jobs

Kind = Literal["balance", "flow"]
Amount = Annotated[str, StringConstraints(pattern=r"^[0-9]{1,12}(\.[0-9]{1,2})?$")]
Rate = Annotated[str, StringConstraints(pattern=r"^[0-9]{1,4}(\.[0-9]{1,6})?$")]
Version = Annotated[int, Field(ge=0, strict=True)]
CATEGORIES = {"balance": ("liquid", "investments", "other", "debt"),
              "flow": ("income", "expenses")}
PAGE = 12
CENT = Decimal("0.01")


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Money(Input):
    pen: Amount | None = None
    usd: Amount | None = None

    @model_validator(mode="after")
    def explicit(self):
        if self.pen is None and self.usd is None:
            raise ValueError("Enter a total for each row, using zero if there is none.")
        return self

    def total(self, rate):
        value = Decimal(self.pen or "0") + Decimal(self.usd or "0") * rate
        return value.quantize(CENT, rounding=ROUND_HALF_UP)


class Record(Input):
    kind: Kind
    period: str = Field(max_length=10)
    rate: Rate | None = None
    amounts: dict[str, Money]

    @model_validator(mode="after")
    def complete(self):
        if self.amounts.keys() != set(CATEGORIES[self.kind]):
            raise ValueError("Provide exactly the categories for the selected record type.")
        if self.rate is not None and Decimal(self.rate) <= 0:
            raise ValueError("Use a positive exchange rate.")
        if self.rate is None and any(Decimal(v.usd or "0") for v in self.amounts.values()):
            raise ValueError("Enter how many PEN equal one USD for this period.")
        return self


class Save(Input):
    version: Version
    record: Record
    original: str | None = Field(default=None, max_length=10)


class Remove(Input):
    version: Version
    kind: Kind
    period: str = Field(max_length=10)


def validate_period(kind, period, today):
    try:
        day = date.fromisoformat(period if kind == "balance" else period + "-01")
    except ValueError:
        raise ValueError("Use a valid calendar date or month.") from None
    if period != day.isoformat()[:10 if kind == "balance" else 7] or day > today:
        raise ValueError("Enter a date or month up to today in Lima.")


def version(db):
    return jobs.setting(db, "finance_version", 0)


def change(db, command, today):
    """Called in a transaction. A stale edit cannot recreate a deleted row."""
    db.execute("BEGIN IMMEDIATE")
    if command.version != version(db):
        raise ValueError("Financial records changed. Reopen Finance and try again.")
    if isinstance(command, Save):
        rec = command.record
        kind, period, old = rec.kind, rec.period, command.original
    else:
        kind, period, old = command.kind, command.period, command.period
    validate_period(kind, period, today)
    if old is not None:
        validate_period(kind, old, today)
        removed = db.execute("DELETE FROM finance_record WHERE kind=? AND period=?", (kind, old))
        if removed.rowcount != 1:
            raise ValueError("The original record is missing. Refresh Finance.")
    if isinstance(command, Save):
        inserted = db.execute("INSERT OR IGNORE INTO finance_record VALUES(?,?,?)",
                              (kind, period, rec.model_dump_json()))
        if not inserted.rowcount:
            raise ValueError("A record already exists for that period. Edit it instead.")
    new_version = command.version + 1
    jobs.set_value(db, "finance_version", new_version)
    name = "finance.saved" if isinstance(command, Save) else "finance.removed"
    jobs.emit(db, name, kind, new_version)
    return {"version": new_version}


def metrics(record):
    rate = Decimal(record.rate or "0")
    sums = {k: v.total(rate) for k, v in record.amounts.items()}
    if record.kind == "balance":
        sums["assets"] = sums["liquid"] + sums["investments"] + sums["other"]
        sums["net"] = sums["assets"] - sums["debt"]
    else:
        sums["cashflow"] = sums["income"] - sums["expenses"]
        sums["savings"] = ratio(100 * sums["cashflow"], sums["income"])
    return {k: format(v, "f") if v is not None else None for k, v in sums.items()}


def ratio(numerator, denominator):
    if denominator == 0:
        return None
    with localcontext() as ctx:
        ctx.prec = 44
        result = (numerator / denominator).quantize(CENT, rounding=ROUND_HALF_UP)
        return result if result else Decimal("0.00")


def page(db, kind, before=None):
    # Read one extra row so the last visible snapshot has a correct comparison.
    rows = db.execute("""SELECT payload FROM finance_record
                         WHERE kind=? AND period < ? ORDER BY period DESC LIMIT ?""",
                      (kind, before or "9999-12-32", PAGE + 1))
    items = []
    for row in rows:
        rec = Record.model_validate_json(row[0])
        items.append(dict(record=rec.model_dump(), totals=metrics(rec)))
    if kind == "balance":
        for current, previous in zip(items, items[1:]):
            change = Decimal(current["totals"]["net"]) - Decimal(previous["totals"]["net"])
            current["change"] = format(change, "f")
            current["since"] = previous["record"]["period"]
    cursor = items[PAGE-1]["record"]["period"] if len(items) > PAGE else None
    return dict(items=items[:PAGE], before=cursor)


def latest_net(db):
    row = db.execute("""SELECT payload FROM finance_record WHERE kind='balance'
                        ORDER BY period DESC LIMIT 1""").fetchone()
    if row is None:
        return None
    return metrics(Record.model_validate_json(row[0]))["net"]


def runway(db, balance, today):
    # Only use a completed expense month as of this balance, never a later flow.
    day = date.fromisoformat(balance["record"]["period"])
    end = min(day, today - timedelta(days=1))
    if end.year == 1 and end.month == 1 and end.day < 31:
        return None
    if (end + timedelta(days=1)).day != 1:
        end = end.replace(day=1) - timedelta(days=1)
    month = end.isoformat()[:7]
    row = db.execute("SELECT payload FROM finance_record WHERE kind='flow' AND period=?", (month,)).fetchone()
    if row is None:
        return dict(month=month, months=None, reason="missing")
    expenses = Decimal(metrics(Record.model_validate_json(row[0]))["expenses"])
    count = ratio(Decimal(balance["totals"]["liquid"]), expenses)
    return dict(month=month, months=format(count, "f") if count is not None else None,
                reason=None if count is not None else "zero")


def dashboard(db, today):
    balances, flows = page(db, "balance"), page(db, "flow")
    current = balances["items"][0] if balances["items"] else None
    profile = jobs.setting(db, "profile", {})
    linked = profile.get("wealth_source") == "net_worth"
    target = profile["objectives"]["wealth"]["target"] if linked else None
    gap = None
    if linked and current:
        remaining = Decimal(target) - Decimal(current["totals"]["net"])
        gap = format(max(Decimal("0.00"), remaining), "f")
    return dict(version=version(db), today=today.isoformat(), balance=balances, flow=flows,
                runway=runway(db, current, today) if current else None,
                linked=linked, target=target, gap=gap)
