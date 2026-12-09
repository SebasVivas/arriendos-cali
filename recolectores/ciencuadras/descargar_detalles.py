"""Descarga la pagina de detalle (SSR) de cada aviso que cumple los criterios.
Uso: python3 -I descargar_detalles.py <raw_dir>"""
import sys, time, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from union_ids import todos, canon

UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'

def candidatos(raw_dir):
    _, items = todos(str(raw_dir))
    return [r for r in items.values()
            if r['city'] == 'Cali' and int(r['rooms'] or 0) >= 2 and 1200000 <= canon(r) <= 2000000
            and r['realEstateType'] in ('Apartamento', 'Casa', 'Apartaestudio')]

if __name__ == '__main__':
    raw = Path(sys.argv[1])
    dest = raw / 'detalle'
    dest.mkdir(exist_ok=True)
    cands = candidatos(raw)
    print('candidatos', len(cands), flush=True)
    fallos = []
    for i, r in enumerate(cands, 1):
        f = dest / f"{r['id']}.html"
        if f.exists() and f.stat().st_size > 50000 and b'detail-state' in f.read_bytes():
            continue
        url = 'https://www.ciencuadras.com' + r['url']
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'es-CO,es;q=0.9'})
            with urllib.request.urlopen(req, timeout=40) as resp:
                body = resp.read()
            f.write_bytes(body)
            if b'detail-state' not in body:
                fallos.append((r['id'], 'sin detail-state'))
        except Exception as e:
            fallos.append((r['id'], str(e)))
        if i % 25 == 0:
            print(i, 'descargados', flush=True)
        time.sleep(1.0)
    print('fallos', fallos)
