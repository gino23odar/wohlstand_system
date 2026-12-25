"""Compare mutually exclusive options without treating guesses as evidence."""
from decimal import Decimal, ROUND_HALF_UP
from typing import Annotated

from fastapi import APIRouter, Request
from pydantic import Field

import finance
import life
import planning
import strategy as store

router = APIRouter(prefix="/api/choices")
Rating = Annotated[int, Field(strict=True, ge=-2, le=2)]


class Choice(store.Edit):
    branch: planning.Key
    title: planning.Line
    gain: finance.Amount
    downside: finance.Amount
    cost: finance.Amount
    hours: Annotated[str, Field(pattern=r"^[0-9]{1,3}(\.[0-9]{1,2})?$")]
    hourly: finance.Amount
    chance: int = Field(strict=True, ge=0, le=100)
    reversible: Rating
    compounding: Rating
    quality: Rating
    strategic: Rating
    assumption: planning.Line
    reconsider: planning.Line


def money(value):
    return format(value.quantize(Decimal(".01"), rounding=ROUND_HALF_UP), "f")


def evaluate(option, strategy, decision, available, liquid):
    gain, downside, cost, hours, hourly = (Decimal(option[k]) for k in
                                         ("gain", "downside", "cost", "hours", "hourly"))
    p = Decimal(option["chance"]) / 100
    time_cost = hours * hourly
    net = p * gain - (1 - p) * downside - cost - time_cost
    area = strategy.profile.links.get(option["branch"])
    flags = []
    if decision["stage"] != "ready":
        flags.append(decision["message"])
    if hours * 60 > available:
        flags.append("Exceeds the seven-day time budget")
    if cost + downside and (liquid is None or cost + downside > liquid):
        flags.append("Check available funds" if liquid is None else "Worst loss exceeds recorded liquid funds")
    if strategy.protected and (area not in strategy.protected or option["quality"] < 0):
        flags.append("Review protected life areas first")
    # Qualitative points are deliberately separate from money.
    fit = sum(option[k] for k in ("reversible", "compounding", "quality", "strategic"))
    return dict(**option, net=money(net), time_cost=money(time_cost),
                worst=money(-downside - cost - time_cost), best=money(gain - cost - time_cost),
                fit=fit, area=life.AREAS.get(area), flags=flags)


def compare(db, free):
    strategy = life.Strategy(db, store.today())
    balance = finance.page(db, "balance")["items"]
    liquid = Decimal(balance[0]["totals"]["liquid"]) if balance else None
    rows = [evaluate(o, strategy, planning.head(db, "decision/" + o["branch"]), free, liquid)
            for o in store.entries(db, "choice")]
    rows.sort(key=lambda r: (bool(r["flags"]), -Decimal(r["net"]), -r["fit"], r["id"]))
    eligible = [r for r in rows if not r["flags"] and Decimal(r["net"]) > 0]
    for row in rows:
        next_best = next((r for r in eligible if r["id"] != row["id"]), None)
        row["alternative"] = next_best["title"] if next_best else "Wait or rest"
        row["forgone"] = next_best["net"] if next_best else "0.00"
        row["advantage"] = money(Decimal(row["net"]) - Decimal(row["forgone"]))
    return dict(items=rows, available=free, leader=eligible[0]["id"] if eligible else None,
                baseline_cost=eligible[0]["net"] if eligible else "0.00")


@router.get("")
def list_choices(request: Request):
    with store.session(request) as db:
        home = planning.summary(db, inside_transaction=True)
        available = sum(d["free"] for d in home["days"])
        cap = home["strategy"]["minutes"]
        return compare(db, min(available, cap) if cap is not None else available)


@router.post("")
def save(request: Request, data: Choice):
    with store.session(request, True) as db:
        return store.change(db, "choice", data)


@router.post("/remove")
def remove(request: Request, data: store.Edit):
    with store.session(request, True) as db:
        return store.change(db, "choice", data, remove=True)
