"""Read-only SDS price client. Password and cookies exist only in process memory."""
from __future__ import annotations
import argparse, http.cookiejar, json, os, queue, re, sqlite3, threading
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import urllib.error, urllib.parse, urllib.request

SITE="https://sds.compel.ru"
ALLOWED={"Auth/Login","SSO/Settings","Settings/Load","Offers/Load"}
class SdsError(Exception): pass
class SdsHttpError(SdsError):
    def __init__(self,status):
        self.status=status
        super().__init__(f"SDS HTTP {status}")  # never expose login response bodies

def discover_api(html: str) -> str:
    m=re.search(r"sds-main\.js\?v=([0-9]+(?:\.[0-9]+)+)",html)
    if not m: raise SdsError("Cannot detect the current SDS client version")
    return SITE+"/api/"+m.group(1)+"/"

def redact(value):
    if isinstance(value,dict):
        return {k:redact(v) for k,v in value.items()
                if not any(s in str(k).lower() for s in
                    ["password","cookie","token","email","session","authorization"])}
    if isinstance(value,list):return [redact(v) for v in value]
    return value

class SameOriginRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        u=urllib.parse.urlsplit(newurl)
        if u.scheme!="https" or u.netloc!="sds.compel.ru":
            raise SdsError("SDS requires a separate browser/SSO sign-in")
        return super().redirect_request(req,fp,code,msg,headers,newurl)

class SdsPriceClient:
    def __init__(self,opener=None):
        self.jar=http.cookiejar.CookieJar()
        self.opener=opener or urllib.request.build_opener(
            SameOriginRedirect(),urllib.request.HTTPCookieProcessor(self.jar))
        self.api=None
        self.ccid=None
    def initialize(self):
        r=self.opener.open(SITE+"/infosheet/AD/AD811ARZ-16",timeout=25)
        with r:self.api=discover_api(r.read().decode("utf-8"))
        return self.rpc("SSO/Settings",{})
    def rpc(self,action,body):
        if action not in ALLOWED:raise SdsError("Non-read operation is disabled")
        if self.api is None:raise SdsError("Initialize the client first")
        req=urllib.request.Request(self.api+action,
            data=json.dumps(body,ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type":"application/json","Accept":"application/json",
                     "Origin":SITE,"Referer":SITE+"/","X-CCID":self.ccid or "null"})
        try:
            with self.opener.open(req,timeout=60) as r:
                if r.status!=200:raise SdsHttpError(r.status)
                if "application/json" not in r.headers.get("Content-Type",""):
                    raise SdsError("Unexpected SDS response; browser sign-in may be required")
                result=json.load(r)
        except urllib.error.HTTPError as e:
            e.close()
            raise SdsHttpError(e.code) from None
        except urllib.error.URLError:
            raise SdsError("Cannot connect to SDS") from None
        if not isinstance(result,dict):raise SdsError("Unexpected SDS JSON structure")
        return result
    def login(self,username,password):
        if not username.strip() or not password:raise SdsError("Enter both email and password")
        result=self.rpc("Auth/Login",{"l":username.strip(),"p":password})
        if result.get("error"):raise SdsError("SDS did not accept this sign-in")
        # A successful response alone is not treated as a verified price session.
    def offers(self,pnids):
        if not pnids or len(pnids)>10:raise SdsError("Use 1 to 10 exact part numbers")
        from sds_push import part_key,read_prices
        result=self.rpc("Offers/Load",{"items":[{"pnid":p,"inn":0} for p in pnids]})
        expected={part_key(p) for p in pnids}
        offers={k:v for k,v in (result.get("offers") or {}).items() if k in expected}
        if set(offers)!=expected:return read_prices(self,pnids)
        return redact(offers)
    def close(self):self.jar.clear()
