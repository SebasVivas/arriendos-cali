import json
import re
import sys
from pathlib import Path

html = Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace")
m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
data = json.loads(m.group(1))
pp = data["props"]["pageProps"]
sf = pp["fetchResult"]["searchFast"]
print("searchFast keys:", list(sf.keys()))
for k, v in sf.items():
    if k != "data":
        print(k, json.dumps(v, ensure_ascii=False)[:2000])
items = sf["data"]
print("n items:", len(items))
print("item keys:", list(items[0].keys()))
it = dict(items[0])
print(json.dumps(it, ensure_ascii=False, indent=1)[:12000])
print("=== property keys ===")
print(list(pp["fetchResult"]["property"].keys()))
print("=== ROOT_QUERY ===")
print(json.dumps(pp["apolloState"]["ROOT_QUERY"], ensure_ascii=False)[:3000])
print("=== Filter:price ===")
print(json.dumps(pp["apolloState"]["Filter:price"], ensure_ascii=False)[:2000])
print(json.dumps(pp["apolloState"]["Filter:bedrooms"], ensure_ascii=False)[:2000])
print(json.dumps(pp["apolloState"]["Filter:publicationDate"], ensure_ascii=False)[:2000])
print(json.dumps(pp["apolloState"]["Filter:order"], ensure_ascii=False)[:2000])
