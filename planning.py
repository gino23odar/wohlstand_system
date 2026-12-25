"""One question per branch. All financial or business criteria are user-defined."""
from dataclasses import asdict, replace
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import json
import hashlib
import re
import uuid
from typing import Literal, Annotated
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from engine import Rule,Planner,Draft,assess
from schedule import Task,schedule
import jobs
import life
from documents import check_url, MAX_TEXT

TZ=ZoneInfo("America/Lima")
Key=Annotated[str,StringConstraints(pattern=r"^[a-z0-9-]{1,40}$")]
Line=Annotated[str,StringConstraints(strip_whitespace=True,min_length=1,max_length=220)]
Risk=Literal[0,1,2]
DEMO="reliability"
KINDS=("claim","decision","short","medium","long","week","backlog")


class Form(BaseModel):
    model_config=ConfigDict(extra="forbid",str_strip_whitespace=True)


class Step(Form):
    title:Line
    minutes:int=Field(ge=5,le=480)


class Roadmap(Form):
    short:Line
    medium:Line
    long:Line
    week:Line
    steps:list[Step]=Field(min_length=1,max_length=8)


class Brief(Roadmap):
    title:Line
    question:Line
    threshold:int=Field(ge=1,le=10000)
    priority:int=Field(default=5,ge=1,le=10)


class Source(Form):
    title: Line
    origin: Line
    locator:str=Field(min_length=1,max_length=1500)
    excerpt:str=Field(min_length=1,max_length=2400)
    body:str=Field(max_length=MAX_TEXT,default="")
    stance:Literal["supports","challenges","context"]
    incentives: Risk|None=None
    selection: Risk|None=None
    framing: Risk|None=None
    reason:str=Field(default="Unassessed",min_length=1,max_length=600)
    active:bool=True
    watch:bool=False

    @model_validator(mode="after")
    def verify(self):
        if self.body and self.excerpt not in self.body:
            raise ValueError("Copy an exact passage from the imported text.")
        if self.watch:
            check_url(self.locator)
        return self


class Proposed(Form):
    base:int=Field(ge=0)
    scope:Key
    operation:Literal['source','brief','rebuild','all']
    source:Source|None=None
    source_id:Key|None=None
    brief:Brief|None=None


def tally(records):
    return count_origins((r['origin'],r['stance'],r['assessment']['risk']) for r in records.values())


def count_origins(rows):
    count=0
    positive,negative,weak=set(),set(),set()
    for origin,stance,risk in rows:
        count+=1
        if stance=="context":
            continue
        name=" ".join(origin.casefold().split())
        if stance=="supports":
            positive.add(name)
            if risk=="high":
                weak.add(name)
        elif stance=="challenges":
            negative.add(name)
    return dict(support=len(positive-negative),opposition=len(negative),conflicts=len(positive & negative),
                high_risk=len((positive-negative)&weak),sources=count)


class BranchPlanner(Planner):
    """Keep unmodified source text out of evaluation. Metadata is read from catalog."""
    def __init__(self, db, scope):
        self.edit_keys=set()
        super().__init__(graph(scope,self),connection=db,scope=scope)

    def preview(self,edits=None,*,full=False):
        self.edit_keys=set(edits or {})
        return super().preview(edits,full=full)

    def snapshot(self,version=None):
        if version is not None and version!=self.version():
            raise ValueError("Stale preview. Preview again.")
        rows=self.db.execute("""SELECT h.item,r.value_json FROM head h JOIN revision r USING(item,run_id)
                          WHERE h.scope=? AND (h.kind!='source' OR h.item=?)""",
                          (self.scope, "src/"+self.scope+"/brief"))
        state={k:json.loads(v) for k,v in rows}
        for k in self.edit_keys:
            if k in state:
                continue
            row=self.db.execute("""SELECT value_json FROM head JOIN revision USING(item,run_id)
                                   WHERE item=?""",(k,)).fetchone()
            if row:
                state[k]=json.loads(row[0])
        return state

    def tally(self,proposals):
        # Only edited active records are present in proposals. Disabled ones disappear.
        def items():
            for k,origin,stance,risk in self.db.execute("""SELECT item,origin,stance,risk FROM catalog
                               WHERE scope=? AND active=1""",(self.scope,)):
                if k not in self.edit_keys:
                    yield origin,stance,risk
            for obj in proposals.values():
                yield obj['origin'],obj['stance'],obj['assessment']['risk']
        return count_origins(items())


