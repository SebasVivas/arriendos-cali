"""Bienco (bienco.com.co): API JSON pública del sitio (/api/properties, plataforma Domus).

Uso: python3 -I bienco.py
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, fetch, record, cumple, tipo_norm, short, admin_incluida, zona_from_text, save_part, es_temporal, to_int  # noqa: E402

D = RAW / "bienco"
API = "https://bienco.com.co/api/properties"


def main():
    items = []
    page = 1
    while True:
        txt = fetch(f"{API}?city=76001&biz=1&perpage=50&page={page}", D / f"api_p{page}.json")
        d = json.loads(txt)
        items += d["data"]
        if page >= d["last_page"]:
            break
        page += 1
    print("listado Cali arriendo:", len(items))
    recs = []
    for x in items:
        tipo = tipo_norm(x.get("type"))
        canon = to_int(x.get("rent") or x.get("price"))
        pre = dict(tipo=tipo, habitaciones=to_int(x.get("bedrooms")), canon=canon)
        if not cumple(pre) or x.get("city_code") != 76001 or x.get("biz_code") != 1:
            continue
        cod = x["codpro"]
        det = json.loads(fetch(f"{API}/{cod}", D / "det" / f"{cod}.json") or "{}")
        if not det or det.get("status_name", "Disponible") != "Disponible":
            continue
        desc = det.get("description") or x.get("description") or ""
        if es_temporal(desc):
            continue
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
        if cumple(r):
            recs.append(r)
    save_part("bienco", recs)


if __name__ == "__main__":
    main()
