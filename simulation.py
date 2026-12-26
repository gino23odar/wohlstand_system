"""Paired scenarios on explicit, hypothetical inputs. No account writes."""
from math import ceil
from random import Random
from typing import Annotated

from fastapi import APIRouter, Request
from pydantic import Field, model_validator

import finance
import planning
import strategy

router = APIRouter()
Rate = Annotated[float, Field(ge=-90, le=100, allow_inf_nan=False)]
TRIALS = 1000


class Scenario(planning.Form):
    choice: planning.Key
    version: int = Field(strict=True, ge=1)
    starting: finance.Amount
    contribution: Annotated[str, Field(pattern=r"^-?[0-9]{1,10}(\.[0-9]{1,2})?$")]
    months: int = Field(strict=True, ge=1, le=120)
    payout: int = Field(strict=True, ge=1, le=120)
    low: Rate
    middle: Rate
    high: Rate
    seed: int = Field(strict=True, ge=0, le=2147483647)

    @model_validator(mode="after")
    def check(self):
        if not self.low <= self.middle <= self.high or self.payout > self.months:
            raise ValueError("Order the three growth rates and choose a payout within the horizon.")
        return self


def percentiles(values):
    ordered = sorted(values)
    return [round(ordered[ceil(len(ordered)*p/100)-1],2) for p in (10,50,90)]


def simulate(s, item):
    rng = Random(s.seed)
    start, monthly = float(s.starting), float(s.contribution)
    cost = float(item["cost"])
    time_value = float(item["hours"]) * float(item["hourly"])
    gain, loss = float(item["gain"]), float(item["downside"])
    chances = [max(0,item["chance"]-10),item["chance"],min(100,item["chance"]+10)]
    cases = [[],[],[]]
    waiting, chosen = [], []
    deficit = 0
    for _ in range(TRIALS):
        draw = rng.random()*100
        base = start
        success = failure = start - cost
        short = success < 0
        for m in range(1,s.months+1):
            if (m-1)%12 == 0:
                annual = rng.triangular(s.low, s.high, s.middle)
                factor = (1+annual/100)**(1/12) - 1
            base += max(base,0)*factor + monthly
            success += max(success,0)*factor + monthly
            failure += max(failure,0)*factor + monthly
            if m == s.payout:
                success += gain
                failure -= loss
            if (success if draw < chances[1] else failure) < 0:
                short = True
        deficit += short
        waiting.append(base)
        chosen.append(success if draw < chances[1] else failure)
        for chance, series in zip(chances,cases):
            outcome = success if draw < chance else failure
            series.append(round(outcome - base - time_value, 2))
    return dict(trials=TRIALS, seed=s.seed, months=s.months, wait=percentiles(waiting),
                selected=percentiles(chosen), shortfall=round(100*deficit/TRIALS,1),
                time_value=round(time_value,2), assumption=item["assumption"], trigger=item["reconsider"],
                scenarios=[dict(chance=chance, advantage=percentiles(series),
                                ahead=round(100*sum(d>0 for d in series)/TRIALS,1))
                           for chance,series in zip(chances,cases)])


@router.post("/api/simulate")
def run(request: Request, data: Scenario):
    with strategy.session(request) as db:
        option = strategy.get(db,"choice",data.choice)
        if data.version != option["version"]:
            raise ValueError("Option changed. Reopen Simulate.")
    return simulate(data, option)
