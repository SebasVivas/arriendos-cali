"""Renta Inmobiliaria (rentainmobiliaria.com.co, plataforma Apperty, se renderiza con JS).

El listado de arriendo (4 apartamentos + 1 casa) y las fichas se leyeron con Playwright; lo capturado está en
raw/inmobiliarias/rentainmobiliaria/render_playwright.json. Este script solo lo convierte al esquema.
Uso: python3 -I rentainmobiliaria.py
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, record, cumple, tipo_norm, short, admin_incluida, zona_from_text, save_part, to_int  # noqa: E402


def main():
    src = json.loads((RAW / "rentainmobiliaria" / "render_playwright.json").read_text())
    recs = []
    for x in src:
        partes = [p.strip() for p in x["ubicacion"].split(",")]
        if len(partes) < 2 or partes[1].lower() != "cali":
            continue
        r = record(
            portal="rentainmobiliaria.com.co", id=x["codigo"], url="https://rentainmobiliaria.com.co" + x["path"],
            titulo=x["titulo"], tipo=tipo_norm(x["titulo"]), canon=to_int(x["precio"]), administracion=None,
            admin_incluida=admin_incluida(x["descripcion"]), habitaciones=x["habitaciones"], banos=x["banos"],
            area_m2=to_int(x["area"]), parqueaderos=x["parqueaderos"], estrato=None,
            barrio=partes[-1] if len(partes) >= 4 else None, zona=zona_from_text(partes[2]) if len(partes) >= 3 else None,
            direccion=None, lat=None, lon=None, fecha_publicacion=None, fecha_actualizacion=None, fecha_fuente=None,
            fotos=x["fotos"], inmobiliaria="Renta Inmobiliaria S.A.S.", telefono=x["telefono"],
            descripcion=short(x["descripcion"]))
        if cumple(r):
            recs.append(r)
    save_part("rentainmobiliaria", recs)


if __name__ == "__main__":
    main()