def graph(branch,planner=None):
    def key(kind):
        return kind+"/"+branch
    def brief(inputs):
        values=list(inputs.values())
        if len(values)!=1:
            raise ValueError("Create a goal before adding sources.")
        return values[0]["brief"]
    b,c,d=key("config"),key("claim"),key("decision")
    def decide(x):
        claim=x[c]
        if claim["opposition"]:
            return dict(stage="review",message="Review conflicting evidence")
        if claim["support"]<x[b]["threshold"]:
            return dict(stage="test",message="Collect more evidence")
        return dict(stage="ready",message="Threshold met · review next step")
    def goals(which):
        def evaluate(x):
            stage=x[d]["stage"]
            if stage=="ready":
                return {"title":x[b][which]}
            if which=="medium":
                return {"title":"Hold for evidence · "+x[b][which]}
            if which=="week":
                return {"title":"Reconcile opposing sources" if stage=="review" else "Check the next independent source"}
            return {"title":("Resolve the disagreement · " if stage=="review" else "Test the assumption · ")+x[b]["question"]}
        return evaluate
    def taskgen(x):
        phase=x[d]["stage"]
        tasks=[]
        if phase=="ready":
            steps=[(s["title"],s["minutes"]) for s in x[b]["steps"]]
        elif phase=="review":
            steps=[("Read the opposing evidence",20),("Compare the underlying records",30),("Document what would resolve the conflict",20)]
        else:
            steps=[("Review the current evidence",15),("Find an independent source",30),("Verify and record its strongest passage",20)]
        for idx,(label,mins) in enumerate(steps):
            sig=hashlib.sha256((x[b]['question']+'|'+phase+'|'+label).encode()).hexdigest()[:14]
            tid=f"{branch}:{phase}:{sig}"
            if any(t["key"]==tid for t in tasks):
                raise ValueError("Give each step a unique title.")
            tasks.append(asdict(Task(tid,label,mins,x[b]["priority"],(tasks[-1]["key"],) if tasks else ())))
        return {"tasks":tasks}
    rules={
        b:Rule("config",{},brief,"brief/"+branch),
        c:Rule("claim",{},planner.tally if planner else tally,branch,temporal_sources=bool(planner)),
        d:Rule("decision",{c:("support","opposition"),b:("threshold",)},decide),
        key("long"):Rule("long",{b:("long",)},lambda x:dict(title=x[b]["long"])),
    }
    for kind in ("short","medium","week"):
        deps={b:(kind,"question"),d:("stage",)}
        if kind=="week":
            deps[key("short")]=("title",)
        rules[key(kind)]=Rule(kind,deps,goals(kind))
    rules[key("backlog")]=Rule("backlog",{key("week"):("title",),b:("priority","steps","question"),d:("stage",)},taskgen)
    return rules


def branches(db):
    return [r[0] for r in db.execute("SELECT scope FROM head WHERE kind='config' ORDER BY rowid")]


def head(db,key):
    row=db.execute("SELECT value_json FROM head JOIN revision USING(item,run_id) WHERE item=?",(key,)).fetchone()
    if not row:
        raise ValueError("Item no longer exists.")
    return json.loads(row[0])


def configure(db,p):
    b=p.scope
    edits={}
    if p.operation=="brief":
        if not p.brief:
            raise ValueError("Missing goal")
        edits["src/"+b+"/brief"]=dict(topic="brief/"+b,active=True,origin="Owner",locator="Goal settings",
              excerpt=p.brief.question,assessment=assess(None,None,None,"User-defined criterion"),brief=p.brief.model_dump())
    if p.operation=="source":
        if not p.source or not p.source_id or p.source_id=="brief":
            raise ValueError("Missing source")
        s=p.source
        raw=s.model_dump(exclude={"incentives","selection","framing","reason","body"})
        digest=hashlib.sha256((s.body or s.excerpt).encode()).hexdigest()
        raw.update(topic=b,digest=digest,assessment=assess(s.incentives,s.selection,s.framing,s.reason))
        edits["src/"+b+"/"+p.source_id]=raw
    return edits


def preview(db,p,commit=False):
    # Build the same proposal on acceptance. Ignore client-supplied computed values.
    version=db.execute("SELECT coalesce(max(id),0) FROM run").fetchone()[0]
    if p.base!=version:
        raise ValueError("The plan changed. Reload and preview again.")
    existing=branches(db)
    if p.operation not in ("brief","all") and p.scope not in existing:
        raise ValueError("Select an existing goal.")
    changes=[]
    visited=[]
    entries=[]
    scopes=existing if p.operation=="all" else [p.scope]
    if not scopes:
        raise ValueError("Create your first goal.")
    with db:
        edits=configure(db,p)
        for b in scopes:
            planner=BranchPlanner(db,b)
            draft=planner.preview(edits,full=p.operation in ("rebuild","all"))
            if draft.base!=version:
                raise ValueError("The plan changed. Preview again.")
            visited.extend(draft.evaluated)
            entries.extend(draft.entries)
            for k,(old,new) in planner.diff(draft).items():
                if k.startswith(("src/","config/")):
                    continue
                changes.append(dict(key=k,before=old,after=new))
        if not commit:
            db.rollback()  # A discarded preview never retains an imported document.
            return dict(visited=visited,changes=changes,has_edits=bool(entries))
    final=Draft(version,p.operation in ("rebuild","all"),tuple(visited),tuple(entries))
    label={"brief":"Goal settings","source":"Evidence","rebuild":"Branch rebuild","all":"Full rebuild"}[p.operation]
    def publish(conn,number,d):
        if p.operation=="source":
            jobs.save_text(conn,p.source.body or p.source.excerpt)
        jobs.publish(conn,number,d)
    run=planner.accept(final,label+" · "+p.scope,publish)
    return dict(run=run,visited=visited,changes=changes)


