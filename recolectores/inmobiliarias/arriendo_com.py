"""arriendo.com (portal WordPress/Estatik): lista de inmuebles de Cali por la API REST pública de WordPress
(/wp-json/wp/v2/properties?es_locations=179, trae fecha de publicación y modificación) + ficha HTML de cada uno.

Solo se revisan fichas de vivienda (apartamentos/casas/apartaestudios) modificadas desde CORTE.
Uso: python3 -I arriendo_com.py [--solo-cache]
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, fetch, record, cumple, tipo_norm, short, strip_tags, admin_incluida, zona_from_text, save_part, es_temporal, to_int  # noqa: E402

D = RAW / "arriendo_com"
REST = "https://arriendo.com/co/wp-json/wp/v2/properties?es_locations=179&per_page=100&page={p}&_fields=id,date,modified,link,es_types,es_categories"
CORTE = "2026-08-01"
SOLO_CACHE = "--solo-cache" in sys.argv  # el servidor tarda ~20-40 s por ficha: permite cerrar con lo ya descargado


def main():
    xs = []
    p = 1
    while p <= 30:
        t = fetch(REST.format(p=p), D / f"rest_list_{p}.json", timeout=120)
        if not t:
            break
        try:
            page = json.loads(t)
        except ValueError:
            break
        if not page:
            break
        xs += page
        p += 1
    print("Cali en REST:", len(xs))
    viv = [x for x in xs if re.search(r"/co/(apartamentos|casas|apartaestudios)/cali/", x["link"])
           and max(x["date"], x["modified"]) >= CORTE]
    print(f"vivienda modificada desde {CORTE}:", len(viv))
    recs, sin_ficha = [], []
    for x in viv:
        pid = str(x["id"])
        dest = D / "det" / f"{pid}.html"
        if SOLO_CACHE and not dest.exists():
            sin_ficha.append(pid)
            continue
        h = fetch(x["link"], dest, timeout=120)
        if not h:
            continue
        cut = h.find("Propiedades similares")
        main_h = h[:cut] if cut > 0 else h
        txt = strip_tags(re.sub(r"<script.*?</script>|<style.*?</style>|<svg.*?</svg>|<!--.*?-->", "", main_h, flags=re.S | re.I))
        full = strip_tags(re.sub(r"<script.*?</script>|<style.*?</style>|<svg.*?</svg>|<!--.*?-->", "", h, flags=re.S | re.I))
        mp = re.search(r"Precio del canon de Arrendamiento\s*\$\s*([\d.]+)", txt)
        if not mp:
            continue
        canon = to_int(mp.group(1))
        mad = re.search(r"Administraci[oó]n:?\s*\$\s*([\d.]+)", txt)
        mh1 = re.search(r"<h1[^>]*>(.*?)</h1>", h, re.S)
        titulo = strip_tags(mh1.group(1)) if mh1 else None
        mt2 = re.search(r"Código del inmueble:\s*\n?\s*AR-\d+\s*\n\s*([^\n]+)\n", txt)
        inmob = mt2.group(1).strip() if mt2 else None
        if inmob and (inmob.lower().startswith("ver otros") or "no asignada" in inmob.lower()):
            inmob = None
        mh = re.search(r"Habitaci[oó]n(?:es)?\s*\n?\s*:\s*\n?\s*(\d+)", txt)
        mb = re.search(r"Baños\s*\n?\s*:\s*\n?\s*(\d+)", txt)
        ma = re.search(r"Área, m²\s*\n?\s*:\s*\n?\s*([\d.,]+)", txt)
        mpk = re.search(r"Parqueaderos?\s*\n?\s*:\s*\n?\s*(\d+)", txt)
        mes = re.search(r"Estrato\s*\n?\s*:\s*\n?\s*(\d)", full)
        md = re.search(r"Descripción\s*:\s*(.*?)\n\s*Ubicación\s*\n", full, re.S)
        desc = md.group(1) if md else ""
        if es_temporal((titulo or "") + " " + desc):
            continue
        mu = re.search(r"Ubicación\s*\n(.*?)(?:\n\s*Ver mapa|\n\s*Mapa|$)", full[full.find("Descripción"):], re.S)
        ubi = {}
        if mu:
            for m in re.finditer(r"([^\n:]{3,30}?)\s*:\s*([^\n]+)", mu.group(1)):
                ubi[m.group(1).strip()] = m.group(2).strip()
        # 'Ciudad / Municipio' del sitio no es confiable (a veces dice 'Colombia'); la ciudad sale del filtro REST (es_locations=179) y de la URL /cali/.
        barrio = ubi.get("Barrio") or ubi.get("Sector") or None
        mz = re.search(r"/cali/([a-z0-9-]+)/AR-", x["link"])
        fotos = []
        for f in re.findall(r"https://cdn\.arriendo\.com/co/wp-content/uploads/\d{4}/\d{2}/[\w-]+\.(?:jpe?g|png|webp)", main_h):
            # fuera: miniaturas (-WxH), .webp (logos e íconos del sitio) y recursos con logo/favicon/icono en el nombre
            if re.search(r"-\d+x\d+\.\w+$", f) or f.endswith(".webp") or re.search(r"(?i)logo|favicon|icono|ingresar", f) or f in fotos:
                continue
            fotos.append(f)
        tipo_slug = re.search(r"/co/([a-z]+)/cali/", x["link"]).group(1)
        r = record(
            portal="arriendo.com", id=f"AR-{pid}", url=x["link"], titulo=titulo,
            tipo=tipo_norm(titulo) if tipo_norm(titulo or "") != "otro" else tipo_norm(tipo_slug), canon=canon,
            administracion=to_int(mad.group(1)) if mad else None,
            admin_incluida=admin_incluida((titulo or "") + " " + desc),
            habitaciones=to_int(mh.group(1)) if mh else None, banos=to_int(mb.group(1)) if mb else None,
            area_m2=float(ma.group(1).replace(".", "").replace(",", ".")) if ma else None,
            parqueaderos=to_int(mpk.group(1)) if mpk else None, estrato=to_int(mes.group(1)) if mes else None,
            barrio=barrio, zona=None,
            direccion=None, lat=None, lon=None,
            fecha_publicacion=x["date"][:10], fecha_actualizacion=x["modified"][:10],
            fecha_fuente="date / modified de la API REST de WordPress (wp-json/wp/v2/properties)",
            fotos=fotos, inmobiliaria=inmob, telefono=None, descripcion=short(desc))
        if r["tipo"] == "apartaestudio" and (r["habitaciones"] or 0) < 2:
            continue
        if cumple(r):
            recs.append(r)
    if sin_ficha:
        print(f"fichas no descargadas (servidor lento, sin revisar): {len(sin_ficha)}")
    save_part("arriendo_com", recs)


if __name__ == "__main__":
    main()
