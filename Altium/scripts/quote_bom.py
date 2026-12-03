"""Price a saved engineering BOM via SDS. Read-only; no orders or SDS list writes."""
from __future__ import annotations
import argparse,csv,getpass,json,re,sys,urllib.request
from pathlib import Path
from decimal import Decimal,ROUND_HALF_UP
from datetime import datetime,timezone
from collections import OrderedDict
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE/"_sds"))
from sds_price_client import SdsPriceClient,SdsError,redact
from sds_push import part_key
from sds_currency import site_rub
VERIFIED_VERSION="20.1.204"

def integer(value,name):
    if isinstance(value,bool) or not str(value).isdigit() or int(value)<1:
        raise ValueError(name+" must be a positive integer")
    return int(value)

def load_bom(path,boards):
    boards=integer(boards,"boards");parts=OrderedDict();seen=set();unresolved=[]
    with Path(path).open(encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f)
        if not {"Designators","MPN","ManufacturerCode","QuantityPerBoard"}<=set(reader.fieldnames or []):
            raise ValueError("CSV requires Designators,MPN,ManufacturerCode,QuantityPerBoard")
        for line,row in enumerate(reader,2):
            if not any((v or "").strip() for v in row.values()):continue
            qty=integer(row["QuantityPerBoard"],"QuantityPerBoard at line "+str(line))
            refs=[s for s in re.split(r"[;\s,]+",row["Designators"].strip()) if s]
            for ref in refs:
                if ref in seen:raise ValueError("Repeated designator at line "+str(line)+"; resolve multipart before quoting")
                seen.add(ref)
            mpn=row["MPN"].strip();brand=row["ManufacturerCode"].strip()
            if not mpn or not brand:
                unresolved.append({"line":line,"designators":refs,"quantity_per_board":qty,"reason":"Missing exact MPN or SDS manufacturer code"});continue
            if any(c in mpn+brand for c in "\r\n") or "(" in brand or ")" in brand:
                raise ValueError("Invalid exact manufacturer code at line "+str(line))
            pnid=mpn+" ("+brand+")"
            part=parts.setdefault(pnid,{"MPN":mpn,"ManufacturerCode":brand,"PNID":pnid,"QuantityPerBoard":0,"Designators":[]})
            part["QuantityPerBoard"]+=qty;part["Designators"].extend(refs)
    for part in parts.values():part["RequiredQty"]=part["QuantityPerBoard"]*boards
    return list(parts.values()),unresolved

def tiers_for(part,group,rate,at):
    rows=[];feasible=[]
    for index,stock in enumerate(group.get("stocks",[]),1):
        multiple=max(1,int(stock.get("m",1)))
        for tier in stock.get("p",[]):
            rub,_=site_rub(tier["p"],group["c"],rate)
            buy=max(part["RequiredQty"],int(stock["l"]),int(tier["l"]))
            buy=((buy+multiple-1)//multiple)*multiple
            fits=buy<=min(int(stock["h"]),int(tier["h"]),int(stock["n"]))
            row={"MPN":part["MPN"],"ManufacturerCode":part["ManufacturerCode"],"PNID":part["PNID"],"OfferIndex":index,
                 "Currency":group["c"],"OriginalUnitPrice":str(tier["p"]),"ApproxUnitRUB":str(rub),
                 "Stock":int(stock["n"]),"OfferMinQty":int(stock["l"]),"OfferMaxQty":int(stock["h"]),"OrderMultiple":multiple,
                 "TierMinQty":int(tier["l"]),"TierMaxQty":int(tier["h"]),"RequiredQty":part["RequiredQty"],
                 "BuyQty":buy if fits else "","ApproxTotalRUB":str((rub*buy).quantize(Decimal("0.01"),rounding=ROUND_HALF_UP)) if fits else "",
                 "CoversRequirement":fits,"LeadWorkDays":int(stock["d"]),"Warnings":json.dumps(stock.get("w") or {},ensure_ascii=False,separators=(",",":")),
                 "Packaging":stock.get("pt",""),"FetchedAt":at}
            rows.append(row)
            if fits:feasible.append(row)
    best=min(feasible,key=lambda x:(Decimal(x["ApproxTotalRUB"]),x["LeadWorkDays"],x["BuyQty"])) if feasible else None
    return rows,best

def csv_cell(value):
    if isinstance(value,str) and value.startswith(("=","+","-","@","\t","\r")):return "'"+value
    return value

def write_csv(path,rows,fieldnames):
    with Path(path).open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=fieldnames);writer.writeheader()
        for row in rows:writer.writerow({k:csv_cell(row.get(k,"")) for k in fieldnames})

