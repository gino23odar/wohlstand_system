"""Bounded local text extraction and opt-in public page refresh."""
from html.parser import HTMLParser
import http.client
import ipaddress
import io
import re
import socket
import ssl
import time
from urllib.parse import urlsplit,quote

MAX_BYTES=4_000_000
MAX_TEXT=600_000


class InputError(ValueError):
    pass


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip=0
        self.parts=[]
    def handle_starttag(self,tag,attrs):
        if tag in ("script","style","template","noscript","svg","head"):
            self.skip+=1
    def handle_endtag(self,tag):
        if tag in ("script","style","template","noscript","svg","head"):
            self.skip=max(0,self.skip-1)
        if tag in ('p','div','li','h1','h2','h3','article','td'):
            self.parts.append("\n")
    def handle_data(self,data):
        if not self.skip:
            self.parts.append(data)


def extract(raw,kind):
    if not raw or len(raw)>MAX_BYTES:
        raise InputError("Choose a nonempty file up to 4 MB.")
    try:
        if raw.startswith(b"%PDF-") or kind=="pdf":
            from pypdf import PdfReader
            doc=PdfReader(io.BytesIO(raw))
            if doc.is_encrypted or len(doc.pages)>100:
                raise InputError("Use an unlocked PDF of up to 100 pages.")
            parts=[]
            for i,page in enumerate(doc.pages):
                block=(page.extract_text() or "").strip()
                if block:
                    parts.append(f"[Page {i+1}]\n{block}")
            body="\n\n".join(parts)
        else:
            body=raw.decode("utf-8-sig")
            if kind=="html":
                page=Page()
                page.feed(body)
                body="\n".join(" ".join(s.split()) for s in "".join(page.parts).splitlines() if s.strip())
    except InputError:
        raise
    except Exception:
        raise InputError("Could not extract text. Paste the relevant passages.") from None
    if not body.strip() or "\0" in body or len(body)>MAX_TEXT:
        raise InputError("Use searchable text up to 600,000 characters.")
    return body.strip()


def check_url(url):
    try:
        parts=urlsplit(url)
        if (parts.scheme!="https" or not parts.hostname or parts.port not in (443,None)
            or parts.username is not None or parts.password is not None
            or any(c in url for c in ("\n","\r","\\","\t")) or "%" in parts.hostname):
            raise ValueError()
        return parts
    except ValueError:
        raise InputError("Use a public HTTPS address on port 443 without login details.") from None


def fetch_text(url):
    parts=check_url(url)
    try:
        host=parts.hostname.encode("idna").decode("ascii")
        addresses=socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
        if not addresses:
            raise InputError("Host not found.")
        for entry in addresses:
            ip=ipaddress.ip_address(entry[4][0])
            if not ip.is_global or ip.is_multicast or getattr(ip,"ipv4_mapped",None):
                raise InputError("Only public internet addresses can be monitored.")
        # Use the validated address, retaining the original hostname for TLS.
        fam,kind,proto,_,addr=addresses[0]
        conn=http.client.HTTPSConnection(host,timeout=12)
        t=time.monotonic()
        try:
            with socket.socket(fam,kind,proto) as plain:
                plain.settimeout(12)
                plain.connect(addr)
                conn.sock=ssl.create_default_context().wrap_socket(plain,server_hostname=host)
                target=quote(parts.path or "/",safe="/%-._~!$&'()*+,;=:@")
                if parts.query:
                    target+="?"+quote(parts.query,safe="/?%&=+,:;")
                conn.request("GET",target,headers={"User-Agent":"ResearchPlanner/1.0","Accept-Encoding":"identity"})
                resp=conn.getresponse()
                if resp.status!=200:
                    raise InputError(f"HTTP {resp.status}. Use a direct public link or paste the text.")
                typ=resp.headers.get_content_type()
                if typ not in ("text/html","text/plain","text/markdown","application/xhtml+xml","application/json",
                                "application/xml","text/xml","application/rss+xml","application/atom+xml"):
                    raise InputError("Use a public text or HTML page. Import PDFs as local files.")
                buf=bytearray()
                while len(buf)<=MAX_BYTES and time.monotonic()-t<45:
                    part=resp.read1(65536)
                    if not part:
                        break
                    buf.extend(part)
                else:
                    raise InputError("Page is too large or took too long.")
                return extract(bytes(buf),"html" if "html" in typ else "txt")
        finally:
            conn.close()
    except InputError:
        raise
    except Exception:
        raise InputError("Could not fetch this page. Check the connection or paste source text.") from None
