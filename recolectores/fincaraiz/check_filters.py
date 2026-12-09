"""Imprime los filtros que el sitio interpretó y el paginador de una página de listado."""
import json
import re
import sys
from pathlib import Path

for p in sys.argv[1:]:
    html = Path(p).read_text(encoding="utf-8", errors="replace")
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        print(p, "SIN __NEXT_DATA__", len(html))
        continue
    data = json.loads(m.group(1))
    pp = data["props"]["pageProps"]
    f = pp.get("params", {}).get("filters", {})
    f2 = {k: v for k, v in f.items() if k not in ("locations", "currencyID", "m2Currency", "country_id")}
    sf = (pp.get("fetchResult") or {}).get("searchFast") or {}
    items = sf.get("data") or []
    pr = [(i.get("price") or {}).get("amount") for i in items]
    bd = [i.get("bedrooms") for i in items]
    print(Path(p).name, "| status", pp.get("statusCode"), "| filtros:", json.dumps(f2, ensure_ascii=False))
    print("   paginator:", json.dumps(sf.get("paginatorInfo")), "| precios:", pr[:8], "| hab:", bd[:8])
