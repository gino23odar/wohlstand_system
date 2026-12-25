import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,main
from unittest.mock import patch,Mock
from urllib.parse import urlsplit,parse_qs
import time
import httpx
from fastapi.testclient import TestClient
from datetime import datetime
import accounts
import app
import documents
import jobs
import planning as p


class Setup(TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.app=app.create(self.temp.name,background=False)
        self.path=self.app.state.dbpath
        self.c=TestClient(self.app,base_url="http://127.0.0.1:8765",headers={"x-planner":"local"})
        self.addCleanup(self.c.close)
        self.assertEqual(self.c.post("/api/sample").status_code,200)
        self.ctx=jobs.connect(self.path)
        self.db=self.ctx.__enter__()
        self.addCleanup(self.db.close)
        self.a=self.app.state.accounts

    def home(self):
        return self.c.get("/api/home").json()

    def change(self,key="c",**changes):
        s=self.c.get("/api/source?item=src/reliability/c").json()["source"]
        return dict(operation="source",source_id=key,scope="reliability",source={**s,**changes},base=self.home()["base"])

    def post(self,route,data):
        r=self.c.post("/api/"+route,json=data)
        self.assertEqual(r.status_code,200,r.text[:140])
        return r.json()

    def drain(self,f=None):
        while job:=jobs.claim(self.db):
            jobs.execute(self.db,job,f)


class AppCases(Setup):
    def test_local_and_no_fallback(self):
        self.assertEqual(self.c.get("/",headers={"host":"example.net"}).status_code,403)
        self.assertEqual(self.c.get("/api/home",headers={"x-planner":""}).status_code,403)
        self.assertEqual(self.c.post("/api/sample",headers={"origin":"https://example.net"}).status_code,403)
        self.assertEqual(self.c.get("/").status_code,200)
        self.assertIn("const",self.c.get("/static/app.js").text)
        self.assertIn("default-src",self.c.get("/").headers["content-security-policy"])
        with patch("accounts.httpx.get") as remote:
            self.assertEqual(self.c.get("/api/models?provider=chatgpt").status_code,400)
            remote.assert_not_called()

    def test_source_edit_and_full_comparison(self):
        change=self.change(active=False)
        snap=self.home()
        d=self.post("preview",change)
        self.assertNotIn("long/reliability",d["visited"])
        self.assertEqual(snap["base"],self.home()["base"])
        self.post("apply",change)
        self.assertEqual(self.home()["goals"][0]["claim"]["support"],2)
        self.assertEqual(self.c.post("/api/apply",json=change).status_code,400)
        full=self.post("apply",{"base":5,"scope":"reliability","operation":"all"})
        self.assertFalse(full["changes"])
        self.assertEqual(self.home()["goals"][0]["versions"]["long"],6)
        self.assertTrue(p.get_source(self.db,"src/reliability/c",4)["source"]["active"])
        self.assertFalse(p.get_source(self.db,"src/reliability/c")["source"]["active"])
        self.post("apply",self.change(active=True))
        self.assertEqual(self.home()["goals"][0]["claim"]["support"],3)
        self.assertEqual(self.db.execute("PRAGMA foreign_key_check").fetchall(),[])

    def test_new_goal_rebuild_isolation(self):
        v={**self.home()["goals"][0]["config"],"question":"What if demand falls?"}
        self.post("apply",dict(operation="brief",brief=v,scope="other",base=4))
        r=self.post("apply",dict(operation="rebuild",scope="other",base=5))
        self.assertTrue(all(k.endswith("/other") for k in r["visited"]))
        self.assertEqual(p.trace(self.db,"long/reliability")["nodes"][0]["version"],1)
        self.assertEqual(len(self.home()["goals"]),2)
        full=self.post("apply",dict(operation="all",scope="other",base=6))
        self.assertEqual(len(full["visited"]),16)
        self.assertTrue(all(g["versions"]["long"]==7 for g in self.home()["goals"]))
        self.assertEqual(self.db.execute("SELECT COUNT(DISTINCT scope) FROM head").fetchone()[0],2)

    def test_preview_has_no_document_side_effect(self):
        before=self.db.execute("SELECT count(*) FROM document").fetchone()[0]
        s=self.change(body="New source",excerpt="source",origin="C")
        self.post("preview",s)
        self.assertEqual(before,self.db.execute("SELECT count(*) FROM document").fetchone()[0])
        s["source"]["excerpt"]="False quote"
        self.assertEqual(self.c.post("/api/apply",json=s).status_code,422)
        self.assertEqual(self.home()["base"],4)

    def test_risk_and_duplicate_origins_and_opposition(self):
        r=self.post("apply",self.change("d",origin=" CUSTOMER   C ",selection=2,incentives=1,framing=2))
        self.assertNotIn("decision/reliability",r["visited"])
        self.assertEqual(self.home()["goals"][0]["claim"]["support"],3)
        self.post("apply",self.change("d",stance="challenges"))
        self.assertEqual(self.home()["goals"][0]["decision"]["stage"],"review")
        self.assertEqual(self.home()["goals"][0]["claim"]["conflicts"],1)
        self.post("apply",self.change("d",stance="context"))
        self.assertEqual(self.home()["goals"][0]["decision"]["stage"],"ready")

    def test_trace_original_vs_current(self):
        self.post("apply",self.change("d",origin="Customer D"))
        self.assertEqual(len(p.trace(self.db,"backlog/reliability",False)["nodes"]),10)
        self.assertEqual(len(p.trace(self.db,"backlog/reliability",True)["nodes"]),11)

    def test_search_and_archive(self):
        self.drain()
        self.assertEqual(len(p.sources(self.db,q="report")["items"]),3)
        self.post("apply",self.change(active=False))
        self.drain()
        self.assertEqual(len(p.sources(self.db,q="report")["items"]),2)
        self.assertEqual(p.sources(self.db,archived=True)["items"][0]["title"],"Account C · monthly report")

    def test_manual_times_and_prior_progress(self):
        initial=self.home()
        key=initial["tasks"][0]["key"]
        self.post("done",{"key":key,"done":True})
        self.post("tasks",dict(branch="reliability",title="Manual step",minutes=15,priority=1))
        cap=initial["capacity"]
        cap["weekly"]=[{"start":1080,"minutes":0}]*7
        cap["overrides"]={"2027-01-04":{"start":1000,"minutes":45}}
        self.post("capacity",cap)
        r=p.summary(self.db,datetime(2027,1,4,10,tzinfo=p.TZ))
        self.assertEqual(len(r["schedule"]["blocks"]),1)
        self.assertEqual(r["schedule"]["blocks"][0][1],1045)
        self.assertEqual(r["base"],4)
        self.post("apply",self.change(active=False))
        self.post("apply",self.change(active=True))
        latest=self.home()
        self.assertTrue(latest["tasks"][0]["done"])
        self.assertEqual(latest["tasks"][-1]["title"],"Manual step")

    def test_window_validation(self):
        data=self.home()["capacity"]
        data["weekly"][0]["minutes"]=1440
        self.assertEqual(self.c.post("/api/capacity",json=data).status_code,422)

    def test_registered_file(self):
        self.assertEqual(self.c.post("/api/import?kind=txt",content=b"data").json(),{"text":"data"})
        self.assertEqual(documents.extract(b"<html><script>bad</script><p>Hello</p></html>","html"),"Hello")
        self.assertRaises(documents.InputError,documents.extract,b"%PDF-broken","pdf")
        with patch("documents.socket.getaddrinfo",return_value=[(2,1,6,"",("127.0.0.1",443))]):
            with self.assertRaisesRegex(documents.InputError,"public"):
                documents.fetch_text("https://example.invalid")
        for u in ["file:///tmp/x","http://local","https://a:b@example.net","https://a:9090/"]:
            self.assertRaises(documents.InputError,documents.check_url,u)

    def test_web_change_review(self):
        self.post("apply",self.change(watch=True,locator="https://example.org"))
        self.db.execute("UPDATE monitor SET due=0")
        self.db.commit()
        jobs.watch_due(self.db)
        self.drain(lambda u:"Updated web page")
        self.assertEqual(self.home()["base"],5)
        self.assertEqual(self.home()["updates"],1)
        self.assertEqual(p.get_source(self.db,"src/reliability/c")["proposed"],"Updated web page")

    def test_stale_ai_preview(self):
        prompt=self.c.get("/api/prompt?branch=reliability").json()["text"]
        self.post("apply",self.change(active=False))
        with patch("accounts.Accounts.respond") as ai:
            res=self.c.post("/api/draft",json=dict(branch="reliability",model="test",preview=prompt,provider="chatgpt"))
            ai.assert_not_called()
            self.assertEqual(res.status_code,400)

    def test_draft_manual_and_schema(self):
        cfg=self.home()["goals"][0]["config"]
        raw={k:cfg[k] for k in ["short","medium","long","week","steps"]}
        self.assertEqual(self.post("parse",{"text":"```json\n"+json.dumps(raw)+"\n```"}),raw)
        self.assertEqual(self.c.post("/api/parse",json={"text":"{}"}).status_code,400)
        self.assertEqual(self.home()["base"],4)

    def test_local_model(self):
        cfg=self.home()["goals"][0]["config"]
        raw={k:cfg[k] for k in ["short","medium","long","week","steps"]}
        with patch("app.labels",return_value=[{"id":"test"}]), patch("app.httpx.post") as req:
            req.return_value.json.return_value={"message":{"content":json.dumps(raw)}}
            prompt=self.c.get("/api/prompt?branch=reliability").json()["text"]
            self.assertEqual(self.post("draft",dict(branch="reliability",model="test",preview=prompt,provider="ollama")),raw)
            self.assertEqual(req.call_args.args[0],"http://127.0.0.1:11434/api/chat")


    def test_exact_ai_excerpt_only(self):
        data=dict(branch="reliability",origin="Team",text="One client may renew.")
        prompt=self.post("review-prompt",data)["text"]
        request=dict(branch="reliability",provider="chatgpt",model="test",ref="test",preview=prompt,review=data)
        result=dict(excerpt="client may renew",stance="context",incentives=1,selection=None,framing=None,reason="Insufficient data")
        with patch("accounts.Accounts.respond",return_value=json.dumps(result)):
            self.assertEqual(self.post("draft",request),result)
        result["excerpt"]="Every customer has renewed"
        with patch("accounts.Accounts.respond",return_value=json.dumps(result)):
            self.assertEqual(self.c.post("/api/draft",json=request).status_code,400)
        self.assertEqual(self.home()["base"],4)

    def test_temporal_trace_after_exclusion_and_correction(self):
        self.post("apply",self.change(active=False))
        self.post("apply",self.change("a",title="Updated heading",active=True,origin="Customer A"))
        def evidence(item,version=None,live=False):
            return {(x["key"],x["version"]) for x in p.trace(self.db,item,live,version)["nodes"]
                    if x["kind"]=="source" and not x["key"].endswith("/brief")}
        self.assertEqual(evidence("claim/reliability",4),{("src/reliability/a",2),("src/reliability/b",3),("src/reliability/c",4)})
        self.assertEqual(evidence("claim/reliability",5),{("src/reliability/a",2),("src/reliability/b",3)})
        self.assertEqual(evidence("claim/reliability",live=True),{("src/reliability/a",6),("src/reliability/b",3)})

    def test_refresh_matches_bulk_results(self):
        for i in range(9):
            self.post("apply",self.change("s"+str(i),origin="origin"+str(i%5),stance=("supports","context","challenges")[i%3]))
            self.assertFalse(self.post("apply",dict(operation="all",scope="reliability",base=self.home()["base"]))["changes"])
            active={k:json.loads(v) for k,v in self.db.execute("""SELECT r.item,r.value_json FROM revision r
                            JOIN catalog c USING(item,run_id) WHERE c.active=1""")}
            self.assertEqual(self.home()["goals"][0]["claim"],p.tally(active))


class DeliveryTests(Setup):
    def test_queue_staleness_dead_letter_and_retry(self):
        j=jobs.claim(self.db)
        self.assertFalse(jobs.enqueue(self.db,"index",j["item"],j["revision"]))
        self.db.commit()
        self.post("apply",self.change("a",origin="Another account"))
        self.assertTrue(jobs.execute(self.db,j,None))
        self.assertEqual(self.db.execute("SELECT state FROM job WHERE id=?",(j["id"],)).fetchone()[0],"obsolete")
        self.drain()
        self.assertEqual(self.post("apply",self.change(watch=True,locator="https://example.com/"))["run"],6)
        self.post("refresh?item=src/reliability/c",{})
        self.drain(lambda _:1/0)
        for _ in range(2):
            self.db.execute("UPDATE job SET available=0 WHERE state='ready'")
            self.db.commit()
            self.drain(lambda _:1/0)
        m=jobs.metrics(self.db)
        self.assertEqual(m["counts"]["dead"],1)
        self.post("retry?job_id="+str(m["failures"][0]["id"]),{})
        self.drain(lambda _:"Valid replacement")
        self.assertFalse(jobs.metrics(self.db)["failures"])

    def test_leases(self):
        j=jobs.claim(self.db)
        with self.db:
            self.db.execute("UPDATE job SET deadline=0 WHERE id=?",(j["id"],))
        self.assertFalse(jobs.finish(self.db,j))
        self.drain()
        self.assertEqual(jobs.metrics(self.db)["counts"]["done"],3)
        self.assertFalse(jobs.finish(self.db,j))

    def test_cursor(self):
        page=self.c.get("/api/events?limit=4").json()
        following=self.c.get("/api/events?after=4&limit=2").json()
        self.assertEqual([r["id"] for r in page+following],list(range(1,7)))
        self.assertEqual(page,self.c.get("/api/events?limit=4").json())

    def test_atomic_publish(self):
        with patch("jobs.emit",side_effect=RuntimeError("test")):
            with self.assertRaises(RuntimeError):
                p.preview(self.db,p.Proposed(**self.change(active=False)),True)
        self.assertEqual(self.home()["base"],4)
        self.assertEqual(self.home()["sources"],3)


class AuthChecks(Setup):
    def begin(self,ref=""):
        return {k:v[0] for k,v in parse_qs(urlsplit(self.a.begin("http://127.0.0.1:8765/auth/callback",ref)).query).items()}
    def complete(self,grant=True):
        first=self.begin()
        reply=dict(scope=accounts.GRANT if grant else "openid",expires_in=3600,id_token="test-id",
                   access_token="test-access",refresh_token="test-refresh")
        with patch("accounts.exchange",return_value=reply),patch("accounts.identity",return_value={"sub":"sample"}):
            self.a.callback(dict(state=first["state"],code="test",client_id="issued"))
        return self.a.data["active"]

    def test_oauth_and_device(self):
        a=self.begin()
        self.assertTrue(a["ext_agent_host_id"].startswith("urn:uuid:"))
        self.assertEqual(a["client_id"],"dynamic_agent_client")
        self.assertEqual(a["code_challenge_method"],"S256")
        self.assertNotIn("code_verifier",a)
        self.assertEqual(accounts.Accounts(self.temp.name).data["host"],a["ext_agent_host_id"])
        with patch("accounts.exchange") as ex:
            self.assertRaises(accounts.AuthError,self.a.callback,dict(state=a["state"],error="access_denied"))
            self.assertRaises(accounts.AuthError,self.a.callback,dict(state=a["state"],code="test"))
            self.assertRaises(accounts.AuthError,self.a.callback,dict(state="bad"))
            ex.assert_not_called()

    def test_identity_only_and_redaction(self):
        ref=self.complete(False)
        self.assertRaises(accounts.AuthError,self.a.headers,ref)
        self.assertFalse(self.a.public()["profiles"][0]["enabled"])
        self.assertNotIn("test-",json.dumps(self.a.public()))
        self.assertFalse("agent_name_hint" in self.begin(ref))
        self.assertEqual(self.begin(ref)["client_id"],"issued")
        self.assertRaises(accounts.AuthError,self.a.callback,dict(state=self.begin(ref)["state"],code="test",client_id="other"))

    def test_refresh(self):
        ref=self.complete()
        p0=self.a.profile(ref)
        p0["expires"]=1
        with patch("accounts.exchange",return_value=dict(access_token="new",expires_in=3600,refresh_token="rotated")) as ex:
            self.assertEqual(self.a.headers(ref)["Authorization"],"Bearer new")
            self.a.headers(ref)
            self.assertEqual(ex.call_count,1)
        self.assertEqual(accounts.Accounts(self.temp.name).profile(ref)["refresh_token"],"rotated")

    def test_usage_stop_and_short_stream(self):
        self.assertRaises(accounts.UsageError,accounts.check_response,httpx.Response(429))
        self.assertRaises(accounts.UsageError,accounts.completed,['data: {"type":"response.failed","code":"subscription_sharing_usage_limit_exceeded"}'])
        delta='data: {"type":"response.output_text.delta","delta":"text"}'
        self.assertRaises(accounts.AuthError,accounts.completed,[delta])
        self.assertEqual(accounts.completed([delta,'data: {"type":"response.completed"}']),"text")

    def test_simulated_authorized_request(self):
        ref=self.complete()
        with patch("accounts.httpx.get",return_value=httpx.Response(200,json={"models":[
             {"visibility":"list","slug":"one","display_name":"One"},{"visibility":"hide","slug":"two"}]})):
            self.assertEqual(self.a.models(ref),[{"id":"one","label":"One"}])
        with patch("accounts.httpx.stream") as stream:
            stream.return_value.__enter__.return_value=httpx.Response(200,text='data: {"type":"response.output_text.delta","delta":"ok"}\n\ndata: {"type":"response.completed"}\n\n')
            self.assertEqual(self.a.respond(ref,"one","example"),"ok")
            self.assertFalse(stream.call_args.kwargs["json"]["store"])
            self.assertTrue(stream.call_args.kwargs["json"]["stream"])
            self.assertRaises(accounts.AuthError,self.a.respond,ref,"two","example")

    def test_verify_signed_identity(self):
        import jwt
        from cryptography.hazmat.primitives.asymmetric import rsa
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        payload=dict(iss=accounts.ISSUER,sub="sample",aud="app",iat=int(time.time()),nonce="test",exp=int(time.time()+1800))
        token=jwt.encode(payload,key,algorithm="RS256",headers={"kid":"sample"})
        with patch("accounts.discovery",return_value={"jwks_uri":"https://example.invalid"}),patch("jwt.PyJWKClient") as jwks:
            jwks.return_value.get_signing_key_from_jwt.return_value.key=key.public_key()
            self.assertEqual(accounts.identity(token,"app","test")["sub"],"sample")
            self.assertRaises(accounts.AuthError,accounts.identity,token,"app","wrong")
            self.assertRaises(jwt.InvalidAudienceError,accounts.identity,token,"wrong","test")


if __name__=='__main__':
    main()
