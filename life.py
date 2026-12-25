"""Local preferences and transparent task ordering. No provider or research writes."""
from datetime import date, timedelta
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, model_validator

import jobs
import finance

AREAS = {
    "wealth": "Financial wealth",
    "living": "Standard of living",
    "independence": "Independence",
    "time": "Free time",
    "health": "Health",
    "career": "Career",
    "learning": "Learning",
    "relationships": "Relationships",
    "security": "Security",
    "satisfaction": "Life satisfaction",
}
BASELINE = dict(wealth=10, living=7, independence=9, time=6, health=8,
                career=9, learning=7, relationships=7, security=8, satisfaction=6)
FOCUS = {"wealth", "independence", "career"}
Reading = Annotated[str, StringConstraints(pattern=r"^-?[0-9]{1,18}(\.[0-9]{1,4})?$")]
Weight = Annotated[int, Field(strict=True, ge=1, le=10)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Objective(Input):
    label: str = Field(min_length=1, max_length=100)
    unit: str = Field(min_length=1, max_length=24)
    direction: Literal["at_least", "at_most"]
    target: Reading
    current: Reading | None = None
    limit: Reading | None = None

    def meets(self, value, threshold):
        if self.direction == "at_least":
            return Decimal(value) >= Decimal(threshold)
        return Decimal(value) <= Decimal(threshold)

    @model_validator(mode="after")
    def compatible(self):
        if self.limit is not None and not self.meets(self.target, self.limit):
            raise ValueError("The target must satisfy the protective limit.")
        return self

    def status(self, reading):
        if reading is None:
            return "check" if self.limit is not None else "unknown"
        if self.limit is not None and not self.meets(reading, self.limit):
            return "protect"
        return "met" if self.meets(reading, self.target) else "working"


class Intensive(Input):
    start: date
    end: date

    @model_validator(mode="after")
    def bounded(self):
        if not 0 <= (self.end - self.start).days < 28:
            raise ValueError("Choose a period of 1 to 28 days, including both dates.")
        return self


class Profile(Input):
    version: int = Field(default=0, strict=True, ge=0)
    name: str = Field(default="", max_length=60)
    purpose: str = Field(default="", max_length=300)
    minutes: int | None = Field(default=None, strict=True, ge=0, le=10080)
    weights: dict[str, Weight] = Field(default_factory=BASELINE.copy)
    objectives: dict[str, Objective] = Field(default_factory=dict)
    links: dict[str, str] = Field(default_factory=dict)
    intensive: Intensive | None = None
    wealth_source: Literal["manual", "net_worth"] = "manual"

    @model_validator(mode="after")
    def known_areas(self):
        if self.wealth_source == "net_worth":
            obj = self.objectives.get("wealth")
            if not obj or obj.unit != "PEN" or obj.current is not None or obj.direction != "at_least":
                raise ValueError("Linked wealth needs a PEN minimum target and no manual reading.")
        if self.weights.keys() != AREAS.keys():
            raise ValueError("Set a weight for each life area.")
        if not (set(self.objectives) | set(self.links.values())) <= AREAS.keys():
            raise ValueError("Choose a listed life area.")
        return self


class Edit(Input):
    profile: Profile
    authorize_intensive: StrictBool = False


def read(db):
    return Profile.model_validate(jobs.setting(db, "profile", {}))


def save(db, edit, today):
    db.execute("BEGIN IMMEDIATE")
    previous = read(db)
    new = edit.profile
    if previous.version != new.version:
        raise ValueError("Profile changed. Close and reopen Profile before saving.")
    if new.intensive and new.intensive != previous.intensive:
        if not edit.authorize_intensive or new.intensive.start < today:
            raise ValueError("Confirm the intensive period and start today or later.")
    goals = {r[0] for r in db.execute("SELECT scope FROM head WHERE kind='config'")}
    if not new.links.keys() <= goals:
        raise ValueError("Link only existing roadmap goals.")
    updated = new.model_dump(mode="json")
    updated["version"] += 1
    jobs.set_value(db, "profile", updated)
    jobs.emit(db, "profile.saved", "profile", updated["version"])
    return {"version": updated["version"]}


class Strategy:
    """Resolve personal limits once per read and evaluate dates per scheduled block."""

    def __init__(self, db, today):
        self.profile = p = read(db)
        self.today = today
        self.values = {key: o.current for key, o in p.objectives.items()}
        if p.wealth_source == "net_worth":
            self.values["wealth"] = finance.latest_net(db)
        self.status = {key: o.status(self.values[key]) for key, o in p.objectives.items()}
        self.protected = {k for k, state in self.status.items() if state in ("protect", "check")}

    def mode(self, day):
        if self.protected:
            return "protective"
        period = self.profile.intensive
        if period and period.start <= day <= period.end:
            return "intensive"
        return "baseline"

    def bonus(self, area, day):
        if area is None:
            return 0
        score = (self.profile.weights[area] - 5) * 5
        if area in self.protected:
            return score + 160
        if self.status.get(area) == "working":
            score += 10
        if self.mode(day) == "intensive" and area in FOCUS:
            score += 30
        return score

    def rank(self, task, offset):
        area = self.profile.links.get(task.key.partition(":")[0])
        day = self.today + timedelta(days=offset // 1440)
        return task.priority * 10 + self.bonus(area, day)

    def summary(self):
        return dict(mode=self.mode(self.today), minutes=self.profile.minutes,
                    limits=len(self.protected), version=self.profile.version)

    def detail(self):
        return dict(profile=self.profile.model_dump(mode="json"), areas=AREAS,
                    today=self.today.isoformat(), summary=self.summary(),
                    values=self.values, status=self.status,
                    bonuses={a: self.bonus(a, self.today) for a in AREAS})
