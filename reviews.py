"""Project the next strategic review from the current committed state."""
from collections import defaultdict
from datetime import date, timedelta
from hashlib import sha256
import json
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import Field

import jobs
import life
import planning
import strategy

router = APIRouter(prefix="/api/reviews")
LABELS = {
    "goal": "Roadmap or decision changed",
    "evidence": "Accepted evidence changed",
    "updates": "Monitored source update",
    "limits": "Priorities or personal limits changed",
    "choices": "Opportunity comparison changed",
    "funds": "Linked financial position changed",
    "signals": "Indicator crossed or cleared a threshold",
    "leads": "Research inbox changed",
    "results": "Task outcomes changed",
    "pins": "Schedule conflict changed",
}


def digest(value):
    return sha256(json.dumps(value,sort_keys=True,ensure_ascii=False).encode()).hexdigest()


def collect(db, home, day):
    """Keep raw private measurements and notes out of review history."""
    inputs = defaultdict(lambda: defaultdict(list))
    for branch, version in db.execute("SELECT scope,max(run_id) FROM catalog GROUP BY scope"):
        inputs[branch]["evidence"].append(version)
    for branch, item, proposal in db.execute("""SELECT c.scope,m.item,m.proposal
            FROM monitor m JOIN catalog c USING(item) WHERE proposal IS NOT NULL ORDER BY m.item"""):
        inputs[branch]["updates"].append([item, proposal])
    for branch, n, last in db.execute("""SELECT json_extract(s.body,'$.branch'), count(*), max(l.id)
            FROM lead l JOIN strategy s ON l.watch=s.id AND s.kind='feed'
            WHERE l.dismissed=0 GROUP BY 1"""):
        inputs[branch]["leads"].append([n,last])
    for key, kind, version, branch in db.execute("""SELECT id, kind, version, json_extract(body,'$.branch')
            FROM strategy WHERE kind IN ('choice','signal') ORDER BY id"""):
        if kind == "choice":
            inputs[branch]["choices"].append([key,version])
        else:
            event = db.execute("SELECT id FROM reading WHERE item=? AND crossed=1 ORDER BY id DESC LIMIT 1",
                               (key,)).fetchone()
            if event:
                inputs[branch]["signals"].append([key,event[0]])
    for branch,n,latest,v in db.execute("""SELECT substr(task,1,instr(task,':')-1),count(*),max(id),sum(version)
            FROM work_log WHERE reopened=0 AND actual IS NOT NULL GROUP BY 1"""):
        inputs[branch]["results"].append([n,latest,v])
    for key,reason in sorted(home["schedule"]["reasons"].items()):
        inputs[key.partition(":")[0]]["pins"].append([key,reason])
    plan = life.Strategy(db, day)
    p = plan.profile
    last = db.execute("SELECT period,payload FROM finance_record WHERE kind='balance' ORDER BY period DESC LIMIT 1").fetchone()
    for g in home["goals"]:
        b = g["id"]
        area = p.links.get(b)
        if inputs[b].get("choices") or (area == "wealth" and p.wealth_source=="net_worth"):
            inputs[b]["funds"] = list(last) if last else []
        inputs[b]["goal"] = [g["config"],g["decision"],g["week"]]
        inputs[b]["limits"] = [area,p.weights.get(area),plan.mode(day),sorted(plan.protected),
                               plan.status.get(area),p.minutes,plan.bonus(area,day)]
    return {b:{k:digest(v) for k,v in values.items()} for b,values in inputs.items()}


def audit(db, home, day, detailed=False):
    snapshots = collect(db,home,day)
    previous = {r["branch"]:r for r in db.execute("SELECT * FROM review_state")}
    records = []
    for g in home["goals"]:
        b = g["id"]
        snapshot = snapshots[b]
        old = previous.get(b)
        prev = json.loads(old["snapshot"]) if old else {}
        reasons = [label for k,label in LABELS.items() if prev.get(k)!=snapshot.get(k)]
        if not old:
            reasons = ["First review"]
        elif not reasons and old["due"] <= day.isoformat():
            reasons = ["Deferred review" if old["action"]=="defer" else "Weekly review"]
        version = old["version"] if old else 0
        token = digest([b,version,snapshot,day.isoformat()])
        item = dict(branch=b,title=g["config"]["title"],due=bool(reasons),reasons=reasons,token=token,
                    next=old["due"] if old else None, version=version, snapshot=snapshot)
        if detailed:
            item.update(advice(db,g,snapshot,home))
        records.append(item)
    return sorted(records,key=lambda x:(not x["due"],x["title"].casefold()))


def advice(db, goal, inputs, home):
    branch = goal["id"]
    claim = goal["claim"]
    actions = []
    def recommend(destination, message):
        actions.append(dict(destination=destination,message=message))
    if "pins" in inputs:
        recommend("Week","Resolve the time conflict before committing more work.")
    if home["strategy"]["limits"]:
        recommend("Profile","Review your protective limits before expanding work.")
    if "updates" in inputs:
        recommend("Evidence","Compare the pending source text with the passage you accepted.")
    if "signals" in inputs:
        recommend("signals","Check whether the latest indicator still supports your assumptions.")
    if "leads" in inputs:
        recommend("news","Validate the new matches and their original publishers.")
    if claim["opposition"] or claim["support"] < goal["config"]["threshold"]:
        recommend("Evidence",goal["decision"]["message"] + " before pursuing the proposed outcome.")
    elif claim["high_risk"]:
        remaining = planning.count_origins(db.execute("""SELECT origin,stance,risk FROM catalog
                         WHERE active=1 AND scope=? AND risk!='high'""",(branch,)))
        if remaining["support"] < goal["config"]["threshold"]:
            recommend("Evidence","Excluding high bias-risk records would drop support below your threshold. Seek corroboration.")
    if "results" in inputs:
        recommend("results","Compare actual effort and outcomes with your estimates.")
    if "choices" in inputs:
        recommend("compare","Recheck opportunity costs using the latest evidence and constraints.")
    if "funds" in inputs:
        recommend("Finance","Check the most recent balance and your target.")
    if not actions:
        recommend("Roadmap","Review the weekly outcome and the next unfinished step.")
    return dict(actions=actions,decision=goal["decision"]["message"],outcome=goal["week"]["title"],
                support=claim["support"],opposed=claim["opposition"])


class Review(planning.Form):
    branch: planning.Key
    token: str = Field(min_length=64,max_length=64)
    action: Literal["reviewed","defer"]


@router.get("")
def report(request: Request):
    with strategy.session(request) as db:
        home = planning.summary(db,inside_transaction=True)
        items = audit(db,home,date.fromisoformat(home["days"][0]["date"]),True)
        for item in items:
            del item["snapshot"]
        return dict(items=items,due=sum(x["due"] for x in items),base=home["base"])


@router.post("")
def update(request: Request, data: Review):
    with strategy.session(request,True) as db:
        home = planning.summary(db,inside_transaction=True)
        day = date.fromisoformat(home["days"][0]["date"])
        row = next((x for x in audit(db,home,day) if x["branch"]==data.branch),None)
        if not row or row["token"] != data.token:
            raise ValueError("Review inputs changed. Refresh and inspect them again.")
        due = day + timedelta(days=1 if data.action=="defer" else 7)
        db.execute("INSERT OR REPLACE INTO review_state VALUES(?,?,?,?,?)",
                   (data.branch,row["version"]+1,data.action,due.isoformat(),json.dumps(row["snapshot"])))
        jobs.emit(db,"review."+data.action,data.branch,row["version"]+1)
        return {"next":due}
