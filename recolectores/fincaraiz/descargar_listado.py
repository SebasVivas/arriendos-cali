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


def descargar(out, sufijo="", orden="3", tipo="casas-y-apartamentos", eco=None):
    """Baja todas las páginas del listado a <out>/pagina_NNN.html y <out>/_log.json.

    Devuelve el log (una entrada por página). `eco` es el archivo donde se imprime el avance
    (None = stdout, como siempre).
    """
    out = Path(out)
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
        print(f"pag {page}: status {st}, items {n}, paginator {pinfo}", file=eco, flush=True)
        log.append({"page": page, "url": url, "status": st, "items": n, "paginator": pinfo})
        if pinfo:
            last = pinfo["lastPage"]
        if last is None or page >= last or n == 0:
            break
        page += 1
        time.sleep(1.1)
    (out / "_log.json").write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
    return log


def problemas(log, permitir_vacio=False):
    """Revisa el log de descargar(). Devuelve la lista de problemas; vacía si el listado llegó completo.

    Es falla: una página que no respondió (bloqueo o red), una página sin __NEXT_DATA__/searchFast,
    un listado vacío, o menos páginas de las que anuncia el paginador (corte a mitad de camino).
    `permitir_vacio` acepta un listado que llegó bien formado pero con total 0 (búsquedas pequeñas).
    """
    if not log:
        return ["no se descargó ninguna página"]
    malos = []
    for p in log:
        if p["status"] != 200:
            malos.append(f"página {p['page']} sin respuesta válida (status {p['status']}: bloqueo o red): {p['url']}")
        elif not p["paginator"]:
            malos.append(f"página {p['page']} sin el marcador __NEXT_DATA__/searchFast (¿bloqueo o cambio de "
                         f"formato?): {p['url']}")
    if malos:
        return malos
    if sum(p["items"] for p in log) == 0:
        if permitir_vacio and log[0]["paginator"].get("total") == 0:
            return []
        return [f"listado vacío (0 avisos): {log[0]['url']}"]
    ultima = log[-1]["paginator"].get("lastPage") or 0
    if len(log) < ultima:
        return [f"listado incompleto: {len(log)} de {ultima} páginas; la página {log[-1]['page']} llegó sin "
                f"avisos: {log[-1]['url']}"]
    return []


def main():
    out = Path(sys.argv[1])
    sufijo = sys.argv[2] if len(sys.argv) > 2 else ""
    orden = sys.argv[3] if len(sys.argv) > 3 else "3"
    tipo = sys.argv[4] if len(sys.argv) > 4 else "casas-y-apartamentos"
    descargar(out, sufijo, orden, tipo)


if __name__ == "__main__":
    main()
