"""Bounded GraphQL projection of the actual revision graph."""
import re

from fastapi import APIRouter, Request
from graphql import (GraphQLError, build_schema, execute_sync, parse, validate,
                     FieldNode, OperationDefinitionNode, OperationType)
from pydantic import Field

import planning
import strategy

router = APIRouter()
schema = build_schema("""
type Query {
  graph(branch: ID!, root: String = "backlog", live: Boolean = true, version: Int): Graph!
}
type Graph { nodes: [Node!]!, truncated: Boolean!, versions: [Int!]! }
type Node {
  id: ID!, key: String!, kind: String!, version: Int!, title: String!,
  detail: String, stance: String, risk: String, origin: String, locator: String,
  inputs: [Input!]!
}
type Input { id: ID!, fields: [String!]! }
""")


def graph(_, info, branch, root="backlog", live=True, version=None):
    if root not in planning.KINDS or not re.fullmatch("[a-z0-9-]{1,40}", branch):
        raise ValueError("Invalid goal or node")
    db = info.context
    key = root + "/" + branch
    versions = [row[0] for row in db.execute(
        "SELECT run_id FROM revision WHERE item=? ORDER BY run_id DESC LIMIT 50", (key,))]
    if not versions or (version is not None and (version < 1 or live and version != versions[0])):
        raise ValueError("Choose an available revision")
    trace = planning.trace(db, key, live=live, version=version)
    result = []
    for item in trace["nodes"]:
        v, kind, rev = item["value"], item["kind"], item["version"]
        ident = item["key"] + "@" + str(rev)
        title = v.get("title") or v.get("message") or v.get("origin") or kind.title()
        if kind == "claim":
            title = f"{v['support']} supporting · {v['opposition']} opposing"
        if kind == "backlog":
            title = f"{len(v['tasks'])} planned steps"
            for t in v["tasks"]:
                result.append(dict(id=t["key"]+"@"+str(rev), key=t["key"], kind="task",
                                   version=rev, title=t["title"], detail=str(t["minutes"])+" min",
                                   inputs=[dict(id=ident, fields=["tasks"])]))
        inputs = [dict(id=e["item"]+"@"+str(e["version"]), fields=e["fields"]) for e in item["links"]]
        result.append(dict(id=ident, key=item["key"], kind="brief" if v.get("brief") else kind,
                           title=title, version=rev, detail=v.get("question") or v.get("excerpt"),
                           origin=v.get("origin"), locator=v.get("locator"), stance=v.get("stance"),
                           risk=v.get("assessment", {}).get("risk"), inputs=inputs))
    seen = {r["id"] for r in result}
    for row in result:
        row["inputs"] = [x for x in row["inputs"] if x["id"] in seen]
    return dict(nodes=result, versions=versions, truncated=trace["truncated"])


schema.query_type.fields["graph"].resolve = graph


class Query(planning.Form):
    query: str = Field(min_length=1, max_length=3200)
    variables: dict = Field(default_factory=dict, max_length=4)


def bounded(selection, depth=0):
    if depth > 3:
        return 1000
    count = 0
    for item in selection.selections:
        if not isinstance(item, FieldNode) or item.name.value.startswith("__"):
            return 1000
        count += 1 + (bounded(item.selection_set, depth+1) if item.selection_set else 0)
    return count


@router.post("/api/graphql")
def query(request: Request, data: Query):
    try:
        doc = parse(data.query, max_tokens=250)
        op = doc.definitions[0]
        if (len(doc.definitions) != 1 or not isinstance(op, OperationDefinitionNode)
                or op.operation != OperationType.QUERY or len(op.selection_set.selections) != 1
                or bounded(op.selection_set) > 32 or validate(schema, doc)):
            raise ValueError("Use a single bounded graph query.")
    except (GraphQLError, RecursionError):
        raise ValueError("Invalid graph query.") from None
    with strategy.session(request) as db:
        result = execute_sync(schema, doc, context_value=db, variable_values=data.variables)
    if result.errors:
        raise ValueError("Check the branch, node and revision.")
    return {"data": result.data}
