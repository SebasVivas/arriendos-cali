"""Valida data/ciencuadras.json contra el esquema y los criterios.
Uso: python3 -I validar.py <json>"""
import sys, json, re
from datetime import date
CAMPOS = ['portal','id','url','titulo','tipo','canon','administracion','admin_incluida','habitaciones','banos','area_m2',
          'parqueaderos','estrato','barrio','zona','direccion','lat','lon','fecha_publicacion','fecha_actualizacion',
          'fecha_fuente','fotos','inmobiliaria','telefono','descripcion']
d = json.load(open(sys.argv[1], encoding='utf-8'))
err = []
ids = set()
for x in d:
    if list(x.keys()) != CAMPOS: err.append((x.get('id'), 'campos', set(CAMPOS) ^ set(x)))
    if x['id'] in ids: err.append((x['id'], 'duplicado'))
    ids.add(x['id'])
    if x['tipo'] not in ('apartamento', 'casa', 'apartaestudio'): err.append((x['id'], 'tipo', x['tipo']))
    if not isinstance(x['canon'], int) or not (1200000 <= x['canon'] <= 2000000): err.append((x['id'], 'canon', x['canon']))
    if not isinstance(x['habitaciones'], int) or x['habitaciones'] < 2: err.append((x['id'], 'hab', x['habitaciones']))
    if x['fecha_publicacion'] and not re.fullmatch(r'\d{4}-\d{2}-\d{2}', x['fecha_publicacion']): err.append((x['id'], 'fecha'))
    if x['fecha_publicacion'] and x['fecha_publicacion'] > date.today().isoformat(): err.append((x['id'], 'fecha futura', x['fecha_publicacion']))
    if any(not u.startswith('https://') for u in x['fotos']): err.append((x['id'], 'fotos'))
    if x['descripcion'] and len(x['descripcion']) > 400: err.append((x['id'], 'desc larga'))
    if not x['url'].startswith('https://www.ciencuadras.com/inmueble/'): err.append((x['id'], 'url'))
print('registros', len(d), 'errores', len(err))
for e in err[:30]: print(e)
