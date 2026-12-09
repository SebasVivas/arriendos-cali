"""Valida data/fincaraiz.json contra el esquema y los criterios de inclusión."""
import collections
import json
import random
import re
import sys
from pathlib import Path

CAMPOS = ["portal", "id", "url", "titulo", "tipo", "canon", "administracion", "admin_incluida",
          "habitaciones", "banos", "area_m2", "parqueaderos", "estrato", "barrio", "zona", "direccion",
          "lat", "lon", "fecha_publicacion", "fecha_actualizacion", "fecha_fuente", "fotos",
          "inmobiliaria", "telefono", "descripcion"]

data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
err = collections.Counter()
for r in data:
    if list(r.keys()) != CAMPOS:
        err["claves distintas al esquema"] += 1
    if r["portal"] != "fincaraiz":
        err["portal"] += 1
    if not (1_200_000 <= r["canon"] <= 2_000_000):
        err["canon fuera de rango"] += 1
    if r["habitaciones"] < 2:
        err["habitaciones < 2"] += 1
    if r["tipo"] not in ("apartamento", "casa", "apartaestudio", "otro"):
        err["tipo"] += 1
    if r["zona"] not in ("sur", "norte", "oeste", "oriente", "centro", None):
        err["zona"] += 1
    for f in ("fecha_publicacion", "fecha_actualizacion"):
        if r[f] is not None and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", r[f]):
            err[f"formato {f}"] += 1
    if r["fecha_publicacion"] and r["fecha_publicacion"] > "2026-12-08":
        err["fecha futura"] += 1
    if len(r["fotos"]) > 8:
        err["más de 8 fotos"] += 1
    if r["descripcion"] and len(r["descripcion"]) > 400:
        err["descripción > 400"] += 1
    if not r["url"].startswith("https://www.fincaraiz.com.co/"):
        err["url"] += 1
    if r["descripcion"] and re.search(r"(^|\s)\?(\s|$)", r["descripcion"]):
        err["'?' suelto en descripción"] += 1
ids = [r["id"] for r in data]
print("registros:", len(data), "| ids únicos:", len(set(ids)))
print("errores:", dict(err) or "ninguno")
print("fecha_publicacion por mes:", sorted(collections.Counter(r["fecha_publicacion"][:7] for r in data).items()))
print("canon min/max:", min(r["canon"] for r in data), max(r["canon"] for r in data))
random.seed(7)
muestra = random.sample(data, 3)
for r in muestra:
    print(json.dumps(r, ensure_ascii=False)[:900])
    print()
# URLs de prueba (para comprobar con curl aparte)
Path(sys.argv[2]).write_text("\n".join([r["url"] for r in muestra] + [f for r in random.sample(data, 6) for f in r["fotos"][:1]]) + "\n")
