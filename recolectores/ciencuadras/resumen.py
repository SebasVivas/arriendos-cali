import sys, json
sys.path.insert(0, __import__('os').path.dirname(__import__('os').path.abspath(__file__)))
from state import load_state
for p in sys.argv[1:]:
    d = load_state(p)
    for k, v in d.items():
        if k.startswith('results-'):
            dd = v['data']
            print(p, k, 'total', dd.get('total'), 'pages', dd.get('totalPages'), 'n', len(dd.get('results') or []), 'hl', len(dd.get('highlights') or []))
            print(' filter', json.dumps(v.get('filter'), ensure_ascii=False))
            print(' used', json.dumps(v.get('usedFilters'), ensure_ascii=False))
            for r in (dd.get('results') or [])[:20]:
                print('  ', r['id'], r['realEstateType'], r['rentPrice'], r['rooms'], r['city'], r['createdAt'], r['url'])