def add_demo(db):
    brief=Brief(title="API reliability service",question="Will three customers pay for the same monthly API report?",
          short="Document the shared audit workflow",medium="Review a small monitoring prototype",
          long="Grow recurring service revenue",week="Map one repeatable reporting process",
          steps=[Step(title=t,minutes=n) for t,n in [("Compare customer inputs",30),("Map the common steps",45),("Write acceptance checks",30)]],
          threshold=3,priority=6)
    preview(db,Proposed(base=0,scope=DEMO,operation="brief",brief=brief),True)
    for i,letter in enumerate("ABC"):
        s=Source(title=f"Account {letter} · monthly report",origin="Customer "+letter,locator=f"Sample ledger / row {letter}",
                 excerpt=f"Customer {letter} paid for the recurring monthly API report.",stance="supports",
                 incentives=0,selection=0,framing=0,reason="Fictional single-account record for the demo.")
        preview(db,Proposed(base=i+1,scope=DEMO,operation="source",source_id=letter.lower(),source=s),True)
    with db:
        jobs.set_value(db,"demo",True)


def sources(db,branch="",q="",after=0,archived=False):
    args=[]
    sql="""SELECT c.*,m.proposal,m.last_check,m.message, json_extract(r.value_json,'$.watch') AS watch
         FROM catalog c JOIN revision r ON c.item=r.item AND r.run_id=c.run_id
         LEFT JOIN monitor m ON m.item=c.item """
    if q:
        terms=re.findall(r"[\w]+",q)[:8]
        if not terms:
            return {"items":[],"next":None}
        sql+=" JOIN search_index ON c.id=search_index.rowid WHERE search_index MATCH ? AND "
        args.append(" AND ".join('"'+t+'"*' for t in terms))
    else:
        sql+=" WHERE "
    sql+=" c.active=? "
    args.append(int(not archived))
    if branch:
        sql+=" AND c.scope=? "
        args.append(branch)
    if after:
        sql+=" AND c.id<? "
        args.append(after)
    rows=[dict(r) for r in db.execute(sql+" ORDER BY c.id DESC LIMIT 26",args)]
    return dict(items=rows[:25],next=rows[24]["id"] if len(rows)>25 else None)


def get_source(db,item,version=None):
    if not re.fullmatch(r"src/[a-z0-9-]+/[a-z0-9-]+",item) or item.endswith("/brief"):
        raise ValueError("Invalid evidence request.")
    history=[r[0] for r in db.execute("SELECT run_id FROM revision WHERE item=? ORDER BY run_id DESC",(item,))]
    if not history or version and version not in history:
        raise ValueError("No such source revision.")
    raw=json.loads(db.execute("SELECT value_json FROM revision WHERE item=? AND run_id=?",
                              (item,version or history[0])).fetchone()[0])
    row=db.execute("SELECT proposal FROM monitor WHERE item=?",(item,)).fetchone()
    raw["body"]=jobs.text_of(db,raw.pop("digest"))
    raw.pop("topic")
    grade=raw.pop("assessment")
    raw.update({k:grade[k] for k in ("incentives","selection","framing","reason")})
    return dict(source=raw,history=history,proposed=jobs.text_of(db,row[0]) if row and row[0] else None)


