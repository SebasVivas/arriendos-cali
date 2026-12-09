"""Descarga todas las páginas del listado de Fincaraíz (arriendo, casas y apartamentos, Cali).

Uso: python3 -I descargar_listado.py <carpeta_salida> [sufijo_filtros] [orden] [tipo]
  sufijo_filtros: p. ej. "" (todo) o "/2-o-mas-habitaciones"
  orden: valor de ?order= (3 = más recientes, 1 = menor precio)
  tipo: segmento de tipo de inmueble (por defecto "casas-y-apartamentos"; p. ej. "apartaestudios")
Guarda pagina_NNN.html en la carpeta de salida. Pausa de ~1 s entre requests.
"""
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

BASE = "https://www.fincaraiz.com.co/arriendo/{tipo}/cali/valle-del-cauca"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def fetch(url, intentos=3):
    for i in range(intentos):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": UA,
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                "Accept-Language": "es-CO,es;q=0.9",
            })
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.status, r.read().decode("utf-8", errors="replace")
        except Exception as e:  # noqa: BLE001
            print(f"  error {e} en {url}, intento {i + 1}", flush=True)
            time.sleep(3 * (i + 1))
    return None, ""


def paginator(html):
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        return None, 0
    d = json.loads(m.group(1))
    sf = d["props"]["pageProps"]["fetchResult"]["searchFast"]
    return sf["paginatorInfo"], len(sf["data"])


def main():
    out = Path(sys.argv[1])
    sufijo = sys.argv[2] if len(sys.argv) > 2 else ""
    orden = sys.argv[3] if len(sys.argv) > 3 else "3"
    tipo = sys.argv[4] if len(sys.argv) > 4 else "casas-y-apartamentos"
    base = BASE.format(tipo=tipo)
    out.mkdir(parents=True, exist_ok=True)
    page = 1
    last = None
    log = []
    while True:
        url = base + sufijo + ("" if page == 1 else f"/pagina{page}") + f"?order={orden}"
        st, html = fetch(url)
        pinfo, n = paginator(html) if html else (None, 0)
        (out / f"pagina_{page:03d}.html").write_text(html, encoding="utf-8")
        print(f"pag {page}: status {st}, items {n}, paginator {pinfo}", flush=True)
        log.append({"page": page, "url": url, "status": st, "items": n, "paginator": pinfo})
        if pinfo:
            last = pinfo["lastPage"]
        if last is None or page >= last or n == 0:
            break
        page += 1
        time.sleep(1.1)
    (out / "_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
