"""Sitios de inmobiliarias hechos con Wasi (wasi.co): listado /search?...for_rent... + ficha /slug/ID.

Uso: python3 -I wasi.py dominio "Nombre inmobiliaria" [dominio "Nombre" ...]
"""
import base64
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, SIN_FICHA, SIN_FORMATO, fetch, record, cumple, motivo_no_cumple, tipo_norm, short, strip_tags, admin_incluida, zona_from_text, save_part, es_temporal, to_int  # noqa: E402

SEARCH = ("/search?business_type%5B0%5D=for_rent&order_by=created_at&order=desc&page={p}"
          "&for_sale=0&for_rent=1&for_temporary_rent=0&for_transfer=0&lax_business_type=1")


def crawl(dom, d):
    links = {}
    p = 1
    while p <= 60:
        h = fetch(f"https://{dom}" + SEARCH.format(p=p), d / f"search_{p:02d}.html")
        if not h:
            break
        new = 0
        for u in re.findall(r'href="(https?://[^"]+/([a-z0-9-]+)/(\d{6,9}))"', h):
            url, slug, pid = u
            if "-alquiler-" not in slug or pid in links:
                continue
            links[pid] = (url.replace("http://", "https://"), slug)
            new += 1
        if new == 0:
            break
        p += 1
    return links


def images(h):
    out, seen = [], set()
    for tok in re.findall(r"https://image\.wasi\.co/(eyJ[A-Za-z0-9+/=_-]+)", h):
        try:
            d = json.loads(base64.b64decode(tok + "=" * (-len(tok) % 4)))
        except Exception:
            continue
        w = ((d.get("edits") or {}).get("resize") or {}).get("width")
        k = d.get("key", "")
        if w and w >= 800 and k.startswith("inmuebles/") and k not in seen:
            seen.add(k)
            out.append("https://image.wasi.co/" + tok)
    return out


def detalles(txt):
    i = txt.find("Detalles del inmueble")
    j = txt.find("Características", i)
    blk = txt[i:j if j > 0 else i + 1500]
    out = {}
    for m in re.finditer(r"\n([^\n:]{2,40}):\s*\n?\s*([^\n]+)", blk):
        out[m.group(1).strip()] = m.group(2).strip()
    return out


def candidatos(dom, d):
    """Alquileres del listado de dom (páginas en d) con su id y, si por la URL ya se sabe que no sirve, el motivo."""
    out = []
    for pid, (url, slug) in crawl(dom, d).items():
        descarte = None
        if not re.match(r"(apartamento|casa|apartaestudio)-alquiler-", slug) or not slug.endswith("-cali"):
            descarte = "no es casa/apartamento en Cali (URL)"
        out.append(dict(id=pid, url=url, slug=slug, dom=dom, descarte=descarte))
    return out


def ficha(c, d, nombre):
    """Descarga (en d/det) y convierte la ficha de un candidato. Devuelve (registro, None) o (None, motivo)."""
    pid, url, slug, dom = c["id"], c["url"], c["slug"], c["dom"]
    h = fetch(url, d / "det" / f"{pid}.html")
    if not h:
        return None, SIN_FICHA
    clean = re.sub(r"<style.*?</style>|<script.*?</script>|<svg.*?</svg>", "", h, flags=re.S)
    txt = strip_tags(clean)
    det = detalles(txt)
    if "Detalles del inmueble" not in txt:
        return None, SIN_FORMATO
    if det.get("Ciudad", "").strip().lower() != "cali":
        return None, "fuera de Cali"
    if "alquiler" not in det.get("Tipo de negocio", "").lower():
        return None, "no es alquiler"
    if re.search(r"\bAlquilad[oa]\b", txt[:txt.find("Detalles del inmueble")] if "Detalles del inmueble" in txt else txt):
        return None, "ya alquilado"
    mp = re.search(r"Precio de alquiler\s*\$\s*([\d.,]+)", txt)
    canon = to_int(mp.group(1)) if mp else None
    ma = re.search(r"(?:Precio de )?[Aa]dministraci[oó]n:?\s*\$\s*([\d.,]+)", txt)
    mt = re.search(r"<h1[^>]*>(.*?)</h1>", clean, re.S)
    titulo = strip_tags(mt.group(1)) if mt else None
    md = re.search(r"Descripción Adicional\s*:?\s*(.*?)(?:\n\s*Mapa|\n\s*Ver Ubicación|$)", txt, re.S)
    desc = md.group(1) if md else ""
    if es_temporal((titulo or "") + " " + desc):
        return None, "arriendo temporal"
    zb = det.get("Zona / barrio", "")
    barrio = zb.split(",")[-1].strip() if zb else None
    area = det.get("Área Construida") or det.get("Área Privada") or det.get("Área Total")
    mlat = re.search(r'"latitude"\s*:\s*"?(-?\d+\.\d+)', h)
    mlon = re.search(r'"longitude"\s*:\s*"?(-?\d+\.\d+)', h)
    mtel = re.search(r'href="tel:([^"]+)"', h)
    r = record(
        portal=dom, id=pid, url=url, titulo=titulo,
        tipo=tipo_norm(det.get("Tipo de inmueble") or slug), canon=canon,
        administracion=to_int(ma.group(1)) if ma else None,
        admin_incluida=admin_incluida((titulo or "") + " " + desc),
        habitaciones=to_int(det.get("Alcobas") or det.get("Habitaciones")),
        banos=to_int(det.get("Baños")),
        area_m2=float(re.sub(r"[^\d.]", "", area.replace(",", "."))) if area and re.search(r"\d", area) else None,
        parqueaderos=to_int(det.get("Garaje") or det.get("Parqueaderos")),
        estrato=to_int(det.get("Estrato")), barrio=barrio, zona=zona_from_text(zb),
        direccion=None, lat=mlat.group(1) if mlat else None, lon=mlon.group(1) if mlon else None,
        fecha_publicacion=None, fecha_actualizacion=None, fecha_fuente=None,
        fotos=images(h), inmobiliaria=nombre, telefono=mtel.group(1) if mtel else None,
        descripcion=short(desc))
    return (r, None) if cumple(r) else (None, motivo_no_cumple(r))


def main(pairs):
    for dom, nombre in pairs:
        d = RAW / dom.replace(".", "_")
        cands = candidatos(dom, d)
        print(dom, "alquileres en listado:", len(cands))
        recs = []
        for c in cands:
            if c["descarte"]:
                continue
            r, _ = ficha(c, d, nombre)
            if r:
                recs.append(r)
        save_part(dom.replace(".", "_"), recs)


if __name__ == "__main__":
    a = sys.argv[1:]
    main(list(zip(a[0::2], a[1::2])))
