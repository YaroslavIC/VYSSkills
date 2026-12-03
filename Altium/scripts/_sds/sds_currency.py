"""Normalize verified SDS price responses without merging separate offers."""
from pathlib import Path
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, timezone
import csv,json,re,urllib.request,math
from sds_push import part_key
def round2(v):return v.quantize(Decimal("0.01"),rounding=ROUND_HALF_UP)
def site_rub(price,currency,usd_rate):
    t=float(price)
    def js_round(v):
        base=math.floor(v)
        return base+int(v-base>=0.5)
    if currency=="USD":
        # Same two-stage DISPLAY arithmetic as SDS web client20.1.204.
        # The factor is copied from its display calculation, not a tax assertion.
        # Binary Number and Math.round semantics matter at half-cent boundaries.
        a=js_round(t*float(usd_rate)/1.18*100)/100
        cents=js_round(1.18*a*100)
    elif currency in ("RUB","RUR"):cents=js_round(100*t)
    else:raise ValueError("Unsupported price currency")
    rub=Decimal(cents)/100
    rub=round2(rub)
    displayed=str(js_round(cents/100)) if rub>=1000 else str(rub)
    return rub,displayed
