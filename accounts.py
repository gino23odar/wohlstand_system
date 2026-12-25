"""Optional single-machine sign-in. The browser only receives a public profile label."""
import base64
import hashlib
import json
import os
from pathlib import Path
import secrets
import tempfile
from threading import RLock
import time
from urllib.parse import urlencode, urlsplit
import uuid
import httpx
import jwt

ISSUER="https://auth.openai.com"
RESOURCE="https://api.openai.com/v1"
AUTH=ISSUER+"/api/accounts/authorize"
TOKEN=ISSUER+"/api/accounts/oauth/token"
GRANT="chatgpt.tokens.use.direct"
SCOPES="openid profile email offline_access resource.invoke "+GRANT
FIRST="dynamic_agent_client"


class AuthError(ValueError):
    pass


class UsageError(AuthError):
    pass


def check_response(r):
    if r.status_code==429:
        raise UsageError("Usage limit reached. Check Manage usage or wait for a reset.")
    if r.status_code!=200:
        raise AuthError({400:"Request rejected. Check the model or reconnect.",
                         401:"Sign in again and allow ChatGPT plan usage.",
                         403:"Access unavailable for this account or region.",
                         503:"Plan usage is unavailable. Try again later."}.get(
                         r.status_code, f"Provider returned HTTP {r.status_code}."))


def completed(lines):
    chunks=[]
    for line in lines:
        if not line.startswith("data:"):
            continue
        raw=line[5:].strip()
        if raw=="[DONE]":
            break
        event=json.loads(raw)
        kind=event.get("type")
        if kind=="response.output_text.delta":
            chunks.append(event["delta"])
        if kind in {"response.failed","error","response.incomplete"}:
            if "subscription_sharing_usage" in raw or "usage_limit" in raw:
                raise UsageError("Plan limit or availability issue. Check Manage usage.")
            raise AuthError("The response did not complete. No changes applied.")
        if kind=="response.completed":
            if chunks:
                return "".join(chunks)
            out=event.get("response",{}).get("output",[])
            text="".join(c.get("text","") for o in out for c in o.get("content",[]) if c.get("type")=="output_text")
            if text:
                return text
        if sum(map(len,chunks))>100_000:
            break
    raise AuthError("Incomplete response. No changes applied.")


def discovery():
    r=httpx.get(ISSUER+"/.well-known/openid-configuration",timeout=10)
    r.raise_for_status()
    conf=r.json()
    if conf["issuer"]!=ISSUER or conf['authorization_endpoint']!=AUTH or conf['token_endpoint']!=TOKEN:
        raise AuthError("Unexpected sign-in configuration.")
    for name in ["jwks_uri","revocation_endpoint"]:
        if name in conf and not conf[name].startswith(ISSUER+"/"):
            raise AuthError("Unexpected endpoint.")
    return conf


def identity(token,client,nonce):
    uri=discovery()["jwks_uri"]
    hdr=jwt.get_unverified_header(token)
    if hdr.get("alg")!="RS256" or not hdr.get('kid'):
        raise AuthError("Unsupported ID token")
    key=jwt.PyJWKClient(uri,timeout=10).get_signing_key_from_jwt(token).key
    result=jwt.decode(token,key,algorithms=["RS256"],audience=client,issuer=ISSUER,
                      options={"require":["sub","exp","iat","nonce","aud","iss"]})
    if not secrets.compare_digest(result["nonce"],nonce) or result.get("azp",client)!=client:
        raise AuthError("Identity check failed.")
    return result


def exchange(data):
    r=httpx.post(TOKEN,data={**data,"resource":RESOURCE},timeout=20)
    if r.status_code!=200:
        raise AuthError("Authorization expired or was declined. Please sign in again.")
    return r.json()


