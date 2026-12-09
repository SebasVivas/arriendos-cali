"""Avisos nuevos de Fincaraíz para la actualización diaria.

Uso:
  python3 recolectores/fincaraiz/nuevos.py --datos datos/fincaraiz.json --trabajo <dir> \
      --cache <dir> --salida <nuevos.json>

Baja el listado fresco con las mismas dos búsquedas de la carga original (descargar_listado.py),
lo convierte con construir_json.convertir() y escribe en --salida solo los avisos que cumplen los
criterios y cuyo (portal, id) no está en --datos. --datos solo se lee.

- El objeto de cada aviso en el listado es el mismo de la ficha (con todas las fotos), así que no
  se abren fichas de detalle: --cache se acepta por el contrato común pero no se usa.
- Se baja el listado completo en cada corrida: construir_json aprende la zona de cada barrio de
  todos los avisos del listado, igual que en la carga original.
- Fincaraíz da fechas absolutas (created_at), no relativas: no hay nada que convertir con la fecha
  del día.

Códigos de salida: 0 si terminó (aunque haya 0 nuevos). 2 si el portal falló (bloqueo, red,
listado vacío, sin __NEXT_DATA__/searchFast o cortado a mitad de camino) o si algo impidió
convertir: en ese caso --salida queda en [] y el motivo va en la última línea de stderr.
"""
import argparse
import io
import json
import sys
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))

import construir_json  # noqa: E402
import descargar_listado  # noqa: E402

PORTAL = "fincaraiz"
FALLA = 2
# (carpeta, sufijo, orden, tipo, permitir_vacio): las dos búsquedas de la carga original
# (raw/fincaraiz/lista_todo y lista_apartaestudios). Orden 3 = más recientes primero.
# Apartaestudios de 2+ habitaciones son pocos (14 en la carga original): un 0 bien formado no es falla.
LISTADOS = [
    ("lista_todo", "", "3", "casas-y-apartamentos", False),
    ("lista_apartaestudios", "/2-o-mas-habitaciones", "3", "apartaestudios", True),
]


class Falla(Exception):
    pass


def bajar_listados(trabajo):
    """Baja los listados a <trabajo>/<carpeta>. Lanza Falla si alguno no llegó completo."""
    carpetas = [trabajo / nombre for nombre, *_ in LISTADOS]
    for carpeta in carpetas:
        if any(carpeta.glob("pagina_*.html")):
            raise Falla(f"{carpeta} ya tiene páginas de otra corrida; --trabajo debe ser una carpeta vacía")
    for i, (carpeta, (_, sufijo, orden, tipo, permitir_vacio)) in enumerate(zip(carpetas, LISTADOS)):
        if i:
            time.sleep(1.1)  # misma pausa que entre páginas: es el mismo dominio
        log = descargar_listado.descargar(carpeta, sufijo, orden, tipo, eco=io.StringIO())
        malos = descargar_listado.problemas(log, permitir_vacio)
        if malos:
            extra = f" (y {len(malos) - 3} más)" if len(malos) > 3 else ""
            raise Falla(f"listado {tipo}{sufijo}: " + "; ".join(malos[:3]) + extra)
        print(f"{PORTAL} {carpeta.name}: {len(log)} páginas, {sum(p['items'] for p in log)} avisos",
              file=sys.stderr, flush=True)
    return carpetas


def main():
    ap = argparse.ArgumentParser(description="Avisos nuevos de Fincaraíz (solo los que no están en --datos).")
    ap.add_argument("--datos", required=True, type=Path, help="datos/fincaraiz.json actual (solo lectura)")
    ap.add_argument("--trabajo", required=True, type=Path, help="carpeta vacía de esta corrida (listados)")
    ap.add_argument("--cache", required=True, type=Path, help="carpeta que se conserva entre corridas (no se usa)")
    ap.add_argument("--salida", required=True, type=Path, help="arreglo JSON con los avisos nuevos")
    a = ap.parse_args()

    t0 = time.monotonic()
    a.salida.parent.mkdir(parents=True, exist_ok=True)
    try:
        datos = json.loads(a.datos.read_text(encoding="utf-8"))
        conocidos = {(str(r.get("portal")), str(r.get("id"))) for r in datos}
        a.trabajo.mkdir(parents=True, exist_ok=True)
        a.cache.mkdir(parents=True, exist_ok=True)
        items = construir_json.cargar(bajar_listados(a.trabajo))
        registros, _, _, vistos = construir_json.convertir(items)
    except Exception as e:  # noqa: BLE001  cualquier falla deja la salida vacía y el motivo en stderr
        a.salida.write_text("[]", encoding="utf-8")
        motivo = str(e) if isinstance(e, Falla) else f"{type(e).__name__}: {e}"
        print(f"{PORTAL}: FALLA, no se agregan avisos: {motivo}", file=sys.stderr, flush=True)
        sys.exit(FALLA)

    en_listado = {str(i) for i in vistos}
    ya_estaban = {i for i in en_listado if (PORTAL, i) in conocidos}
    nuevos = [r for r in registros if (r["portal"], r["id"]) not in conocidos]
    descartados = len(en_listado) - len(ya_estaban) - len(nuevos)
    a.salida.write_text(json.dumps(nuevos, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{PORTAL}: listado {len(en_listado)}, conocidos {len(ya_estaban)}, nuevos {len(nuevos)}, "
          f"descartados {descartados}, segundos {round(time.monotonic() - t0)}", flush=True)


if __name__ == "__main__":
    main()
