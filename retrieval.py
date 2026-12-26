"""Bounded reciprocal rank fusion over live source revisions."""
import json
import math
import re

import httpx
from pydantic import Field

import jobs
import planning


class Query(planning.Form):
    branch: planning.Key
    text: str = Field(min_length=1, max_length=250)
    model: str = Field(default="", max_length=220)


def normalize(vector):
    if (not isinstance(vector, list) or not 1 <= len(vector) <= 8192
            or not all(type(v) in (int, float) and math.isfinite(v) for v in vector)):
        raise ValueError("Unexpected embedding format")
    norm = math.hypot(*vector)
    if not norm or not math.isfinite(norm):
        raise ValueError("Empty embedding")
    return [v / norm for v in vector]


def embed(url, model, texts):
    reply = httpx.post(url + "/api/embed", json={"model": model, "input": texts},
                       timeout=90, trust_env=False)
    reply.raise_for_status()
    vectors = reply.json().get("embeddings")
    if not isinstance(vectors, list) or len(vectors) != len(texts):
        raise ValueError("Choose a local embedding model.")
    return [normalize(v) for v in vectors]


def search(path, query, models, local):
    raw = re.findall(r"\w+", query.text)[:10]
    if not raw:
        raise ValueError("Enter words to search.")
    terms = " OR ".join('"'+t+'"*' for t in raw)
    model = query.model
    if model and model not in {m["id"] for m in models()}:
        raise ValueError("Choose an installed local embedding model.")
    with jobs.connect(path) as db:
        db.execute("BEGIN")
        lexical = [tuple(r) for r in db.execute("""SELECT c.item,c.run_id FROM search_index
          JOIN catalog c ON c.id=search_index.rowid WHERE search_index MATCH ?
          AND c.scope=? AND c.active=1 ORDER BY rank,c.id DESC LIMIT 40""", (terms,query.branch))]
        if model:
            selection = db.execute("""SELECT c.item,c.run_id,c.title,
              json_extract(r.value_json,'$.excerpt'),e.vector FROM catalog c
              JOIN revision r USING(item,run_id) LEFT JOIN embedding e ON
              e.item=c.item AND e.rev=c.run_id AND e.model=?
              WHERE c.active=1 AND c.scope=? ORDER BY c.run_id DESC LIMIT 256""", (model,query.branch))
            candidates = list(selection)
    semantic = []
    missing = []
    if model:
        vectors = {(k,v):json.loads(z) for k,v,_,_,z in candidates if z}
        missing = [((k,v),title+"\n"+excerpt) for k,v,title,excerpt,z in candidates if not z]
        batch = missing[:16]
        q, *new = embed(local, model, [query.text]+[t for _,t in batch])
        fresh = {ref:vec for (ref,_),vec in zip(batch,new)}
        vectors.update(fresh)
        if any(len(q) != len(vec) for vec in vectors.values()):
            raise ValueError("Embedding dimensions changed. Choose a different model tag.")
        sims = {ref: math.fsum(a*b for a,b in zip(q,vec)) for ref,vec in vectors.items()}
        semantic = sorted((k for k in sims if sims[k] > 0), key=lambda k:(-sims[k],k))[:40]
        with jobs.connect(path) as db, db:
            for (key,rev),vec in fresh.items():
                db.execute("""INSERT OR REPLACE INTO embedding SELECT item,run_id,?,?
                    FROM catalog WHERE item=? AND active=1 AND run_id=?""",
                    (model,json.dumps(vec),key,rev))
    scores = {}
    for ranking in [lexical,semantic]:
        for i,ref in enumerate(ranking):
            scores[ref] = scores.get(ref,0) + 1/(61+i)
    results = []
    with jobs.connect(path) as db:
        db.execute("BEGIN")
        for key,rev in sorted(scores,key=lambda k:(-scores[k],k)):
            row = db.execute("""SELECT r.value_json FROM catalog c JOIN revision r USING(item,run_id)
                     WHERE c.item=? AND c.run_id=? AND c.active=1 AND c.scope=?""",
                     (key,rev,query.branch)).fetchone()
            if not row:
                continue
            source = json.loads(row[0])
            results.append(dict(id=key, revision=rev, lexical=(key,rev) in lexical,
                                semantic=(key,rev) in semantic, risk=source["assessment"]["risk"],
                                **{k:source[k] for k in ("title","origin","locator","excerpt","stance")}))
            if len(results)==12:
                break
    return dict(items=results, pending=max(len(missing)-16,0))
