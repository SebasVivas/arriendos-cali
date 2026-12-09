import json, sys
def cargar(path):
    raw = json.load(open(path, encoding='utf-8'))
    if isinstance(raw, str):
        raw = json.loads(raw)
    items, totals = [], set()
    for pg in raw:
        j = json.loads(pg['body'])
        d = j['data']
        totals.add(d.get('total'))
        items.extend(d.get('results') or [])
    return items, totals
if __name__ == '__main__':
    items, totals = cargar(sys.argv[1])
    ids = [r['id'] for r in items]
    print('items', len(items), 'unique', len(set(ids)), 'totals', totals)
    from collections import Counter
    print('city', Counter(r.get('city') for r in items))
    print('type', Counter(r.get('realEstateType') for r in items))
    print('offer', Counter(r.get('offerType') for r in items))
    print('rooms', Counter(r.get('rooms') for r in items))
    print('price range', min(r['rentPrice'] for r in items), max(r['rentPrice'] for r in items))
    keys = Counter(k for r in items for k in r)
    print(sorted(keys.items()))
    print(json.dumps(items[0], ensure_ascii=False, indent=1)[:4000])
