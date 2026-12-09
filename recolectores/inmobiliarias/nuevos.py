"""Avisos NUEVOS de inmobiliarias y portales pequeños, para la actualización diaria (GitHub Actions).

Uso:
  python3 recolectores/inmobiliarias/nuevos.py --datos datos/inmobiliarias.json --trabajo DIR --cache DIR --salida nuevos.json

Capa delgada sobre los recolectores de esta carpeta: de cada sitio lee el listado fresco (en --trabajo), salta los avisos
que ya están en --datos (mismo portal e id), baja solo las fichas de los demás (en --cache, que se conserva entre
corridas) y les aplica la misma conversión de cada script y la misma lógica final de merge.py.

No incluye rentainmobiliaria.com.co: su listado se leyó una vez con Playwright y no se puede descargar con curl.

Códigos de salida: 0 todos los sitios terminaron; 3 algunos fallaron (stderr: "FALLA <sitio>: <motivo>"); 1 fallaron
todos (o no se pudo empezar) y --salida queda en "[]".
"""
import argparse
import json
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from functools import partial
from pathlib import Path
from typing import Callable, Optional

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import arriendo_com  # noqa: E402
import bienco  # noqa: E402
import common  # noqa: E402
import elpais  # noqa: E402
import homlity  # noqa: E402
import merge  # noqa: E402
import puntopropiedad  # noqa: E402
import unisa  # noqa: E402
import wasi  # noqa: E402

# Dominio y nombre de la inmobiliaria, como se pasaron a wasi.py y homlity.py en la descarga original.
WASI = [("homeplusinmobiliaria.com", "Home Plus Inmobiliaria"),
        ("gerenciainmobiliariacali.com", "Gerencia Inmobiliaria Cali"),
        ("sejnauiasociados.com", "Sejnaui y Asociados"),
        ("contactoinmobiliario.com.co", "Contacto Inmobiliario"),
        ("heredadinmobiliaria.com", "Heredad Inmobiliaria"),
        ("ftinmobiliaria.com", "FT Inmobiliaria"),
        ("masterhouseinmobiliaria.com", "Master House Inmobiliaria"),
        ("daesainmobiliaria.com", "Daesa Inmobiliaria"),
        ("facilinmobiliaria.com", "Fácil Inmobiliaria")]
HOMLITY = [("aycinmobiliarios.com", "AYC Inmobiliarios"),
           ("inmobiliariacgv.com", "Inmobiliaria CGV"),
           ("hminmobiliaria.com", "HM Inmobiliaria"),
           ("inhousebienesraices.com.co", "InHouse Bienes Raíces")]
TOPE_ARRIENDO = 15 * 60  # arriendo.com tarda 20-40 s por ficha: pasado este tiempo, lo que falte queda para mañana
INTENTOS = 2  # una descarga fallida por red, 429 o 5xx se reintenta una vez
MIN_FICHAS_FALLA = 3  # si ninguna ficha nueva se pudo bajar o leer y eran al menos estas, el sitio cuenta como falla
HILOS = 6  # sitios a la vez; cada sitio es otro dominio y cada dominio va de a una petición por segundo


@dataclass
class Sitio:
    portal: str  # valor del campo portal en los avisos
    carpeta: str  # subcarpeta en --trabajo y --cache (la misma que usan los scripts sueltos dentro de RAW)
    candidatos: Callable  # candidatos(carpeta_listado) -> [dict(id=..., descarte=motivo|None, ...)]
    ficha: Callable  # ficha(candidato, carpeta_cache[, solo_cache]) -> (registro, None) | (None, motivo)
    tope: Optional[int] = None  # segundos; pasado el tope solo se usan fichas ya guardadas


def sitios():
    s = [Sitio("arriendo.com", "arriendo_com", arriendo_com.candidatos, arriendo_com.ficha, TOPE_ARRIENDO),
         Sitio("puntopropiedad.com", "puntopropiedad", puntopropiedad.candidatos, puntopropiedad.ficha),
         Sitio("fincaraiz.elpais.com.co", "elpais", elpais.candidatos, elpais.ficha),
         Sitio("bienco.com.co", "bienco", bienco.candidatos, bienco.ficha),
         Sitio("unisa.com.co", "unisa", unisa.candidatos, unisa.ficha)]
    for mod, pares in ((homlity, HOMLITY), (wasi, WASI)):
        for dom, nombre in pares:
            s.append(Sitio(dom, dom.replace(".", "_"), partial(mod.candidatos, dom), partial(mod.ficha, nombre=nombre)))
    return s


def errores_http(portal):
    errs = [c for host, lst in common.ERRORES.items() if host.removeprefix("www.").endswith(portal) for _, c in lst]
    return ", ".join(f"http {c} x{n}" for c, n in Counter(errs).most_common()) if errs else ""


