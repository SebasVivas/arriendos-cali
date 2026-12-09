"""Bienco (bienco.com.co): API JSON pública del sitio (/api/properties, plataforma Domus).

Uso: python3 -I bienco.py
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, SIN_FICHA, SIN_FORMATO, fetch, record, cumple, motivo_no_cumple, tipo_norm, short, admin_incluida, zona_from_text, save_part, es_temporal, to_int  # noqa: E402

D = RAW / "bienco"
API = "https://bienco.com.co/api/properties"


def listado(d=D):
    """Inmuebles en arriendo en Cali según la API (páginas guardadas en d)."""
    items = []
    page = 1
    while True:
        txt = fetch(f"{API}?city=76001&biz=1&perpage=50&page={page}", d / f"api_p{page}.json")
        if txt is None:
            raise RuntimeError(f"la API no respondió en la página {page} del listado")
        d_ = json.loads(txt)
        items += d_["data"]
        if page >= d_["last_page"]:
            break
        page += 1
    return items


def candidatos(d=D):
    """Avisos del listado con su id (codpro) y, si con los datos del listado ya no cumple, el motivo."""
    out = []
    for x in listado(d):
        pre = dict(tipo=tipo_norm(x.get("type")), habitaciones=to_int(x.get("bedrooms")),
                   canon=to_int(x.get("rent") or x.get("price")))
        descarte = None
        if not cumple(pre) or x.get("city_code") != 76001 or x.get("biz_code") != 1:
            descarte = "no cumple criterios (listado)"
        out.append(dict(id=str(x["codpro"]), item=x, descarte=descarte))
    return out


def ficha(c, d=D):
    """Descarga (en d/det) y convierte la ficha de un candidato. Devuelve (registro, None) o (None, motivo)."""
    x = c["item"]
    tipo = tipo_norm(x.get("type"))
    canon = to_int(x.get("rent") or x.get("price"))
    cod = x["codpro"]
    txt = fetch(f"{API}/{cod}", d / "det" / f"{cod}.json")
    if not txt:
        return None, SIN_FICHA
    try:
        det = json.loads(txt or "{}")
    except ValueError:
        return None, SIN_FORMATO
    if not det:
        return None, SIN_FORMATO
    if det.get("status_name", "Disponible") != "Disponible":
        return None, "no disponible"
    desc = det.get("description") or x.get("description") or ""
    if es_temporal(desc):
        return None, "arriendo temporal"
    adm = to_int(det.get("administration"))
    fotos = [i.get("imageurl") for i in det.get("images", []) if i.get("imageurl")]
    tel = None
    bo = det.get("branch_office") or []
    if bo and bo[0].get("phone"):
        tel = bo[0]["phone"]
    pub, fuente_pub = None, None
    for campo_f in ("published_at", "registry_date", "consignation_date"):
        v = (det.get(campo_f) or x.get(campo_f) or "")[:10]
        if re.fullmatch(r"20\d\d-\d\d-\d\d", v):
            pub, fuente_pub = v, campo_f
            break
    upd = (det.get("updated_at") or x.get("updated_at") or "")[:10]
    upd = upd if re.fullmatch(r"20\d\d-\d\d-\d\d", upd) else None
    r = record(
        portal="bienco.com.co", id=str(cod), url=f"https://bienco.com.co/inmuebles/{cod}",
        titulo=f"{(det.get('type') or '').title()} en arriendo en {det.get('neighborhood')}, Cali",
        tipo=tipo, canon=canon, administracion=adm if adm else None,
        admin_incluida=admin_incluida(desc),
        habitaciones=to_int(det.get("bedrooms")), banos=to_int(det.get("bathrooms")),
        area_m2=det.get("area_cons") or None, parqueaderos=to_int(det.get("parking")),
        estrato=to_int(det.get("stratum")) or None, barrio=det.get("neighborhood"),
        zona=zona_from_text(det.get("city_zone") or ""), direccion=det.get("address") or None,
        lat=det.get("latitude"), lon=det.get("longitude"),
        fecha_publicacion=pub, fecha_actualizacion=upd,
        fecha_fuente=(f"{fuente_pub} / updated_at del JSON de la API de bienco.com.co (/api/properties/{{cod}})"
                      if pub or upd else None),
        fotos=fotos, inmobiliaria="Bienco", telefono=tel, descripcion=short(desc))
    return (r, None) if cumple(r) else (None, motivo_no_cumple(r))


def main():
    cands = candidatos(D)
    print("listado Cali arriendo:", len(cands))
    recs = []
    for c in cands:
        if c["descarte"]:
            continue
        r, _ = ficha(c, D)
        if r:
            recs.append(r)
    save_part("bienco", recs)


if __name__ == "__main__":
    main()
