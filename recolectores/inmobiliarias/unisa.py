"""Unisa (unisa.com.co): listado Webflow paginado (?339373a7_page=N) + ficha de cada inmueble.

Uso: python3 -I unisa.py
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, SIN_FICHA, fetch, record, cumple, motivo_no_cumple, tipo_norm, short, strip_tags, admin_incluida, save_part, es_temporal, to_int  # noqa: E402

D = RAW / "unisa"
BASE = "https://www.unisa.com.co"
MESES = {m: i + 1 for i, m in enumerate(["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                                         "septiembre", "octubre", "noviembre", "diciembre"])}


def parse_list(d=D):
    out = {}
    p = 1
    while True:
        h = fetch(f"{BASE}/inmuebles" + (f"?339373a7_page={p}" if p > 1 else ""), d / f"page_{p:02d}.html")
        if not h:
            break
        for c in re.split(r"<div data-url=", h)[1:]:
            c = re.sub(r"<style>.*?</style>|<script>.*?</script>|<svg.*?</svg>", "", c, flags=re.S)
            m = re.match(r'"([^"]+)" data-id="(\d+)" data-lat="([^"]*)" data-lng="([^"]*)" data-price="([^"]*)"', c)
            if not m:
                continue
            slug, pid, lat, lng, price = m.groups()

            def g(pat):
                mm = re.search(pat, c, re.S)
                return mm.group(1).strip() if mm else None
            pub = g(r'fs-list-field="published"[^>]*>([^<]*)<')
            fecha = None
            if pub:
                mm = re.match(r"(\w+) (\d+), (\d{4})", pub)
                if mm and mm.group(1).lower() in MESES:
                    fecha = f"{mm.group(3)}-{MESES[mm.group(1).lower()]:02d}-{int(mm.group(2)):02d}"
            feats = re.findall(r'class="property-feature">.*?<div[^>]*text-color-primary">([^<]*)<', c, re.S)
            out[pid] = dict(id=pid, slug=slug, lat=lat, lng=lng, price=to_int(price),
                            biz=g(r'fs-list-field="canon"[^>]*>([^<]*)<'),
                            tipo=g(r'fs-list-field="property-type"[^>]*>([^<]*)<'),
                            barrio=g(r'fs-list-field="neighborhood"[^>]*>([^<]*)<'),
                            city=g(r'fs-list-field="city"[^>]*>([^<]*)<'), published=pub, fecha=fecha,
                            area=to_int(feats[0]) if len(feats) > 0 else None,
                            banos=to_int(feats[1]) if len(feats) > 1 else None,
                            beds=to_int(g(r'fs-list-field="bedrooms"[^>]*>([^<]*)<')))
        tot = re.search(r'w-page-count">\s*\d+\s*/\s*(\d+)', h)
        if not tot or p >= int(tot.group(1)):
            break
        p += 1
    return list(out.values())


def candidatos(d=D):
    """Inmuebles del listado (páginas en d) con su id y, si con lo que dice el listado no sirve, el motivo."""
    out = []
    for x in parse_list(d):
        descarte = None
        if x["biz"] != "ARRIENDO" or x["city"] != "Cali":
            descarte = "no es arriendo en Cali (listado)"
        elif not cumple(dict(tipo=tipo_norm(x["tipo"]), habitaciones=x["beds"], canon=x["price"])):
            descarte = "no cumple criterios (listado)"
        out.append(dict(x, descarte=descarte))
    return out


def ficha(x, d=D):
    """Descarga (en d/det) y convierte la ficha de un candidato. Devuelve (registro, None) o (None, motivo)."""
    tipo = tipo_norm(x["tipo"])
    url = f"{BASE}/inmuebles/{x['slug']}"
    h = fetch(url, d / "det" / f"{x['id']}.html")
    if not h:
        return None, SIN_FICHA
    m = re.search(r'Descripci[oó]n:</div>\s*<p[^>]*>(.*?)</p>', h, re.S)
    desc = strip_tags(m.group(1)) if m else ""
    if es_temporal(desc):
        return None, "arriendo temporal"
    txt = strip_tags(re.sub(r"<style>.*?</style>|<script[^>]*>.*?</script>|<svg.*?</svg>", "", h, flags=re.S))
    mp = re.search(r"(\d+)\s*Parqueos", txt)
    mprice = re.search(r"ARRIENDO\s*:\s*\$\s*([\d.]+)", txt)
    canon = to_int(mprice.group(1)) if mprice else x["price"]
    mc = re.search(r'id="property-coords" data-lat="([^"]*)" data-lng="([^"]*)"', h)
    lat, lon = (mc.group(1), mc.group(2)) if mc else (x["lat"], x["lng"])
    fotos = sorted(set(re.findall(rf"https://s3-us-west-2\.amazonaws\.com/pictures\.domus\.la/inmobiliaria_\d+/{x['id']}_\d+_\d+\.\w+", h)),
                   key=lambda u: int(re.search(rf"/{x['id']}_(\d+)_", u).group(1)))
    madm = re.search(r"administraci[oó]n\s*(?:de)?\s*\$?\s*([\d.]{5,})", desc, re.I)
    r = record(
        portal="unisa.com.co", id=x["id"], url=url,
        titulo=f"{x['tipo'].title()} en arriendo - {x['barrio']}, Cali",
        tipo=tipo, canon=canon, administracion=to_int(madm.group(1)) if madm else None,
        admin_incluida=admin_incluida(desc), habitaciones=x["beds"], banos=x["banos"],
        area_m2=x["area"] or None, parqueaderos=to_int(mp.group(1)) if mp else None,
        estrato=None, barrio=x["barrio"], zona=None, direccion=None, lat=lat, lon=lon,
        fecha_publicacion=x["fecha"], fecha_actualizacion=None,
        fecha_fuente="campo 'published' del listado de unisa.com.co" if x["fecha"] else None,
        fotos=fotos, inmobiliaria="Unisa Inmobiliaria", telefono="+57 3186155207",
        descripcion=short(desc))
    return (r, None) if cumple(r) else (None, motivo_no_cumple(r))


def main():
    items = candidatos(D)
    print("listado total:", len(items))
    recs = []
    for x in items:
        if x["descarte"]:
            continue
        r, _ = ficha(x, D)
        if r:
            recs.append(r)
    save_part("unisa", recs)


if __name__ == "__main__":
    main()
