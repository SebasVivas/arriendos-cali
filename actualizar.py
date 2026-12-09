"""Busca avisos nuevos en los portales y los agrega sin tocar los que ya estan.

Cada portal tiene su recolector en recolectores/<portal>/nuevos.py: baja el listado
fresco, abre solo los avisos que no conoce y devuelve los nuevos que cumplen los
criterios. Este script los agrega al final de datos/<portal>.json con la fecha en que
aparecieron (campo "descubierto"), escribe actualizacion.json y reconstruye index.html.

Nunca borra ni modifica un aviso existente: los votos y marcas (que viven en
Supabase con la clave portal:id) quedan intactos.

Uso:
    python3 actualizar.py                     # todos los portales
    python3 actualizar.py --solo fincaraiz    # uno o varios (separados por coma)
    python3 actualizar.py --cache .cache      # fichas de detalle que se conservan entre corridas
    python3 actualizar.py --sin-construir     # no regenera index.html
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
DATOS = RAIZ / "datos"
RECOLECTORES = RAIZ / "recolectores"
RESUMEN = RAIZ / "actualizacion.json"
COLOMBIA = timezone(timedelta(hours=-5))

# carpeta del recolector -> archivo de datos (Facebook no se automatiza: pide una sesion iniciada)
FUENTES = {
    "fincaraiz": "fincaraiz.json",
    "metrocuadrado": "metrocuadrado.json",
    "ciencuadras": "ciencuadras.json",
    "inmobiliarias": "inmobiliarias.json",
}
LIMITE_SEGUNDOS = 40 * 60   # tope por portal
PARCIAL = 3                 # codigo de salida: algunos sitios fallaron, la salida trae lo que funciono


def sangria(texto):
    """Sangria del archivo original (1 o 2 espacios), para que el diff sea solo lo agregado."""
    lineas = texto.split("\n", 2)
    if len(lineas) < 2:
        return 1
    return (len(lineas[1]) - len(lineas[1].lstrip(" "))) or 1


def correr(portal, archivo, trabajo, cache):
    """Corre el recolector de un portal. Devuelve (estado, nuevos, detalle)."""
    script = RECOLECTORES / portal / "nuevos.py"
    if not script.exists():
        return "falla", [], "no existe recolectores/%s/nuevos.py" % portal
    salida = trabajo / f"{portal}_nuevos.json"
    cmd = [sys.executable, str(script), "--datos", str(DATOS / archivo), "--trabajo", str(trabajo / portal),
           "--cache", str(cache / portal), "--salida", str(salida)]
    print(f"\n=== {portal} ===", flush=True)
    t0 = time.time()
    try:
        r = subprocess.run(cmd, cwd=RAIZ, capture_output=True, text=True, timeout=LIMITE_SEGUNDOS)
    except subprocess.TimeoutExpired:
        return "falla", [], f"se paso del tope de {LIMITE_SEGUNDOS // 60} minutos"
    print(r.stdout[-4000:], end="", flush=True)
    if r.stderr.strip():
        print(r.stderr[-4000:], end="", file=sys.stderr, flush=True)
    ultima = (r.stderr.strip().splitlines() or [""])[-1][:300]
    if r.returncode not in (0, PARCIAL):
        return "falla", [], ultima or f"termino con codigo {r.returncode}"
    try:
        nuevos = json.loads(salida.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return "falla", [], f"salida ilegible: {e}"
    estado = "ok" if r.returncode == 0 else "parcial"
    print(f"[{portal}] {estado}: {len(nuevos)} nuevos en {time.time() - t0:.0f} s", flush=True)
    return estado, nuevos, ultima if estado == "parcial" else ""


def agregar(archivo, nuevos, hoy):
    """Agrega al final los avisos que no estaban. Devuelve sus claves (portal:id, como en construir.py)."""
    ruta = DATOS / archivo
    texto = ruta.read_text(encoding="utf-8")
    avisos = json.loads(texto)
    claves = {(str(a.get("portal")), str(a.get("id"))) for a in avisos}
    urls = {a.get("url") for a in avisos if a.get("url")}
    agregados = []
    for a in nuevos:
        k = (str(a.get("portal")), str(a.get("id")))
        if k in claves or (a.get("url") and a["url"] in urls):
            continue
        a["descubierto"] = hoy
        avisos.append(a)
        claves.add(k)
        urls.add(a.get("url"))
        agregados.append(f"{a['portal']}:{a.get('id') or a['url']}")
    if agregados:
        ruta.write_text(json.dumps(avisos, ensure_ascii=False, indent=sangria(texto)), encoding="utf-8")
    return agregados


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--solo", help="portales separados por coma (por defecto, todos)")
    ap.add_argument("--cache", default=str(RAIZ / ".cache"), help="carpeta de fichas que se conserva entre corridas")
    ap.add_argument("--sin-construir", action="store_true", help="no regenerar index.html")
    args = ap.parse_args()

    portales = [p.strip() for p in args.solo.split(",")] if args.solo else list(FUENTES)
    desconocidos = [p for p in portales if p not in FUENTES]
    if desconocidos:
        sys.exit(f"portales desconocidos: {', '.join(desconocidos)} (opciones: {', '.join(FUENTES)})")

    ahora = datetime.now(COLOMBIA)
    hoy = ahora.date().isoformat()
    cache = Path(args.cache).resolve()
    cache.mkdir(parents=True, exist_ok=True)

    resumen = {"fecha": ahora.isoformat(timespec="seconds"), "nuevos": 0, "por_fuente": {}, "claves": []}
    with tempfile.TemporaryDirectory(prefix="arriendos_") as tmp:
        trabajo = Path(tmp)
        for portal in portales:
            estado, nuevos, detalle = correr(portal, FUENTES[portal], trabajo, cache)
            agregados = agregar(FUENTES[portal], nuevos, hoy) if nuevos else []
            resumen["por_fuente"][portal] = {"estado": estado, "nuevos": len(agregados), "detalle": detalle}
            resumen["nuevos"] += len(agregados)
            resumen["claves"] += agregados

    fallas = [p for p, v in resumen["por_fuente"].items() if v["estado"] == "falla"]
    resumen["duracion_min"] = round((datetime.now(COLOMBIA) - ahora).total_seconds() / 60, 1)
    RESUMEN.write_text(json.dumps(resumen, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    print("\n=== Resumen ===")
    for p, v in resumen["por_fuente"].items():
        print(f"  {p:14s} {v['estado']:8s} nuevos {v['nuevos']:3d}  {v['detalle']}")
    print(f"  Total nuevos: {resumen['nuevos']}")

    sys.stdout.flush()   # que el resumen quede antes de lo que imprime construir.py
    if not args.sin_construir:
        subprocess.run([sys.executable, str(RAIZ / "construir.py"), "--hoy", hoy], cwd=RAIZ, check=True)

    salida_gh = os.environ.get("GITHUB_OUTPUT")
    if salida_gh:
        with open(salida_gh, "a", encoding="utf-8") as f:
            f.write(f"nuevos={resumen['nuevos']}\nfallas={','.join(fallas)}\n")
    if len(fallas) == len(portales):
        sys.exit("fallaron todos los portales")


if __name__ == "__main__":
    main()
