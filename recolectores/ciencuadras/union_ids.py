"""Une los resultados de las consultas de busqueda y reporta cobertura.
Uso: python3 -I union_ids.py <raw_dir>          (consultas capturadas en la descarga original)

Tambien arma el listado por HTTP simple (clase Listado), que usa nuevos.py:
la pagina SSR de busqueda no pagina (?page=, ?from= se ignoran: siempre es la primera pagina),
pero cada una trae en su estado 'results-<ruta>':
  - data.results: los primeros 20 avisos completos (orden por relevancia, no por fecha),
  - mapResults: los ids de hasta 150 avisos (todos si el total es <= 150),
  - data.highlights: destacados, que no cuentan en el total.
Con esos ids se sabe que avisos hay; para tener el registro completo de cada aviso que interesa
se parte la busqueda en tajadas con filtros de la URL (precio, habitaciones, parqueaderos,
estrato, banos, tipo) hasta que cada uno aparezca entre los 20 de alguna tajada."""
import json, sys, os
from collections import Counter
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from state import load_state, parse_state, bajar, FallaPortal

BASE = 'https://www.ciencuadras.com'

def paginas(path):
    raw = json.load(open(path, encoding='utf-8'))
    if isinstance(raw, str):
        raw = json.loads(raw)
    for pg in raw:
        q = pg.get('query', 'https://www.ciencuadras.com/arriendo/cali/casa-apartamento/desde-1200000/hasta-2000000')
        yield q, json.loads(pg['body'])['data']

def estado_busqueda(d):
    """(ruta, valor) de la clave 'results-<ruta>' del estado SSR de una busqueda; None si no esta."""
    for k, v in (d or {}).items():
        if k.startswith('results-'):
            return k[len('results-'):], v
    return None

def ssr(path):
    ruta, v = estado_busqueda(load_state(path))
    return BASE + ruta, v['data']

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


# ---------------------------------------------------------------- listado por HTTP simple

TAM_PAGINA = 20      # avisos completos que trae cada pagina SSR
TAM_MAPA = 150       # ids que trae mapResults
MAX_PAGINAS = 400    # freno: si se necesitan mas, algo cambio en el portal
# El filtro de precio del portal va sobre rentPrice = canon + administracion. Un aviso con canon <= 2.000.000
# y administracion aparte puede tener rentPrice > 2.000.000, por eso el listado llega hasta 3.000.000
# (igual que la descarga original) y el canon se filtra despues con canon().
BASES = [
    {'tipo': 'casa-apartamento', 'desde': 1200000, 'hasta': 3000000},
    {'tipo': 'apartaestudio', 'desde': 1200000, 'hasta': 3000000},
]
# valores que se prueban al partir por cada filtro (primero los que se ven en la tajada)
VALORES = {'hab': range(1, 7), 'par': range(0, 4), 'estrato': range(1, 7), 'ban': range(1, 5)}
CAMPO = {'hab': 'rooms', 'par': 'garages', 'estrato': 'stratum', 'ban': 'baths'}
FILTRO = {'hab': 'rooms', 'par': 'garages', 'estrato': 'stratum', 'ban': 'bathrooms'}


def ruta(t):
    """Ruta de busqueda de una tajada, en el mismo orden en que la arma la pagina."""
    partes = ['arriendo', 'cali', t['tipo']]
    hbp = '-'.join(f"{t[k]}{k}" for k in ('hab', 'ban', 'par') if t.get(k) is not None)
    if hbp:
        partes.append(hbp)
    partes += [f"desde-{t['desde']}", f"hasta-{t['hasta']}"]
    if t.get('estrato') is not None:
        partes.append(f"de-estrato-{t['estrato']}")
    return '/' + '/'.join(partes)


