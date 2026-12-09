"""Actualización diaria de Metrocuadrado: trae solo los avisos NUEVOS.

Capa delgada sobre metrocuadrado.py (no repite su lógica):
  1. listar(): listado fresco, todas las rebanadas, a --trabajo.
  2. Separa los avisos que ya están en --datos (par portal, id). De esos no se baja nada.
  3. bajar_detalles(): ficha de los nuevos a --cache; la que ya esté ahí se reutiliza.
  4. construir_registros(): mismos criterios y normalización que datos/metrocuadrado.json.
  5. Escribe en --salida el arreglo JSON de los nuevos que cumplen los criterios.

Uso (desde la raíz del proyecto):
  python3 recolectores/metrocuadrado/nuevos.py --datos datos/metrocuadrado.json \\
      --trabajo <dir> --cache <dir> --salida <archivo.json>

Códigos de salida:
  0  terminó, aunque haya 0 nuevos.
  1  el portal falló (bloqueo, red, listado vacío o sin initialResults, ninguna ficha legible).
  2  uso incorrecto (falta --datos, --trabajo ya trae un listado de otra corrida).
  En 1 y 2 deja "[]" en --salida y explica la causa en stderr.

El avance va a stderr; stdout trae solo la línea final de resumen:
  metrocuadrado: listado N, conocidos K, nuevos M, descartados D, segundos S
(N = K + M + D + avisos nuevos cuya ficha no se pudo leer, que se reintentan al día siguiente).
"""
import argparse
import contextlib
import json
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import metrocuadrado as mc  # noqa: E402

PORTAL = "metrocuadrado"
DATOS_DEFECTO = AQUI.parent.parent / "datos" / f"{PORTAL}.json"
MIN_FICHAS_PARA_BLOQUEO = 3  # con 3 o más fichas pedidas y ninguna legible, el portal falló


class FallaPortal(Exception):
    """El portal no entregó lo que debía: no es lo mismo que 0 nuevos."""


class UsoInvalido(Exception):
    pass


def leer_conocidos(path_datos):
    path = Path(path_datos)
    if not path.is_file():
        raise UsoInvalido(f"no existe --datos {path}")
    datos = json.loads(path.read_text(encoding="utf-8"))
    return {(x.get("portal"), str(x.get("id"))) for x in datos}


def revisar_trabajo(trabajo):
    """--trabajo debe venir sin listado previo: el listado de cada corrida es fresco."""
    listado = trabajo / "listado"
    if (trabajo / "listado_agregado.json").exists() or (listado.is_dir() and any(listado.iterdir())):
        raise UsoInvalido(f"--trabajo {trabajo} ya tiene un listado de otra corrida; usa una carpeta vacía")


def revisar_listado(agg):
    """Convierte las señales de bloqueo o de respuesta incompleta en FallaPortal."""
    consultas = [c for c in agg["consultas"] if "url" in c]
    sin_datos = [c for c in consultas if c.get("total") is None]
    if agg.get("total_referencia") is None or sin_datos:
        vistas = {}  # una por URL (la de referencia se consulta dos veces), con su primer http
        for c in sin_datos:
            vistas.setdefault(c["url"], c)
        muestra = "; ".join(f"http {c.get('http')} {u}" for u, c in list(vistas.items())[:3])
        raise FallaPortal(f"{len(sin_datos)} de {len(consultas)} consultas del listado llegaron sin "
                          f"initialResults (bloqueo, error del sitio o cambio de formato): {muestra}")
    if not agg["total_referencia"] or not agg["avisos"]:
        raise FallaPortal("listado vacío: el portal reporta 0 avisos en Cali para 1,2 a 2 millones y "
                          "2 o más habitaciones, y eso nunca ha pasado; se trata como falla")
    vacias = [c for c in consultas if c.get("total") and not c.get("n")]
    if vacias:
        raise FallaPortal(f"{len(vacias)} consultas dicen tener avisos pero no traen ninguno; "
                          f"ejemplo: {vacias[0]['url']}")
    for c in agg["consultas"]:
        if "aviso" in c:
            print(f"metrocuadrado AVISO: {c['aviso']} ({c.get('rango')}, cuartos {c.get('cuartos')})",
                  file=sys.stderr)
    if len(agg["avisos"]) < agg["total_referencia"]:
        print(f"metrocuadrado AVISO: el portal reporta {agg['total_referencia']} avisos y el listado "
              f"reunió {len(agg['avisos'])}", file=sys.stderr)


def escribir_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


