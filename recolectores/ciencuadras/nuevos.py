"""Avisos NUEVOS de Ciencuadras (no presentes en --datos), listos en el esquema comun.
Uso: python3 nuevos.py --datos datos/ciencuadras.json --trabajo <dir> --cache <dir> --salida <archivo.json>

- El listado se baja fresco a --trabajo (paginas SSR de busqueda; ver union_ids.Listado).
- Las fichas de detalle van a --cache y se reutilizan entre corridas. Solo se baja la ficha de
  avisos que no estan en --datos y que cumplen los criterios en el listado.
- Filtro y normalizacion: los mismos de descargar_detalles.cumple y construir.convertir.
Sale con 0 si termino (aunque no haya nuevos). Si el portal falla (red, bloqueo, listado vacio o sin
el estado esperado) escribe [] en --salida, explica en stderr y sale con 1."""
import sys, json, time, argparse
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from state import FallaPortal
from union_ids import Listado
from descargar_detalles import cumple, descargar_ficha
from construir import detail_state, convertir

PORTAL = 'ciencuadras'


def err(m):
    print(m, file=sys.stderr, flush=True)


def correr(a, cuenta):
    datos = json.loads(Path(a.datos).read_text(encoding='utf-8'))
    conocidos = {str(x['id']) for x in datos if x.get('portal') == PORTAL}
    trabajo, cache = Path(a.trabajo), Path(a.cache)
    trabajo.mkdir(parents=True, exist_ok=True)
    cache.mkdir(parents=True, exist_ok=True)
    # la ficha de un aviso que ya esta en datos no se vuelve a usar: se borra para que la cache no crezca sin fin
    for f in cache.glob('*.html'):
        if f.stem in conocidos:
            f.unlink()

    # --exhaustivo: completa tambien los conocidos, lo que obliga a tajadas mas finas; algunos avisos que el
    # portal no muestra en las busquedas amplias solo aparecen asi (mas paginas, mas tiempo)
    listado = Listado(trabajo, () if a.exhaustivo else conocidos, log=err if a.detalle else None)
    cobertura = listado.recorrer()
    ids = set().union(*(c[3] for c in cobertura)) | listado.destacados.keys()
    nuevos_ids = ids - conocidos
    cuenta.update(listado=len(ids), conocidos=len(ids & conocidos))
    for r, total, dest, encontrados in cobertura:
        err(f'{PORTAL}: cobertura {r}: el portal reporta {total} + {dest} destacados = {total + dest}; '
            f'se identificaron {len(encontrados)} (incluye los destacados de las tajadas)')
        if len(encontrados) < 0.9 * total:
            raise FallaPortal(f'{r}: cobertura incompleta ({len(encontrados)} de {total})')
    err(f'{PORTAL}: {len(listado.paginas)} paginas de listado')
    (trabajo / 'resumen_listado.json').write_text(json.dumps({
        'cobertura': [{'ruta': r, 'total_portal': total, 'destacados': dest, 'identificados': len(enc)}
                      for r, total, dest, enc in cobertura],
        'paginas': listado.paginas}, ensure_ascii=False, indent=1), encoding='utf-8')

    registros = {**listado.destacados, **listado.registros}
    sin_registro = sorted(i for i in nuevos_ids if i not in registros and i not in listado.una_hab)
    cands = [registros[i] for i in sorted(nuevos_ids) if i in registros and cumple(registros[i])]
    descartados = len(nuevos_ids) - len(sin_registro) - len(cands)

    salida, fallos = [], []
    for r in cands:
        motivo = descargar_ficha(r, cache)
        det = detail_state(cache / f"{r['id']}.html") if motivo is None else None
        if det is None:
            fallos.append((r['id'], motivo or 'ficha sin detail-state'))
            continue
        reg, motivo = convertir(r, det)
        if reg is None:
            descartados += 1
            if a.detalle:
                err(f'  descartado {r["id"]}: {motivo}')
        else:
            salida.append(reg)
    # 404/410: el aviso se retiro entre el listado y la ficha. Cualquier otro fallo en TODAS las fichas es bloqueo o red.
    if fallos and len(fallos) == len(cands) and any(not m.endswith(('HTTP 404', 'HTTP 410')) for _, m in fallos):
        raise FallaPortal(f'fallaron todas las fichas ({len(fallos)}), p. ej. {fallos[0][1]}')
    if fallos:
        err(f'{PORTAL}: {len(fallos)} fichas no se pudieron bajar; se reintentan en la proxima corrida: {fallos}')
    if sin_registro:
        err(f'{PORTAL}: {len(sin_registro)} avisos no conocidos quedaron sin registro de listado; '
            f'se reintentan en la proxima corrida: {sin_registro}')
    if fallos or sin_registro:
        err(f'{PORTAL}: pendientes {len(fallos) + len(sin_registro)} (no cuentan como nuevos ni descartados)')
    salida.sort(key=lambda x: (x['fecha_publicacion'] or '', x['id']), reverse=True)
    cuenta.update(nuevos=len(salida), descartados=descartados)
    return salida


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--datos', required=True, help='JSON actual del portal (solo se lee)')
    ap.add_argument('--trabajo', required=True, help='carpeta de esta corrida (listados frescos)')
    ap.add_argument('--cache', required=True, help='carpeta de fichas de detalle que se conserva entre corridas')
    ap.add_argument('--salida', required=True, help='JSON con los avisos nuevos')
    ap.add_argument('--detalle', action='store_true', help='muestra cada pagina de listado y cada descarte')
    ap.add_argument('--exhaustivo', action='store_true', help='parte el listado hasta tener el registro de todos los avisos, no solo de los no conocidos')
    a = ap.parse_args()
    if not Path(a.datos).is_file():
        Path(a.salida).write_text('[]', encoding='utf-8')
        err(f'{PORTAL}: no existe --datos {a.datos}')
        return 2
    t0 = time.monotonic()
    cuenta = {'listado': 0, 'conocidos': 0, 'nuevos': 0, 'descartados': 0}
    codigo = 0
    try:
        salida = correr(a, cuenta)
    except FallaPortal as e:
        err(f'{PORTAL}: FALLA DEL PORTAL: {e}')
        salida, codigo = [], 1
        cuenta.update(nuevos=0)
    except Exception as e:  # formato inesperado (JSON roto, campos que faltan): tambien es falla
        import traceback
        err(traceback.format_exc(limit=3).rstrip())   # antes del mensaje: la ultima linea de stderr es el motivo
        err(f'{PORTAL}: FALLA (respuesta inesperada del portal o error interno): {type(e).__name__}: {e}')
        salida, codigo = [], 1
        cuenta.update(nuevos=0)
    Path(a.salida).write_text(json.dumps(salida, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"{PORTAL}: listado {cuenta['listado']}, conocidos {cuenta['conocidos']}, nuevos {cuenta['nuevos']}, "
          f"descartados {cuenta['descartados']}, segundos {round(time.monotonic() - t0)}", flush=True)
    return codigo


if __name__ == '__main__':
    sys.exit(main())
