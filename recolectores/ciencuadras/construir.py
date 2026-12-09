"""Construye data/ciencuadras.json en el esquema comun a partir de lo descargado en raw/ciencuadras.
Uso: python3 -I construir.py <raw_dir> <salida_json>"""
import sys, re, json, base64, html
from pathlib import Path
from collections import Counter
sys.path.insert(0, str(Path(__file__).resolve().parent))
from descargar_detalles import candidatos

BASE = 'https://www.ciencuadras.com'
S3 = 'https://ciencuadras-prod-images-cc.s3.amazonaws.com/'
EXCLUIR = re.compile(r'por\s+d[ií]as|por\s+noches?|temporada|vacacional|airbnb|estad[ií]as?\s+cortas?|corta\s+estad', re.I)

def detail_state(path):
    h = path.read_text(encoding='utf-8')
    m = re.search(r'<script id="detail-state" type="application/json">(.*?)</script>', h, re.S)
    if not m:
        return None
    s = m.group(1).replace('&q;', '"').replace('&a;', '&').replace('&s;', "'").replace('&l;', '<').replace('&g;', '>')
    d = json.loads(s)
    for k, v in d.items():
        if k.startswith('detail-property-'):
            return v
    return None

def foto_original(u):
    """La URL S3 directa responde 403; el CDN images.ciencuadras.com sin 'edits' sirve el original."""
    if u and u.startswith(S3):
        key = u[len(S3):]
        payload = json.dumps({'bucket': 'ciencuadras-prod-images-cc', 'key': key}, separators=(',', ':'))
        return 'https://images.ciencuadras.com/' + base64.b64encode(payload.encode()).decode()
    return u

def entero(v):
    if v is None or v == '':
        return None
    try:
        f = float(str(v).replace(',', '.'))
    except ValueError:
        return None
    return int(round(f))

def num_area(v):
    if v in (None, ''):
        return None
    try:
        f = float(v)
    except ValueError:
        return None
    if f <= 0:
        return None
    return int(f) if f == int(f) else round(f, 1)

ADM = r'(?:admin\w*|adm[oó]n|adm\.)'
RE_ADMIN_INC = re.compile(r'(incluye|incluida|incluido|incluyendo|\binc\.?)\s+(la\s+|el\s+valor\s+de\s+(la\s+)?)?(cuota\s+de\s+)?' + ADM + r'|' + ADM + r'\.?\s*(ya\s+)?(est[aá]\s+)?inclu[ií]d|canon\s+incluye|' + ADM + r'\.?\s+ya\s+incluid', re.I)
RE_ADMIN_NOINC = re.compile(r'(no\s+incluye|sin\s+incluir)\s+(la\s+)?' + ADM + r'|(m[aá]s|\+)\s*(la\s+)?(cuota\s+de\s+)?' + ADM + r'|' + ADM + r'\.?\s*(aparte|no\s+inclu)', re.I)
RE_ADMIN_VAL = re.compile(ADM + r'\.?\s*(?:de|:|es|por)?\s*(?:valor)?\s*(?:de)?\s*\$?\s*([0-9]{2,3}(?:[.,\'][0-9]{3})+|[0-9]{5,7})', re.I)

def admin_desde_texto(desc, canon):
    m = RE_ADMIN_VAL.search(desc or '')
    if not m:
        return None
    v = int(re.sub(r"[.,']", '', m.group(1)))
    if 30000 <= v <= 900000 and v != canon:
        return v
    return None

def barrio_de(r, g):
    for v in (r.get('neighborhoodUser'), g.get('neighborhoodUser'), r.get('neighborhood'), g.get('neighborhoodName')):
        if v and v.strip() and v.strip().lower() not in ('otros', 'otras', 'cali'):
            return v.strip()
    return None

def telefono_de(g):
    for p in g.get('phoneList') or []:
        if str(p.get('isVisible')) == '1' and p.get('phone'):
            return re.sub(r'^57-', '', p['phone'])
    return None

