"""puntopropiedad.com (portal de Lifull/Proppit): listado filtrado por habitaciones y precio en Cali + ficha.

La ficha no muestra fecha de publicación.
Uso: python3 -I puntopropiedad.py
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, SIN_FICHA, SIN_FORMATO, fetch, record, cumple, motivo_no_cumple, tipo_norm, short, strip_tags, admin_incluida, zona_from_text, save_part, es_temporal, to_int  # noqa: E402

D = RAW / "puntopropiedad"
BASE = "https://www.puntopropiedad.com"


def fotos_resem(h):
    """Fotos de la galería (data-lazy de img.resemmedia.com); la clave base64 trae properties/<id>/<foto>."""
    import base64, json
    from collections import Counter
    items = []
    for tok in re.findall(r'(?:data-lazy|src|href)="https://img\.resemmedia\.com/(eyJ[A-Za-z0-9+/=_-]+)', h):
        try:
            d = json.loads(base64.b64decode(tok + "=" * (-len(tok) % 4)))
        except Exception:
            continue
        k = d.get("key", "")
        w = ((d.get("edits") or {}).get("resize") or {}).get("width") or 0
        if (k.startswith("properties/") or k.startswith("ingester/")) and w >= 700:
            items.append((k.split("/")[1], k, "https://img.resemmedia.com/" + tok))
    if not items:
        return []
    main = Counter(i[0] for i in items).most_common(1)[0][0]
    out, seen = [], set()
    for folder, k, u in items:
        if folder == main and k not in seen:
            seen.add(k)
            out.append(u)
    return out


def listado(d=D):
    """Rutas /inmueble/<id> del listado filtrado (habitaciones y precio en la URL); las páginas se guardan en d."""
    urls = []
    for tipo in ("apartamentos", "casas"):
        for hab in (2, 3, 4, 5):
            f = f"f_{hab}-habitaciones,1200000-2000000-precio"
            p = 1
            while p <= 30:
                u = f"{BASE}/arriendo/{tipo}/cali/{f}" + (f"/p_{p}" if p > 1 else "")
                h = fetch(u, d / f"list_{tipo}_{hab}_{p:02d}.html")
                if not h:
                    break
                new = 0
                for l in re.findall(r'href="(/inmueble/[0-9a-f-]+)"', h):
                    if l not in urls:
                        urls.append(l)
                        new += 1
                if new == 0 or f"/p_{p + 1}" not in h:
                    break
                p += 1
    return urls


def candidatos(d=D):
    """Avisos del listado: id del portal y ruta de la ficha. El listado ya viene filtrado, no hay descarte previo."""
    return [dict(id=l.rsplit("/", 1)[-1], ruta=l, descarte=None) for l in listado(d)]


def ficha(c, d=D):
    """Descarga (en d/det) y convierte la ficha de un candidato. Devuelve (registro, None) o (None, motivo)."""
    l, pid = c["ruta"], c["id"]
    h = fetch(BASE + l, d / "det" / f"{pid}.html")
    if not h:
        return None, SIN_FICHA
    txt = strip_tags(re.sub(r"<script.*?</script>|<style.*?</style>", "", h, flags=re.S))
    mb = re.search(r"\n\s*(Apartamentos|Casas|Apartaestudios)\s+en\s+Arriendo\s*\n(.*?)\n\s*(?:Apartamento|Casa|Apartaestudio)[^\n]* en arriendo", txt, re.S)
    if not mb:
        return None, SIN_FORMATO
    crumbs = [c.strip() for c in mb.group(2).split("\n") if c.strip()]
    if "Cali" not in crumbs:
        return None, "fuera de Cali"
    ci = crumbs.index("Cali")
    rest = crumbs[ci + 1:]
    zona = zona_from_text(rest[0]) if rest else None
    barrio = rest[-1] if rest and (len(rest) > 1 or zona is None) else None
    mt = re.search(r"\n\s*((?:Apartamento|Casa|Apartaestudio)[^\n]* en arriendo[^\n]*)\n\s*([\d.]+)\s*COP\$", txt)
    if not mt:
        return None, SIN_FORMATO
    titulo = mt.group(1).strip()
    canon = to_int(mt.group(2))
    seg = txt[mt.end(): mt.end() + 200]
    mh = re.search(r"(\d+)\s*Habitaci", seg)
    mbn = re.search(r"(\d+)\s*Baño", seg)
    ma = re.search(r"(\d+)\s*m2", seg)
    # descripción: bloque tras la dirección en la segunda aparición del precio
    i2 = txt.find("Anunciante Premium")
    mi = re.search(r"Contactar por WhatsApp\s*\n\s*([^\n]+)\n", txt)
    inmob = mi.group(1).strip() if mi else None
    if inmob in ("Anunciante Premium", "Ver teléfono"):
        inmob = None
    c1 = txt.find("COP$")
    c2 = txt.find("COP$", c1 + 4) if c1 >= 0 else -1
    md = re.search(r"COP\$[^\n]*\n(?:[^\n]*(?:m2|Habitaci|Baño)[^\n]*\n)*[^\n]*(?:valle del cauca|colombia)[^\n]*\n(.*?)(?:\s*Mostrar\s*\n|\n\s*Características)",
                   txt[c2:] if c2 > 0 else "", re.S | re.I)
    desc = md.group(1) if md else ""
    if es_temporal(titulo + " " + desc):
        return None, "arriendo temporal"
    me = re.search(r"\n\s*Estrato:\s*(\d)", txt)
    fotos = fotos_resem(h)
    tipo = tipo_norm(titulo.split(" en ")[0])
    r = record(
        portal="puntopropiedad.com", id=pid, url=BASE + l, titulo=titulo, tipo=tipo, canon=canon,
        administracion=None, admin_incluida=admin_incluida(desc),
        habitaciones=to_int(mh.group(1)) if mh else None, banos=to_int(mbn.group(1)) if mbn else None,
        area_m2=to_int(ma.group(1)) if ma else None, parqueaderos=None,
        estrato=to_int(me.group(1)) if me else None, barrio=barrio, zona=zona,
        direccion=titulo.split(" en arriendo ", 1)[-1] if " en arriendo " in titulo else None,
        lat=None, lon=None, fecha_publicacion=None, fecha_actualizacion=None, fecha_fuente=None,
        fotos=fotos, inmobiliaria=inmob, telefono=None, descripcion=short(desc))
    return (r, None) if cumple(r) else (None, motivo_no_cumple(r))


def main():
    cands = candidatos(D)
    print("fichas candidatas:", len(cands))
    recs = []
    for c in cands:
        r, _ = ficha(c, D)
        if r:
            recs.append(r)
    save_part("puntopropiedad", recs)


if __name__ == "__main__":
    main()
