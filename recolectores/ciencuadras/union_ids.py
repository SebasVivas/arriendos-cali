"""Une los resultados de todas las consultas de busqueda capturadas y reporta cobertura.
Uso: python3 -I union_ids.py <raw_dir>"""
import json, sys, os
from collections import Counter
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from state import load_state

def paginas(path):
    raw = json.load(open(path, encoding='utf-8'))
    if isinstance(raw, str):
        raw = json.loads(raw)
    for pg in raw:
        q = pg.get('query', 'https://www.ciencuadras.com/arriendo/cali/casa-apartamento/desde-1200000/hasta-2000000')
        yield q, json.loads(pg['body'])['data']

def ssr(path):
    d = load_state(path)
    for k, v in d.items():
        if k.startswith('results-'):
            return 'https://www.ciencuadras.com' + k[len('results-'):], v['data']

def canon(r):
    """rentPrice de la busqueda = canon + administracion cuando el aviso trae admin."""
    return r['rentPrice'] - (r.get('adminValue') or 0)

def todos(raw_dir):
    fuentes = []
    for f in ('busqueda_paginas.json', 'busqueda_paginas_por_hab.json', 'busqueda_paginas_2a3M.json'):
        fuentes.extend(paginas(os.path.join(raw_dir, f)))
    for f in ('f_casa-apto_3hab.html', 'f_casa-apto_4hab.html', 'f_casa-apto_5hab.html', 'f_apartaestudio.html', 'f_casa-apto_sinhab.html', 'f_casa-apto_2hab.html', 'f_casa.html', 'g_casa-apartamento_2a3M.html', 'g_apartaestudio_2a3M.html'):
        fuentes.append(ssr(os.path.join(raw_dir, f)))
    porq = {}
    items = {}
    for q, d in fuentes:
        e = porq.setdefault(q, {'total': d['total'], 'ids': set()})
        for r in d.get('results') or []:
            e['ids'].add(r['id'])
            items.setdefault(r['id'], r)
    return porq, items

if __name__ == '__main__':
    porq, items = todos(sys.argv[1])
    for q, e in porq.items():
        print(f"{q.split('/cali/')[1]:55s} total={e['total']:4d} unicos={len(e['ids'])}")
    print('items unicos totales', len(items))
    print('tipos', Counter(r['realEstateType'] for r in items.values()))
    ok = [r for r in items.values() if r['city'] == 'Cali' and int(r['rooms'] or 0) >= 2 and 1200000 <= canon(r) <= 2000000]
    print('cumplen (rooms>=2, precio, Cali):', len(ok), Counter(r['realEstateType'] for r in ok))
    general = porq['https://www.ciencuadras.com/arriendo/cali/casa-apartamento/desde-1200000/hasta-2000000']['ids']
    extra = [r for r in ok if r['id'] not in general]
    print('cumplen y no estaban en la consulta general:', [(r['id'], r['realEstateType'], r['rooms']) for r in extra])