def construir(raw_dir):
    out, excluidos, sin_detalle = [], [], []
    for r in candidatos(raw_dir):
        f = raw_dir / 'detalle' / f"{r['id']}.html"
        det = detail_state(f) if f.exists() else None
        if det is None:
            sin_detalle.append(r['id'])
            det = {}
        g = det.get('generalData') or {}
        gal = det.get('galleryData') or {}
        desc_full = html.unescape(g.get('description') or '')
        # los emojis llegan del portal como '?' sueltos: se quitan solo los '?' aislados entre espacios
        desc = re.sub(r'(?<!\S)\?[️‍]*(?!\S)', ' ', desc_full)
        desc = re.sub(r'\s+', ' ', desc).strip()
        if g.get('businessType') and 'arriendo' not in g['businessType'].lower():
            excluidos.append((r['id'], 'negocio ' + g['businessType'])); continue
        if g.get('cityName') and g['cityName'] != 'Cali':
            excluidos.append((r['id'], 'ciudad ' + g['cityName'])); continue
        if EXCLUIR.search(desc):
            excluidos.append((r['id'], 'posible arriendo por dias/temporada: ' + EXCLUIR.search(desc).group(0))); continue
        canon = entero(g.get('leaseFee')) or r['rentPrice']
        hab = entero(g.get('bedRoomNum')) or entero(r.get('rooms'))
        if not (1200000 <= canon <= 2000000) or not hab or hab < 2:
            excluidos.append((r['id'], f'fuera de rango en detalle canon={canon} hab={hab}')); continue
        admin_estr = entero(g.get('adminValue')) or entero(r.get('adminValue'))
        if admin_estr is not None and admin_estr < 10000:
            admin_estr = None  # valores simbolicos (p. ej. 2) no son una cuota real
        admin = admin_estr if admin_estr else admin_desde_texto(desc, canon)
        if RE_ADMIN_INC.search(desc):
            incl = True
        elif RE_ADMIN_NOINC.search(desc) or admin_estr:
            incl = False
        else:
            incl = None
        fotos = []
        for p in sorted(gal.get('flatPhotos') or [], key=lambda p: entero(p.get('order')) or 0):
            if str(p.get('is360')) == '1' or not p.get('url'):
                continue
            u = foto_original(p['url'])
            if u not in fotos:
                fotos.append(u)
        if not fotos and r.get('image'):
            fotos = [foto_original(r['image'])]
        co = r.get('coordinates') or {}
        lat, lon = co.get('latitude'), co.get('longitude')
        if not lat or not lon:
            mp = gal.get('map') or {}
            lat, lon = mp.get('lat'), mp.get('lon')
        try:
            lat, lon = float(lat), float(lon)
            if not (3.2 < lat < 3.6 and -76.7 < lon < -76.4):
                lat = lon = None
        except (TypeError, ValueError):
            lat = lon = None
        pub = g.get('publicationDate') or r.get('createdAt')
        fuente = 'generalData.publicationDate del detalle' if g.get('publicationDate') else 'createdAt de la busqueda'
        ut = (r.get('userType') or '').lower()
        if ut in ('inmobiliaria', 'constructora'):
            inmob = (det.get('dataStrip') or {}).get('realStateName') or r.get('userName')
        elif ut == 'persona natural':
            inmob = 'particular'
        elif ut == 'agente independiente':
            inmob = 'agente independiente'
        else:
            inmob = None
        tipo = (g.get('propertyType') or r['realEstateType']).lower()
        titulo = ((det.get('breadCrumb') or {}).get('finalComplement') or {}).get('text')
        out.append({
            'portal': 'ciencuadras',
            'id': str(r['id']),
            'url': BASE + r['url'],
            'titulo': titulo or f"{r['realEstateType']} en arriendo en {barrio_de(r, g) or 'Cali'}",
            'tipo': tipo if tipo in ('apartamento', 'casa', 'apartaestudio') else 'otro',
            'canon': canon,
            'administracion': admin,
            'admin_incluida': incl,
            'habitaciones': hab,
            'banos': entero(g.get('bathRoomNum')) if g.get('bathRoomNum') else entero(r.get('baths')),
            'area_m2': num_area(g.get('privateArea')) or num_area(g.get('builtArea')) or num_area(r.get('area')),
            'parqueaderos': entero(g.get('parkingNum')) if g.get('parkingNum') not in (None, '') else entero(r.get('garages')),
            'estrato': (entero(g.get('stratum') or r.get('stratum')) or None),
            'barrio': barrio_de(r, g),
            'zona': None,
            'direccion': (g.get('address') or r.get('address') or '').strip() or None,
            'lat': lat, 'lon': lon,
            'fecha_publicacion': pub[:10] if pub else None,
            'fecha_actualizacion': None,
            'fecha_fuente': (fuente + ' (= createdAt del listado; la hora viene marcada Z pero corresponde a hora local, se toma la fecha tal cual)') if pub else None,
            'fotos': fotos,
            'inmobiliaria': inmob,
            'telefono': telefono_de(g),
            'descripcion': desc[:400] if desc else None,
        })
    return out, excluidos, sin_detalle

if __name__ == '__main__':
    raw, salida = Path(sys.argv[1]), Path(sys.argv[2])
    out, excl, sin = construir(raw)
    out.sort(key=lambda x: (x['fecha_publicacion'] or '', x['id']), reverse=True)
    salida.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')
    print('guardados', len(out), 'excluidos', len(excl), 'sin detalle', len(sin))
    for e in excl: print('  excl', e)
    if sin: print('  sin detalle', sin)
    fechas = [x['fecha_publicacion'] for x in out if x['fecha_publicacion']]
    print('con fecha', len(fechas), 'rango', min(fechas) if fechas else None, max(fechas) if fechas else None)
    print('tipos', Counter(x['tipo'] for x in out))
    print('con fotos', sum(1 for x in out if x['fotos']), 'promedio fotos', round(sum(len(x['fotos']) for x in out) / max(1, len(out)), 1))
    for k in ('administracion', 'admin_incluida', 'banos', 'area_m2', 'parqueaderos', 'estrato', 'barrio', 'direccion', 'lat', 'telefono', 'inmobiliaria', 'descripcion'):
        print(f'  {k}: no nulos {sum(1 for x in out if x[k] is not None)}')
    print('admin_incluida', Counter(x['admin_incluida'] for x in out))