def traer_nuevos(datos, trabajo, cache, cuentas):
    """Hace la corrida y devuelve los registros nuevos. Va llenando cuentas (listado,
    conocidos, nuevos, descartados, sin_ficha) para que el resumen salga aun si falla."""
    conocidos = leer_conocidos(datos)
    revisar_trabajo(trabajo)

    with contextlib.redirect_stdout(sys.stderr):
        agg = mc.listar(trabajo)
    revisar_listado(agg)
    avisos = agg["avisos"]
    nuevos = [r for r in avisos if (PORTAL, str(r["midinmueble"])) not in conocidos]
    cuentas["listado"] = len(avisos)
    cuentas["conocidos"] = len(avisos) - len(nuevos)

    a_bajar = [r for r in nuevos if mc.necesita_detalle(r)]
    print(f"metrocuadrado: {len(nuevos)} avisos no conocidos, {len(a_bajar)} con ficha por revisar",
          file=sys.stderr)
    with contextlib.redirect_stdout(sys.stderr):
        estado = mc.bajar_detalles(a_bajar, cache)
    pedidas = [e for e in estado.values() if not e.get("cache")]
    if len(pedidas) >= MIN_FICHAS_PARA_BLOQUEO and not any(e.get("data") for e in pedidas):
        codigos = sorted({str(e.get("http")) for e in pedidas})
        raise FallaPortal(f"se pidieron {len(pedidas)} fichas y ninguna trajo datos (http {', '.join(codigos)})")

    salida, excluidos, descartes = mc.construir_registros(nuevos, cache)
    sin_ficha = [s["id"] for s in salida if not s["_detalle_leido"]]
    registros = [s for s in salida if s["_detalle_leido"]]
    for s in registros:
        del s["_detalle_leido"]
    if sin_ficha:
        # Sin ficha el registro saldría pobre (sin coordenadas ni administración) y quedaría
        # como conocido para siempre; se deja por fuera y se reintenta en la próxima corrida.
        print(f"metrocuadrado AVISO: {len(sin_ficha)} avisos nuevos sin ficha legible, se reintentan "
              f"mañana: {', '.join(sin_ficha[:10])}", file=sys.stderr)

    cuentas.update(nuevos=len(registros), descartados=len(excluidos), sin_ficha=len(sin_ficha))
    suma = cuentas["conocidos"] + cuentas["nuevos"] + cuentas["descartados"] + cuentas["sin_ficha"]
    if suma != cuentas["listado"]:
        raise RuntimeError(f"las cuentas no cuadran: {cuentas}")
    if any((PORTAL, str(s["id"])) in conocidos for s in registros):
        raise RuntimeError("un aviso conocido se coló en la salida")

    escribir_json(trabajo / "excluidos.json", excluidos)
    escribir_json(trabajo / "datos_descartados.json", descartes)
    escribir_json(trabajo / "detalle_estado.json", estado)
    return registros


def main(argv=None):
    ap = argparse.ArgumentParser(description="Trae solo los avisos nuevos de Metrocuadrado.")
    ap.add_argument("--datos", default=str(DATOS_DEFECTO),
                    help="datos/metrocuadrado.json actual (solo se lee)")
    ap.add_argument("--trabajo", required=True, help="carpeta vacía de esta corrida (listado)")
    ap.add_argument("--cache", required=True, help="carpeta que se conserva entre corridas (fichas)")
    ap.add_argument("--salida", required=True, help="archivo JSON con los avisos nuevos")
    args = ap.parse_args(argv)

    t0 = time.time()
    registros, codigo = [], 0
    cuentas = {"listado": 0, "conocidos": 0, "nuevos": 0, "descartados": 0, "sin_ficha": 0}
    try:
        registros = traer_nuevos(args.datos, Path(args.trabajo).resolve(),
                                 Path(args.cache).resolve(), cuentas)
    except UsoInvalido as e:
        print(f"metrocuadrado ERROR de uso: {e}", file=sys.stderr)
        codigo = 2
    except FallaPortal as e:
        print(f"metrocuadrado FALLA DEL PORTAL: {e}", file=sys.stderr)
        codigo = 1
    except Exception as e:  # noqa: BLE001  cualquier otra cosa también es falla, nunca "0 nuevos"
        print(f"metrocuadrado FALLA: {type(e).__name__}: {e}", file=sys.stderr)
        codigo = 1
    if codigo:
        registros = []
    escribir_json(args.salida, registros)

    print(f"metrocuadrado: listado {cuentas['listado']}, conocidos {cuentas['conocidos']}, "
          f"nuevos {len(registros)}, descartados {cuentas['descartados']}, "
          f"segundos {round(time.time() - t0)}", flush=True)
    return codigo


if __name__ == "__main__":
    sys.exit(main())