def _entero(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def leer_tajada(h, t):
    """Lee la pagina SSR de la tajada t. Lanza FallaPortal si no trae el estado esperado."""
    r = ruta(t)
    e = estado_busqueda(parse_state(h))
    if e is None:
        raise FallaPortal(f'{r}: la pagina no trae el estado de busqueda (results-)')
    clave, v = e
    if clave != r:
        raise FallaPortal(f'{r}: el estado corresponde a otra busqueda ({clave})')
    f = v.get('filter') or {}
    esperado = {'city': 'Cali', 'realEstateType': t['tipo'].split('-'), 'rentalPrice': [t['desde'], t['hasta']]}
    for k in FILTRO:
        if t.get(k) is not None:
            esperado[FILTRO[k]] = [t[k]]
    for k, val in esperado.items():
        if f.get(k) != val:
            raise FallaPortal(f'{r}: el portal no aplico el filtro {k}={val} (aplico {f.get(k)!r})')
    data = v.get('data') or {}
    if 'total' not in data:
        raise FallaPortal(f'{r}: el estado no trae data.total')
    if v.get('devolutions') or (v.get('usedFilters') or {}).get('hasDevolution'):
        # sin resultados el portal "devuelve" otra busqueda mas amplia: para esta tajada son 0
        return {'total': 0, 'registros': [], 'destacados': [], 'ids': set(), 'precios': {}}
    regs = data.get('results') or []
    ids, precios = set(), {}
    for p in v.get('mapResults') or []:
        props = [str(i) for i in p.get('property') or []]
        ids.update(props)
        if len(props) == 1 and isinstance(p.get('label'), (int, float)) and p['label'] >= 10000:
            precios[props[0]] = int(p['label'])   # con un solo aviso en el punto, la etiqueta es su rentPrice
    for x in regs:
        ids.add(x['id'])
        precios[x['id']] = x['rentPrice']
    return {'total': data['total'], 'registros': regs, 'destacados': data.get('highlights') or [],
            'ids': ids, 'precios': precios}


class Listado:
    """Recorre las busquedas SSR. conocidos: ids que no hace falta completar (ya estan en datos)."""

    def __init__(self, dir_trabajo, conocidos=(), log=None):
        self.dir = Path(dir_trabajo)
        self.conocidos = set(conocidos)
        self.log = log or (lambda m: None)
        self.registros = {}     # id -> aviso completo (results)
        self.destacados = {}    # id -> aviso completo (highlights, fuera del total)
        self.una_hab = set()    # ids vistos en tajadas de 1 habitacion: no cumplen, no hace falta su registro
        self.paginas = []       # resumen de cada pagina bajada
        self.sin_registro = set()

    def pagina(self, t):
        if len(self.paginas) >= MAX_PAGINAS:
            raise FallaPortal(f'mas de {MAX_PAGINAS} paginas de listado: el portal cambio o algo no cuadra')
        r = ruta(t)
        body = bajar(BASE + r)
        (self.dir / f"listado_{len(self.paginas) + 1:03d}{r.replace('/', '_')}.html").write_bytes(body)
        p = leer_tajada(body.decode('utf-8', 'replace'), t)
        for x in p['registros']:
            self.registros.setdefault(x['id'], x)
        for x in p['destacados']:
            self.destacados.setdefault(x['id'], x)
        if t.get('hab') == 1:
            self.una_hab |= p['ids']
        self.paginas.append({'ruta': r, 'total': p['total'], 'ids': len(p['ids']), 'registros': len(p['registros']),
                             'destacados': len(p['destacados'])})
        self.log(f'  {r}  total {p["total"]}  ids {len(p["ids"])}  destacados {len(p["destacados"])}')
        return p

    def pendientes(self, ids):
        """Ids sin registro completo que hace falta evaluar (no conocidos, no descartados por 1 hab)."""
        return (ids - self.conocidos - self.registros.keys() - self.destacados.keys()
                - self.una_hab - self.sin_registro)

    def explorar(self, t, probadas=frozenset()):
        """Ids de la tajada t (con sus destacados); la parte hasta tener el registro de cada id pendiente.
        Ojo: que avisos salen como destacados depende de la busqueda, y el destacado de una tajada hija no
        cuenta en el total de esa hija aunque si cuente en el de la madre. Por eso la union de las hijas se
        hace con ids + destacados."""
        p = self.pagina(t)
        ids, total = set(p['ids']), p['total']
        propios = {x['id'] for x in p['destacados']}
        # incompleto: el mapa no alcanzo a listar todos los ids. Se resuelve con la primera particion
        # completa (precio o tipo); despues, si algo no cuadra, ya no se insiste a este nivel.
        estado = {'enumerar': len(ids) < total}
        falta = lambda: bool(self.pendientes(ids)) or (estado['enumerar'] and len(ids) < total)
        if t.get('hab') == 1:
            return ids | propios
        for dim in self._dimensiones(t, total, probadas):
            if not falta():
                break
            hijos_probadas = probadas | ({dim} if dim != 'precio' else set())
            for h in self._partir(t, dim, p, ids):
                if not falta():
                    break
                ids |= self.explorar(h, hijos_probadas)
            if dim in ('precio', 'tipo'):
                estado['enumerar'] = False
            probadas = probadas | {dim}
        resto = self.pendientes(ids)
        if resto:
            self.log(f'  AVISO {ruta(t)}: sin registro completo para {sorted(resto)}')
            self.sin_registro |= resto
        if len(ids) < total:
            self.log(f'  AVISO {ruta(t)}: el portal reporta {total} y se identificaron {len(ids)}')
        return ids | propios

    def _dimensiones(self, t, total, probadas):
        orden = (['precio'] if total > TAM_MAPA else []) + ['hab', 'precio', 'par', 'estrato', 'ban', 'tipo']
        out = []
        for d in orden:
            if d in probadas or d in out:
                continue
            if d == 'precio' and t['desde'] >= t['hasta']:
                continue
            if d == 'tipo' and t['tipo'] != 'casa-apartamento':
                continue
            if d in VALORES and t.get(d) is not None:
                continue
            out.append(d)
        return out

    def _partir(self, t, dim, p, ids):
        """Tajadas hijas de t partiendo por dim (generador: se piden a medida que hacen falta)."""
        if dim == 'tipo':
            for tipo in ('apartamento', 'casa'):
                yield {**t, 'tipo': tipo}
            return
        if dim in VALORES:
            vistos = Counter(_entero(r.get(CAMPO[dim])) for r in p['registros'])
            valores = [v for v, _ in vistos.most_common() if v is not None and v >= min(VALORES[dim])]
            if dim == 'hab':
                valores = [1] + [v for v in valores if v != 1]   # primero 1 hab: descarta sin pedir registros
            valores += [v for v in VALORES[dim] if v not in valores]
            for v in valores:
                yield {**t, dim: v}
            return
        # precio: rangos contiguos que cubren [desde, hasta] con ~objetivo avisos cada uno
        objetivo = TAM_MAPA if p['total'] > TAM_MAPA else TAM_PAGINA
        precios = dict(p['precios'])
        for i in ids:
            if i in self.registros:
                precios.setdefault(i, self.registros[i]['rentPrice'])
        conteo = Counter(v for i, v in precios.items() if i in ids and t['desde'] <= v <= t['hasta'])
        escala = p['total'] / max(1, sum(conteo.values()))
        cortes, acum = [], 0.0
        for v in sorted(conteo):
            e = conteo[v] * escala
            if acum and acum + e > objetivo * 0.9:
                cortes.append(v)
                acum = 0.0
            acum += e
        if not cortes:
            vals = sorted(conteo)
            if len(vals) >= 2:
                cortes = [vals[len(vals) // 2]]
            elif vals:
                cortes = [vals[0], vals[0] + 1]
            else:
                cortes = [(t['desde'] + t['hasta']) // 2 + 1]
        lim = sorted({c for c in cortes if t['desde'] < c <= t['hasta']})
        inicios = [t['desde']] + lim
        rangos = [(a, b - 1) for a, b in zip(inicios, lim)] + [(inicios[-1], t['hasta'])]
        # primero los rangos donde hay pendientes con precio conocido; luego el resto, solo si aun hace falta
        pend = self.pendientes(ids)
        con = [rg for rg in rangos if any(i in precios and rg[0] <= precios[i] <= rg[1] for i in pend)]
        for a, b in con + [rg for rg in rangos if rg not in con]:
            yield {**t, 'desde': a, 'hasta': b}

    def recorrer(self, bases=BASES):
        """Explora las busquedas base. Devuelve [(ruta, total del portal, destacados de la pagina, ids)];
        ids incluye los destacados de todas las tajadas."""
        cobertura = []
        for b in bases:
            ids = self.explorar(dict(b))
            pg = next(pg for pg in self.paginas if pg['ruta'] == ruta(b))
            if pg['total'] == 0:
                raise FallaPortal(f'{ruta(b)}: listado vacio (o el portal devolvio otra busqueda)')
            cobertura.append((ruta(b), pg['total'], pg['destacados'], ids))
        return cobertura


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
