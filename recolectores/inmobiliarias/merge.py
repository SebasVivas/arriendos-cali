"""Une los JSON parciales (raw/inmobiliarias/_parts/*.json) en data/inmobiliarias.json y valida el esquema.

Uso: python3 -I merge.py
"""
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import BASE, OUT_PARTS, cumple, norm  # noqa: E402

OTROS = r"\b(jamundi|yumbo|palmira|candelaria|puerto tejada)\b"
# En Domus (Bienco, Unisa, sitios Homlity) el 0 en parqueaderos es el valor por defecto: no distingue "no tiene" de "no informado".
DOMUS = {"bienco.com.co", "unisa.com.co", "aycinmobiliarios.com", "inmobiliariacgv.com", "hminmobiliaria.com",
         "inhousebienesraices.com.co"}

KEYS = ["portal", "id", "url", "titulo", "tipo", "canon", "administracion", "admin_incluida", "habitaciones",
        "banos", "area_m2", "parqueaderos", "estrato", "barrio", "zona", "direccion", "lat", "lon",
        "fecha_publicacion", "fecha_actualizacion", "fecha_fuente", "fotos", "inmobiliaria", "telefono",
        "descripcion"]


def main():
    allr, seen = [], set()
    stats = Counter()
    fechas = Counter()
    for f in sorted(OUT_PARTS.glob("*.json")):
        for r in json.loads(f.read_text()):
            r = {k: r.get(k) for k in KEYS}
            assert cumple(r), (f.name, r["url"])
            if re.search(OTROS, norm((r["titulo"] or "") + " " + (r["barrio"] or ""))) and not re.search(r"\bvia (a )?(puerto tejada|jamundi|yumbo|palmira|candelaria)", norm(r["barrio"] or "")):
                stats["_excluidos_otro_municipio"] += 1
                print("  excluido (otro municipio):", r["url"], "|", r["titulo"], "|", r["barrio"])
                continue
            d = norm(r["descripcion"] or "")
            m = re.search(r"(?<!cerca a )(?<!cerca de )(?<!via a )(?<!salida a )(?<!camino a )\b(?:en|,)\s*(?:[a-z0-9 ]{0,40},\s*)?(jamundi|palmira|yumbo|candelaria)\b|\b(jamundi|palmira|yumbo|candelaria)\s+en la zona", d)
            if m:
                stats["_excluidos_otro_municipio"] += 1
                print("  excluido (la descripción lo ubica en otro municipio):", r["url"], "|", d[max(0, m.start() - 60):m.end() + 20])
                continue
            if r["portal"] in DOMUS and r["parqueaderos"] == 0:
                r["parqueaderos"] = None
            for k in ("fecha_publicacion", "fecha_actualizacion"):
                assert r[k] is None or re.fullmatch(r"\d{4}-\d{2}-\d{2}", r[k]), (k, r[k])
                assert r[k] is None or "2000-01-01" <= r[k] <= "2026-12-08", (k, r[k], r["url"])
            key = (r["portal"], r["id"])
            if key in seen:
                continue
            seen.add(key)
            allr.append(r)
            stats[r["portal"]] += 1
            if r["fecha_publicacion"] or r["fecha_actualizacion"]:
                fechas[r["portal"]] += 1
    out = BASE / "data" / "inmobiliarias.json"
    out.write_text(json.dumps(allr, ensure_ascii=False, indent=1))
    print(f"total: {len(allr)} -> {out}")
    for p, n in stats.most_common():
        print(f"  {p:35s} {n:4d}  con fecha: {fechas[p]}")
    print("con fotos:", sum(1 for r in allr if r["fotos"]), "| con lat/lon:", sum(1 for r in allr if r["lat"]))


if __name__ == "__main__":
    main()