def correr(s, conocidos, trabajo, cache, hoy):
    """Procesa un sitio. Nunca lanza: una falla queda en res['falla'] y no afecta a los demás sitios."""
    t0 = time.monotonic()
    res = dict(portal=s.portal, n=0, k=0, m=0, d=0, recs=[], falla=None, pendientes=0, motivos=Counter(), notas=[])
    try:
        cands = s.candidatos(trabajo / s.carpeta)
        res["n"] = len(cands)
        if not cands:
            e = errores_http(s.portal)
            raise RuntimeError("listado vacío o sin el contenido esperado" + (f" ({e})" if e else ""))
        vistos, leidas, intentadas = set(), 0, 0
        for c in cands:
            if (s.portal, c["id"]) in conocidos:
                res["k"] += 1
                continue
            if c["id"] in vistos:
                res["d"] += 1
                res["motivos"]["repetido en el listado"] += 1
                continue
            vistos.add(c["id"])
            if c.get("descarte"):
                res["d"] += 1
                res["motivos"][c["descarte"]] += 1
                continue
            extra = {"solo_cache": True} if s.tope is not None and time.monotonic() - t0 > s.tope else {}
            try:
                r, motivo = s.ficha(c, cache / s.carpeta, **extra)
            except Exception as e:  # noqa: BLE001  una ficha rara no tumba el sitio
                r, motivo = None, f"{common.SIN_FORMATO} ({type(e).__name__})"
            if motivo == common.PENDIENTE:
                res["pendientes"] += 1
                continue
            intentadas += 1
            if motivo is None or not motivo.startswith((common.SIN_FICHA, common.SIN_FORMATO)):
                leidas += 1
            if r is not None and (r["portal"], r["id"]) in conocidos:
                res["k"] += 1
                continue
            if r is not None:
                r, excluido = merge.ajuste_final(r, hoy)
                if excluido:
                    motivo = "otro municipio" if excluido[0] == "municipio" else excluido[1]
            if r is None:
                res["d"] += 1
                res["motivos"][motivo] += 1
                continue
            res["recs"].append(r)
            res["m"] += 1
        if intentadas and not leidas:
            msg = (f"no se pudo leer ninguna de las {intentadas} fichas nuevas "
                   f"({', '.join(f'{m}: {n}' for m, n in res['motivos'].items())})")
            if intentadas >= MIN_FICHAS_FALLA:
                raise RuntimeError(msg)
            res["notas"].append(msg)
        if res["pendientes"]:
            res["notas"].append(f"tope de {s.tope // 60} min agotado; {res['pendientes']} fichas quedan para la próxima corrida")
    except Exception as e:  # noqa: BLE001  cualquier error del sitio es una falla de ese sitio
        res["falla"] = str(e) or type(e).__name__
        res["recs"], res["m"] = [], 0
    res["s"] = time.monotonic() - t0
    return res


def escribir(salida, recs):
    salida.parent.mkdir(parents=True, exist_ok=True)
    tmp = salida.with_name(salida.name + ".tmp")
    tmp.write_text(json.dumps(recs, ensure_ascii=False, indent=1))
    tmp.replace(salida)


def main():
    ap = argparse.ArgumentParser(description="Avisos nuevos de inmobiliarias y portales pequeños.")
    ap.add_argument("--datos", required=True, type=Path, help="datos/inmobiliarias.json actual (solo se lee)")
    ap.add_argument("--trabajo", required=True, type=Path, help="carpeta vacía de esta corrida (listados frescos)")
    ap.add_argument("--cache", required=True, type=Path, help="carpeta que se conserva entre corridas (fichas)")
    ap.add_argument("--salida", required=True, type=Path, help="archivo JSON con los avisos nuevos")
    a = ap.parse_args()

    try:
        conocidos = {(r["portal"], str(r["id"])) for r in json.loads(a.datos.read_text())}
        if a.trabajo.exists() and any(a.trabajo.iterdir()):
            raise RuntimeError(f"--trabajo debe estar vacía (tiene archivos de otra corrida): {a.trabajo}")
        a.trabajo.mkdir(parents=True, exist_ok=True)
        a.cache.mkdir(parents=True, exist_ok=True)
    except Exception as e:  # noqa: BLE001
        print(f"ERROR: {e}", file=sys.stderr)
        escribir(a.salida, [])
        return 1

    common.INTENTOS = INTENTOS
    hoy = date.today().isoformat()
    t0 = time.monotonic()
    lista = sitios()
    with ThreadPoolExecutor(max_workers=HILOS) as ex:
        resultados = list(ex.map(lambda s: correr(s, conocidos, a.trabajo, a.cache, hoy), lista))

    recs, vistos = [], set()
    for res in resultados:
        for r in res["recs"]:
            if (r["portal"], r["id"]) not in vistos:
                vistos.add((r["portal"], r["id"]))
                recs.append(r)
    fallas = [res for res in resultados if res["falla"]]
    escribir(a.salida, [] if len(fallas) == len(resultados) else recs)

    for res in resultados:
        if res["falla"]:
            print(f"FALLA {res['portal']}: {res['falla']}", file=sys.stderr)
        for nota in res["notas"]:
            print(f"AVISO {res['portal']}: {nota}", file=sys.stderr)
        if res["motivos"]:
            print(f"DESCARTES {res['portal']}: " + "; ".join(f"{m} {n}" for m, n in res["motivos"].most_common()),
                  file=sys.stderr)
    tot = Counter()
    for res in resultados:
        print(f"{res['portal']}: listado {res['n']}, conocidos {res['k']}, nuevos {res['m']}, "
              f"descartados {res['d']}, segundos {round(res['s'])}")
        tot.update({k: res[k] for k in ("n", "k", "m", "d")})
    print(f"TOTAL: listado {tot['n']}, conocidos {tot['k']}, nuevos {len(recs)}, descartados {tot['d']}, "
          f"segundos {round(time.monotonic() - t0)}")
    if not fallas:
        return 0
    return 1 if len(fallas) == len(resultados) else 3


if __name__ == "__main__":
    sys.exit(main())
