"""Compara el objeto de un aviso en el listado con el del detalle: qué campos difieren."""
import json
import re
import sys
from pathlib import Path


def nd(p):
    html = Path(p).read_text(encoding="utf-8", errors="replace")
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    return json.loads(m.group(1)), html


lista, _ = nd(sys.argv[1])
det, dhtml = nd(sys.argv[2])
pid = int(sys.argv[3])
items = lista["props"]["pageProps"]["fetchResult"]["searchFast"]["data"]
li = next(i for i in items if i["id"] == pid)
dd = det["props"]["pageProps"]["data"]
for k in sorted(set(li) | set(dd)):
    a, b = li.get(k), dd.get(k)
    if a != b:
        sa = json.dumps(a, ensure_ascii=False)[:300]
        sb = json.dumps(b, ensure_ascii=False)[:300]
        print(f"DIFF {k}:\n   lista={sa}\n   det  ={sb}")
print("technicalSheet detalle:", json.dumps(det["props"]["pageProps"]["technicalSheet"], ensure_ascii=False)[:1500])
print("tel en html?", re.findall(r'(?:\+57|\b3\d{2})[\s-]?\d{3}[\s-]?\d{4}', dhtml)[:5])
