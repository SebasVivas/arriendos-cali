"""Diagnóstico de las páginas descargadas: unicidad, ciudades, tipos, precio vs admin."""
import collections
import json
import re
import sys
from pathlib import Path


def items_de(carpeta):
    out = []
    ordenes = collections.Counter()
    for p in sorted(Path(carpeta).glob("pagina_*.html")):
        html = p.read_text(encoding="utf-8", errors="replace")
        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
        d = json.loads(m.group(1))
        pp = d["props"]["pageProps"]
        ordenes[json.dumps(pp["params"]["filters"].get("order"), ensure_ascii=False)] += 1
        for it in pp["fetchResult"]["searchFast"]["data"]:
            it["_pagina"] = p.name
            out.append(it)
    return out, ordenes


items, ordenes = items_de(sys.argv[1])
print("orden por página:", dict(ordenes))
ids = [i["id"] for i in items]
print("items:", len(items), "únicos:", len(set(ids)))
dups = [k for k, v in collections.Counter(ids).items() if v > 1]
print("duplicados:", len(dups), dups[:10])
c = collections.Counter()
for i in items:
    city = [x["name"] for x in (i["locations"].get("city") or [])]
    c[tuple(city)] += 1
print("ciudades:", c.most_common(15))
print("operation:", collections.Counter((i["operation_type"] or {}).get("name") for i in items))
print("property_type:", collections.Counter((i["property_type"] or {}).get("name") for i in items))
print("currency:", collections.Counter(((i["price"] or {}).get("currency") or {}).get("name") for i in items))
print("hidePrice:", collections.Counter((i["price"] or {}).get("hidePrice") for i in items))
print("include_administration:", collections.Counter(i.get("include_administration") for i in items))
print("grouped_ids no nulos:", sum(1 for i in items if i.get("grouped_ids")))
print("isProject:", collections.Counter(i.get("isProject") for i in items))
print("bedrooms:", collections.Counter(i.get("bedrooms") for i in items).most_common(12))
print("rooms vs bedrooms ejemplo:", [(i.get("rooms"), i.get("bedrooms")) for i in items[:15]])
print("temporal_price no nulos:", sum(1 for i in items if i.get("temporal_price")))
print("seasons no nulos:", sum(1 for i in items if i.get("seasons")))
print("created_at nulos:", sum(1 for i in items if not i.get("created_at")))
# relación precio / admin
rel = collections.Counter()
ej = []
for i in items:
    pr = i["price"] or {}
    a, ai = pr.get("amount"), pr.get("admin_included")
    ce = (i.get("commonExpenses") or {}).get("amount")
    if a is None:
        rel["sin amount"] += 1
    elif ai == a:
        rel[f"ai==a, ce={'0' if not ce else '>0'}"] += 1
    elif ai is not None and ce is not None and ai == a + ce:
        rel["ai==a+ce"] += 1
    else:
        rel["otro"] += 1
        if len(ej) < 8:
            ej.append((i["id"], a, ai, ce, i.get("include_administration")))
print("precio/admin:", rel, ej)
# include_administration con ejemplos
for val in set(i.get("include_administration") for i in items):
    ex = [(i["id"], i["price"].get("amount"), i["price"].get("admin_included"), (i.get("commonExpenses") or {}).get("amount")) for i in items if i.get("include_administration") == val][:4]
    print("include_administration", val, ex)
# filtro candidato
cand = [i for i in items if (i.get("bedrooms") or 0) >= 2 and 1200000 <= (i["price"].get("amount") or 0) <= 2000000]
print("candidatos (bedrooms>=2, 1.2M<=amount<=2M):", len(cand))
cand2 = [i for i in items if (i.get("bedrooms") or 0) >= 2 and 1200000 <= (i["price"].get("admin_included") or 0) <= 2000000]
print("candidatos usando admin_included:", len(cand2))
print("bedrooms null/0 con precio en rango:", sum(1 for i in items if not i.get("bedrooms") and 1200000 <= (i["price"].get("amount") or 0) <= 2000000))
print("ciudades candidatos:", collections.Counter(tuple(x["name"] for x in (i["locations"].get("city") or [])) for i in cand))
print("zonas candidatos:", collections.Counter(tuple(x["name"] for x in (i["locations"].get("zone") or [])) for i in cand))
print("owner types:", collections.Counter(((i.get("owner") or {}).get("type"), (i.get("owner") or {}).get("particular")) for i in cand))
print("fechas created min/max:", min(i["created_at"] for i in cand if i.get("created_at")), max(i["created_at"] for i in cand if i.get("created_at")))
print("dominios imagen:", collections.Counter(re.sub(r"^(https?://[^/]+/[^/]+/[^/]+/).*", r"\1", im["image"]) for i in cand for im in (i.get("images") or [])).most_common(5))
print("sin imágenes:", sum(1 for i in cand if not i.get("images")))