def trace(db,item,live=True,version=None):
    """Follow each exact revision once. Bound the display to 80 nodes."""
    if version is None:
        version=db.execute("SELECT run_id FROM head WHERE item=?",(item,)).fetchone()
        if not version:
            raise ValueError("Item not found")
        version=version[0]
    todo=[(item,version)]
    seen=set()
    rows=[]
    while todo and len(rows)<80:
        k,v=todo.pop(0)
        if (k,v) in seen:
            continue
        seen.add((k,v))
        row=db.execute("SELECT kind,value_json FROM revision WHERE item=? AND run_id=?",(k,v)).fetchone()
        if not row:
            raise ValueError("Revision not found")
        obj=json.loads(row[1])
        links=[dict(item=p,version=current if live else orig,fields=json.loads(fs))
               for p,orig,current,fs in db.execute("""SELECT parent,parent_run,h.run_id,fields_json FROM lineage
                 JOIN head h ON h.item=parent WHERE child=? AND child_run=? LIMIT 81""",(k,v))]
        if row[0]=="claim":
            # All evidence active at this claim revision is an input. An excluded record
            # has its own revision and never erases an earlier decision's provenance.
            b=k.split('/')[1]
            if live:
                records=db.execute("SELECT item,run_id FROM catalog WHERE scope=? AND active=1 ORDER BY id LIMIT 81",(b,))
            else:
                records=db.execute("""SELECT c.item, r.run_id FROM catalog c
                   JOIN revision r ON c.item=r.item AND r.run_id=(SELECT max(rr.run_id)
                        FROM revision rr WHERE rr.item=c.item AND rr.run_id<=?)
                   WHERE c.scope=? AND json_extract(r.value_json,'$.active')=1
                   ORDER BY c.id LIMIT 81""",(v,b))
            links=[dict(item=s,version=n,fields=["origin","stance","assessment"]) for s,n in records]
        rows.append(dict(key=k,version=v,kind=row[0],value=obj,links=links))
        todo.extend((a["item"],a["version"]) for a in links)
    return dict(nodes=rows,truncated=bool(todo))


class Window(Form):
    focus: int = Field(default=1440, strict=True, ge=5, le=1440)
    start:int=Field(ge=0,lt=1440)
    minutes:int=Field(ge=0,le=1440)
    @model_validator(mode="after")
    def fits(self):
        if self.start+self.minutes>1440:
            raise ValueError("A time window cannot extend past midnight.")
        return self


class Capacity(Form):
    weekly:list[Window]=Field(min_length=7,max_length=7)
    overrides:dict[date,Window]=Field(default_factory=dict,max_length=400)


def summary(db,now=None, *, inside_transaction=False):
    now=now or datetime.now(TZ)
    if not inside_transaction:
        db.execute("BEGIN")
    try:
        base=db.execute("SELECT coalesce(max(id),0) FROM run").fetchone()[0]
        all_goals={}
        work=[]
        for b,kind,rev,data in db.execute("""SELECT h.scope,h.kind,h.run_id,r.value_json FROM head h
                   JOIN revision r USING(item,run_id) WHERE h.kind!='source' ORDER BY h.scope"""):
            g=all_goals.setdefault(b,{"id":b,"versions":{}})
            g[kind]=json.loads(data)
            g["versions"][kind]=rev
            if kind=="backlog":
                work.extend(Task(**t) for t in g[kind]["tasks"])
        for row in db.execute("SELECT id,title,minutes,priority,after_id FROM custom_task"):
            work.append(Task(*row[:4],(row[4],) if row[4] else ()))
        done={r[0] for r in db.execute("SELECT id FROM progress")}
        original = {t.key:t.minutes for t in work}
        multiplier = jobs.setting(db,"effort_percent",100)
        if multiplier != 100:
            work = [replace(t,minutes=(t.minutes*multiplier+99)//100) if t.key not in done else t for t in work]
        capacity=jobs.setting(db,"capacity",dict(weekly=[dict(start=1080,minutes=90) for _ in range(7)],overrides={}))
        windows=[]
        days=[]
        for i in range(7):
            day=now.date()+timedelta(days=i)
            value=capacity["overrides"].get(day.isoformat(),capacity["weekly"][day.weekday()])
            start=value["start"]
            end=start+value["minutes"]
            if i==0:
                start=max(start,now.hour*60+now.minute+(1 if now.second else 0))
            if start<end:
                windows.append((i*1440+start,i*1440+end))
            days.append(dict(date=day.isoformat(),**value,free=max(0,end-start)))
        strategy = life.Strategy(db, now.date())
        pins = {r["id"]: dict(r) for r in db.execute("SELECT * FROM task_pin")}
        offsets = {key: (date.fromisoformat(r["day"])-now.date()).days*1440+r["start"]
                   for key,r in pins.items()}
        limits = {i:day.get("focus",1440) for i,day in enumerate(days)}
        result = schedule(work, windows, done=done, rank=strategy.rank, budget=strategy.profile.minutes,
                          pins=offsets, focus=limits, today_window=(
                              days[0]["start"],now.hour*60+now.minute+bool(now.second),
                              days[0]["start"]+days[0]["minutes"]))
        result["pins"] = pins
        return dict(base=base,goals=list(all_goals.values()),tasks=[dict(**asdict(t),original=original[t.key],done=t.key in done) for t in work],
                    schedule=result,strategy=strategy.summary(),days=days,capacity=capacity,demo=jobs.setting(db,"demo",False),
                    sources=db.execute("SELECT count(*) FROM catalog WHERE active=1").fetchone()[0],
                    updates=db.execute("SELECT count(*) FROM monitor WHERE proposal IS NOT NULL").fetchone()[0])
    finally:
        if not inside_transaction:
            db.rollback()
