"""Centrifuge v1 read subscription, as used by the official SDS web client."""
import sys,json,re,time,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent/"vendor_packages/websocket-client-1.8.0"))
import websocket
from sds_price_client import SdsError,redact
def part_key(pnid):
    alphabet="0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
    digest=hashlib.md5(pnid.encode("utf-8")).hexdigest()
    def base62(n):
        if n==0:return "0"
        out=""
        while n:out=alphabet[n%62]+out;n//=62
        return out
    return "".join(base62(int(digest[i:i+8],16)) for i in range(0,32,8))+"::0"
def frames(ws):
    raw=ws.recv()
    if not raw:raise SdsError("SDS push connection closed")
    result=json.loads(raw)
    return result if isinstance(result,list) else [result]
def send(ws,uid,method,params):
    ws.send(json.dumps([{"uid":str(uid),"method":method,"params":params}]))
def read_prices(client,pnids):
    expected={part_key(p) for p in pnids}
    auth=next((c.value for c in client.jar if c.name=="afsds_p"),None)
    m=re.fullmatch(r"(\d+)\.(\d+)\.([A-Za-z0-9]+)\.([A-Za-z0-9]+)",auth or "")
    if not m:raise SdsError("No expected push cookie; cookie names: "+", ".join(c.name for c in client.jar))
    user,stamp,sid,token=m.groups()
    cookie="; ".join(c.name+"="+c.value for c in client.jar)
    ws=websocket.create_connection("wss://sds.compel.ru/wsep/connection/websocket",
        timeout=15,origin="https://sds.compel.ru",cookie=cookie)
    try:
        send(ws,1,"connect",{"user":user,"timestamp":stamp,"token":token,"info":""})
        ccid=None
        for msg in frames(ws):
            if msg.get("method")=="connect" and not msg.get("error"):
                ccid=msg.get("body",{}).get("client")
        if not ccid:raise SdsError("SDS push authentication not confirmed")
        client.ccid=ccid
        version=client.api.rstrip("/").rsplit("/",1)[1]
        channels=[f"sds:user-{version}#{user}",f"client&{ccid}"]
        for i,ch in enumerate(channels,2):
            send(ws,i,"subscribe",{"channel":ch})
        subscribed=set()
        while len(subscribed)<len(channels):
            for msg in frames(ws):
                if msg.get("method")=="subscribe":
                    if msg.get("error"):raise SdsError("SDS rejected the read subscription")
                    subscribed.add(msg["body"]["channel"])
        client.rpc("Settings/Load",{})
        immediate=client.rpc("Offers/Load",{"items":[{"pnid":p,"inn":0} for p in pnids]})
        data={k:v for k,v in (immediate.get("offers") or {}).items() if k in expected}
        end=time.monotonic()+45
        while set(data)!=expected and time.monotonic()<end:
            ws.settimeout(min(5,max(0.1,end-time.monotonic())))
            try:batch=frames(ws)
            except websocket.WebSocketTimeoutException:continue
            for msg in batch:
                if msg.get("method")=="message":
                    event=msg.get("body",{}).get("data",{})
                    if event.get("stocks"):data.update({k:v for k,v in event["stocks"].items() if k in expected})
        if set(data)!=expected:raise SdsError("SDS did not return every requested part before timeout")
        return redact(data)
    finally:
        ws.close();client.ccid=None
