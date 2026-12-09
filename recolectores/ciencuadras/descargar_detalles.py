"""Descarga la pagina de detalle (SSR) de cada aviso que cumple los criterios.
Uso: python3 -I descargar_detalles.py <raw_dir>"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from union_ids import todos, canon
from state import bajar, FallaPortal

BASE = 'https://www.ciencuadras.com'
TIPOS = ('Apartamento', 'Casa', 'Apartaestudio')


def cumple(r):
    """Criterios de inclusion sobre el registro del listado (antes de bajar la ficha)."""
    return (r['city'] == 'Cali' and int(r['rooms'] or 0) >= 2 and 1200000 <= canon(r) <= 2000000
            and r['realEstateType'] in TIPOS)


def candidatos(raw_dir, items=None):
    """Avisos que cumplen. items: dict id -> registro del listado; por defecto, lo capturado en raw_dir."""
    if items is None:
        _, items = todos(str(raw_dir))
    return [r for r in items.values() if cumple(r)]


def ficha_valida(f):
    return f.exists() and f.stat().st_size > 50000 and b'detail-state' in f.read_bytes()


def descargar_ficha(r, dest):
    """Baja la ficha de r a dest/<id>.html si no esta ya. Devuelve None si quedo bien o el motivo del fallo."""
    f = Path(dest) / f"{r['id']}.html"
    if ficha_valida(f):
        return None
    try:
        body = bajar(BASE + r['url'])
    except FallaPortal as e:
        return str(e)
    f.write_bytes(body)
    return None if b'detail-state' in body else 'sin detail-state'


if __name__ == '__main__':
    raw = Path(sys.argv[1])
    dest = raw / 'detalle'
    dest.mkdir(exist_ok=True)
    cands = candidatos(raw)
    print('candidatos', len(cands), flush=True)
    fallos = []
    for i, r in enumerate(cands, 1):
        error = descargar_ficha(r, dest)
        if error:
            fallos.append((r['id'], error))
        if i % 25 == 0:
            print(i, 'descargados', flush=True)
    print('fallos', fallos)