def credentials(args):
    path=Path(args.credentials) if args.credentials else HERE.parent/"private/compel_credentials.local.json"
    if path.exists() and not args.prompt:
        data=json.loads(path.read_text(encoding="utf-8-sig"))
        return str(data["email"]),str(data["password"])
    if args.login_dialog:
        import tkinter as tk
        from tkinter import simpledialog
        root=tk.Tk();root.withdraw()
        try:
            email=simpledialog.askstring("SDS Compel","Email",parent=root)
            password=simpledialog.askstring("SDS Compel","Пароль",show="●",parent=root)
            if not email or not password:raise SdsError("Login cancelled")
            return email,password
        finally:root.destroy()
    return input("Compel email: "),getpass.getpass("Compel password (hidden): ")

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--bom",required=True);ap.add_argument("--boards",type=int,default=1);ap.add_argument("--out",required=True)
    ap.add_argument("--credentials",help="Path to a private JSON file, never password text")
    ap.add_argument("--prompt",action="store_true",help="Ignore the bundled private credential file")
    ap.add_argument("--login-dialog",action="store_true");ap.add_argument("--offline-snapshot");ap.add_argument("--usd-rate")
    args=ap.parse_args();parts,unresolved=load_bom(args.bom,args.boards)
    if not parts:raise ValueError("No exact MPN/manufacturer rows to quote")
    output=Path(args.out);output.mkdir(parents=True,exist_ok=True)
    for name in ("offers_snapshot.json","all_price_tiers.csv","bom_valuation.csv","quote_status.json"):
        if (output/name).exists():raise ValueError("Output already exists; use a new revision folder")
    client=SdsPriceClient();groups={};email=password=""
    try:
        if args.offline_snapshot:
            if not args.usd_rate:raise ValueError("Offline snapshot requires an explicit --usd-rate")
            snapshot=json.loads(Path(args.offline_snapshot).read_text(encoding="utf-8-sig"))
            groups=snapshot["offers"];at=snapshot["fetched_at"];rate=Decimal(args.usd_rate);source="offline snapshot"
        else:
            client.initialize()
            if not client.api.rstrip("/").endswith("/"+VERIFIED_VERSION):raise SdsError("SDS web protocol changed; verify the new client before using this adapter")
            with client.opener.open("https://sds.compel.ru/infosheet/AD/AD811ARZ-16",timeout=25) as response:html=response.read().decode("utf-8")
            match=re.search(r'data-usd="([0-9.]+)"',html)
            if not match:raise SdsError("Cannot verify SDS USD rate")
            rate=Decimal(match.group(1));email,password=credentials(args);client.login(email,password);email=password=""
            for start in range(0,len(parts),10):groups.update(client.offers([p["PNID"] for p in parts[start:start+10]]))
            at=datetime.now(timezone.utc).isoformat();source="authenticated SDS HTTP + WebSocket"
        if not rate.is_finite() or rate<=0:raise ValueError("Invalid USD rate")
        all_rows=[];valuation=[]
        for part in parts:
            key=part_key(part["PNID"])
            if key not in groups:raise SdsError("A requested exact part is missing from the price snapshot")
            rows,best=tiers_for(part,groups[key],rate,at);all_rows.extend(rows)
            row={"Designators":" ".join(part["Designators"]),"MPN":part["MPN"],"ManufacturerCode":part["ManufacturerCode"],
                 "QuantityPerBoard":part["QuantityPerBoard"],"Boards":args.boards,"RequiredQty":part["RequiredQty"],"Status":"PRICED" if best else "NO_COVERING_OFFER"}
            for name in ("BuyQty","ApproxUnitRUB","ApproxTotalRUB","OrderMultiple","LeadWorkDays","Warnings","OfferIndex"):
                row[name]=best[name] if best else ""
            row["FetchedAt"]=at;valuation.append(row)
        selected={part_key(p["PNID"]):groups[part_key(p["PNID"])] for p in parts}
        safe={"source":source,"fetched_at":at,"usd_rate":str(rate),"requested_parts":[p["PNID"] for p in parts],"offers":redact(selected)}
        (output/"offers_snapshot.json").write_text(json.dumps(safe,ensure_ascii=False,indent=2),encoding="utf-8")
        write_csv(output/"all_price_tiers.csv",all_rows,list(all_rows[0]) if all_rows else ["MPN","ManufacturerCode","FetchedAt"])
        write_csv(output/"bom_valuation.csv",valuation,list(valuation[0]))
        status={"source":source,"parts":len(parts),"price_tiers":len(all_rows),"unresolved":unresolved,"fetched_at":at,"usd_rate":str(rate),
                "approx_total_rub":str(sum((Decimal(r["ApproxTotalRUB"]) for r in valuation if r["ApproxTotalRUB"]),Decimal("0"))),
                "unpriced_parts":sum(r["Status"]!="PRICED" for r in valuation),"sds_lists_changed":False,"orders_created":False}
        (output/"quote_status.json").write_text(json.dumps(status,ensure_ascii=False,indent=2),encoding="utf-8")
        print(json.dumps({k:v for k,v in status.items() if k!="unresolved"},ensure_ascii=True))
    finally:client.close();email=password=""
if __name__=="__main__":
    try:main()
    except (SdsError,ValueError) as error:print("Quote failed: "+str(error),file=sys.stderr);sys.exit(1)
    except Exception:print("Quote failed: input, network or protocol error. Credentials were not logged.",file=sys.stderr);sys.exit(1)