class Accounts:
    def __init__(self,folder):
        self.path=Path(folder)/"chatgpt-session.bin"
        self.lock=RLock()
        self.pending={}
        self.allowed={}
        if self.path.exists():
            raw=self.path.read_bytes()
            if os.name=="nt":
                import win32crypt
                raw=win32crypt.CryptUnprotectData(raw,None,None,None,1)[1]
            elif self.path.stat().st_mode & 0o077:
                raise AuthError("Restrict chatgpt-session.bin permissions to 0600.")
            self.data=json.loads(raw)
        else:
            self.data={"host":uuid.uuid4().urn,"profiles":{},"active":"","welcomed":False}
            self.save()

    def save(self):
        raw=json.dumps(self.data).encode()
        if os.name=="nt":
            import win32crypt
            raw=win32crypt.CryptProtectData(raw,"Wohlstand",None,None,None,1)
        f=tempfile.NamedTemporaryFile(dir=self.path.parent,delete=False)
        try:
            with f:
                f.write(raw)
                f.flush()
                os.fsync(f.fileno())
            os.replace(f.name,self.path)
        finally:
            Path(f.name).unlink(missing_ok=True)

    def profile(self,ref):
        p=self.data["profiles"].get(ref)
        if not p:
            raise AuthError("Choose a saved registration.")
        return p

    def public(self):
        with self.lock:
            profiles=[dict(id=ref,label=f"Account {i} · {p.get('email') or 'Registration'}",
                           connected=bool(p.get("access_token")),enabled=GRANT in p.get("scopes",[]))
                      for i,(ref,p) in enumerate(self.data["profiles"].items(),1)]
            return dict(profiles=profiles,active=self.data["active"],welcomed=self.data["welcomed"])

    def select(self,ref):
        with self.lock:
            self.profile(ref)
            self.data['active']=ref
            self.save()

    def begin(self,callback,ref="",reconsent=False):
        with self.lock:
            url=urlsplit(callback)
            if url.scheme!="http" or url.hostname!="127.0.0.1" or url.path!="/auth/callback":
                raise AuthError("Expected a loopback callback.")
            current=self.profile(ref) if ref else {}
            state,nonce,verifier=[secrets.token_urlsafe(48) for _ in range(3)]
            self.pending={k:v for k,v in self.pending.items() if time.time()-v[0]<600}
            self.pending[state]=(time.time(),ref,callback,nonce,verifier)
            args=dict(client_id=current.get("client_id",FIRST),ext_agent_host_id=self.data["host"],
                      response_type="code",redirect_uri=callback,scope=SCOPES,resource=RESOURCE,
                      state=state,nonce=nonce,code_challenge_method="S256",
                      code_challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("="))
            if not ref:
                args["agent_name_hint"]="Wohlstand"
            elif current.get("email"):
                args["login_hint"]=current['email']
            if reconsent:
                args["prompt"]="consent"
            return AUTH+"?"+urlencode(args)

    def callback(self,params):
        with self.lock:
            pending=self.pending.pop(params.get("state",""),None)
            if not pending or time.time()-pending[0]>600:
                raise AuthError("Sign-in request expired.")
            if params.get("error") or not params.get("code"):
                raise AuthError("Sign-in was declined.")
            _,ref,callback,nonce,verifier=pending
            old=self.profile(ref) if ref else {}
            client=params.get("client_id",old.get("client_id"))
            if not client or client==FIRST or (old and old["client_id"]!=client):
                raise AuthError("Client registration did not match.")
            if not ref:
                for existing,p in self.data["profiles"].items():
                    if p["client_id"]==client:
                        ref,old=existing,p
                        break
                else:
                    ref=uuid.uuid4().hex
                    self.data["profiles"][ref]={"client_id":client}
                    self.save()
            result=exchange(dict(grant_type="authorization_code",client_id=client,
                                 code=params["code"],code_verifier=verifier,redirect_uri=callback))
            claims=identity(result["id_token"],client,nonce)
            if old.get("sub") and claims["sub"]!=old["sub"]:
                raise AuthError("Account identity changed. Add another account separately.")
            self.data["profiles"][ref]=dict(client_id=client,email=claims.get("email"),sub=claims["sub"],
                         id_token=result["id_token"],access_token=result.get("access_token"),
                         refresh_token=result.get("refresh_token"),scopes=result.get("scope","").split(),
                         expires=time.time()+int(result.get("expires_in",0)))
            self.data["active"]=ref
            self.allowed.pop(ref,None)
            self.save()

    def logout(self,ref):
        with self.lock:
            old=self.profile(ref)
            confirmed=True
            if old.get("refresh_token"):
                confirmed=False
                for pause in (0,.4,1):
                    time.sleep(pause)
                    try:
                        url=discovery()["revocation_endpoint"]
                        r=httpx.post(url,data={"token":old["refresh_token"],"token_type_hint":"refresh_token",
                                              "client_id":old["client_id"]},timeout=6)
                        confirmed=r.status_code==200
                        if r.status_code<500:
                            break
                    except Exception:
                        continue
            self.data['profiles'][ref]={k:old[k] for k in ('sub','email','client_id') if k in old}
            self.allowed.pop(ref,None)
            self.save()
            return confirmed

    def headers(self,ref):
        with self.lock:
            if self.data["active"]!=ref:
                raise AuthError("The active account changed. Refresh first.")
            p=self.profile(ref)
            if not p.get("access_token") or GRANT not in p.get("scopes",[]):
                raise AuthError("Authorize ChatGPT plan usage first.")
            if p["expires"]<time.time()+75:
                if not p.get("refresh_token"):
                    raise AuthError("Sign in again.")
                new=exchange(dict(grant_type="refresh_token",client_id=p["client_id"],refresh_token=p["refresh_token"]))
                p.update(access_token=new["access_token"],refresh_token=new.get("refresh_token",p["refresh_token"]),
                         expires=time.time()+int(new["expires_in"]))
                if "scope" in new:
                    p["scopes"]=new["scope"].split()
                self.save()
                if GRANT not in p["scopes"]:
                    raise AuthError("ChatGPT plan access was removed.")
            return {"Authorization":"Bearer "+p["access_token"]}

    def models(self,ref):
        r=httpx.get(RESOURCE+"/models",headers=self.headers(ref),timeout=20)
        check_response(r)
        models=[dict(id=m["slug"],label=m.get("display_name") or m["slug"])
                for m in r.json()["models"] if m.get("visibility")=="list"]
        self.allowed[ref]=set(m["id"] for m in models)
        return models

    def respond(self,ref,model,prompt):
        if model not in self.allowed.get(ref,set()):
            raise AuthError("Reload the model list for the selected account.")
        data=dict(model=model,store=False,stream=True,input=[dict(role="user",content=prompt)])
        with httpx.stream("POST",RESOURCE+"/responses",headers=self.headers(ref),json=data,timeout=150) as r:
            check_response(r)
            return completed(r.iter_lines())
