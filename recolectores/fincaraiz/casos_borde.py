"""Revisa casos borde entre los candidatos: ciudad ambigua, sin habitaciones, temporada, ubicación sur extremo."""
import collections
import json
import re
import sys
from pathlib import Path

items = []
for p in sorted(Path(sys.argv[1]).glob("pagina_*.html")):
    html = p.read_text(encoding="utf-8", errors="replace")
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    items += json.loads(m.group(1))["props"]["pageProps"]["fetchResult"]["searchFast"]["data"]

def en_rango(i):
    a = (i["price"] or {}).get("amount") or 0
    return 1200000 <= a <= 2000000

cand = [i for i in items if (i.get("bedrooms") or 0) >= 2 and en_rango(i)]

def loc(i):
    L = i["locations"]
    return {
        "main": (L.get("location_main") or {}).get("name"),
        "main_type": (L.get("location_main") or {}).get("location_type"),
        "city": [x["name"] for x in L.get("city") or []],
        "nb": [x["name"] for x in L.get("neighbourhood") or []],
        "zone": [x["name"] for x in L.get("zone") or []],
        "commune": [x["name"] for x in L.get("commune") or []],
    }

print("== ciudad ambigua ==")
for i in cand:
    if len(i["locations"].get("city") or []) > 1:
        print(i["id"], i["title"], loc(i), i["latitude"], i["longitude"], "|", i["address"], "|", i["description"][:200].replace("\n", " "))
print("== precio en rango, bedrooms 0/null ==")
for i in items:
    if en_rango(i) and not i.get("bedrooms"):
        print(i["id"], i["title"], "bed", i.get("bedrooms"), "rooms", i.get("rooms"), i["property_type"], "|", i["description"][:300].replace("\n", " "))
print("== temporada/días ==")
pat = re.compile(r"por d[ií]as|por noche|temporada|vacacional|airbnb|turist|amoblad|amueblad", re.I)
for i in cand:
    mm = pat.findall(i["title"] + " " + i["description"])
    if mm:
        print(i["id"], i["price"]["amount"], set(x.lower() for x in mm), "|", i["title"], "|", i["description"][:220].replace("\n", " "))
print("== lat < 3.345 (posible Jamundí) ==")
for i in cand:
    if i["latitude"] and i["latitude"] < 3.345:
        print(i["id"], i["latitude"], i["longitude"], loc(i)["main"], loc(i)["nb"], loc(i)["zone"], "|", i["title"])
print("== lat/lon fuera de caja Cali (3.33-3.51, -76.60 a -76.45) ==")
for i in cand:
    la, lo = i["latitude"], i["longitude"]
    if not la or not lo or not (3.33 <= la <= 3.51 and -76.60 <= lo <= -76.45):
        print(i["id"], la, lo, loc(i)["main"], loc(i)["city"], "|", i["title"])
print("== location_main types ==", collections.Counter(loc(i)["main_type"] for i in cand))
print("== mencion jamundi/yumbo/palmira/candelaria en texto ==")
pat2 = re.compile(r"jamund|yumbo|palmira|candelaria|alfaguara|bochalema|dapa", re.I)
for i in cand:
    mm = pat2.findall(i["title"] + " " + i["description"] + " " + (i["address"] or ""))
    if mm:
        print(i["id"], set(x.lower() for x in mm), loc(i)["main"], i["latitude"], i["longitude"], "|", i["title"], "|", i["description"][:160].replace("\n", " "))
print("== fechas formato ==", collections.Counter(len(i["created_at"] or "") for i in cand), collections.Counter(len(i["updated_at"] or "") for i in cand))
print("== garage / bathrooms / stratum ceros ==")
print("garage", collections.Counter(i.get("garage") for i in cand))
print("bath", collections.Counter(i.get("bathrooms") for i in cand))
print("stratum", collections.Counter(i.get("stratum") for i in cand))
for f in ("garage", "bathrooms", "stratum"):
    ts = collections.Counter()
    for i in cand:
        if not i.get(f):
            v = next((t["value"] for t in i["technicalSheet"] if t["field"] == f), "NO-ESTA")
            ts[v] += 1
    print(f, "cuando 0/null -> technicalSheet:", ts)
print("m2:", sum(1 for i in cand if not i.get("m2apto")), "sin m2apto;", sum(1 for i in cand if not (i.get("m2apto") or i.get("m2Built") or i.get("m2"))), "sin ningún m2")
print("whatsapp_phone no nulo:", sum(1 for i in cand if (i.get("owner") or {}).get("whatsapp_phone")))
print("owner particular ejemplos:", [((i.get("owner") or {}).get("name"), (i.get("owner") or {}).get("type")) for i in cand if (i.get("owner") or {}).get("particular")][:6])
print("owner None:", sum(1 for i in cand if not i.get("owner")))
print("seller no nulo:", sum(1 for i in cand if i.get("seller")))
print("include_admin x ce:", collections.Counter((i.get("include_administration"), bool((i.get("commonExpenses") or {}).get("amount"))) for i in cand))
print("showAddress:", collections.Counter(i.get("showAddress") for i in cand))
