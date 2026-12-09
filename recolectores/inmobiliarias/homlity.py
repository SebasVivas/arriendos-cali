"""Sitios WordPress con el plugin Homlity/Codwelt sobre Domus (URLs /inmuebles/g/arriendo/c/cali/ y /inmueble/slug_ID).

Cada ficha trae el objeto window.VISUALINMUEBLE_INMUEBLE con todos los datos.
Uso: python3 -I homlity.py dominio "Nombre inmobiliaria" [dominio "Nombre" ...]
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, fetch, record, cumple, tipo_norm, short, admin_incluida, save_part, es_temporal, to_int  # noqa: E402


def crawl(dom, d):
    urls = {}
    for path in ("/inmuebles/g/arriendo/c/cali/", "/inmuebles/g/arriendo/"):
        p = 1
        while p <= 40:
            h = fetch(f"https://{dom}{path}?pagina={p}", d / f"list{path.strip('/').replace('/', '_')}_{p:02d}.html")
            if not h:
                break
            arts = re.findall(r'<article itemprop="itemListElement".*?</article>', h, re.S)
            new = 0
            for a in arts:
                mu = re.search(r'itemprop="url" content="([^"]+/inmueble/[^"]+)"', a)
                if not mu:
                    continue
                u = mu.group(1)
                if u in urls:
                    continue
                props = re.findall(r'itemprop="(\w+)"\s+content="([^"]*)"', a)
                pr = dict()
                for k, v in props:
                    pr.setdefault(k, []).append(v)
                fs = pr.get("floorSize", [])
                urls[u] = dict(price=to_int((pr.get("price") or [None])[0]),
                               beds=to_int(fs[1]) if len(fs) > 1 else None,
                               city=(pr.get("addressLocality") or [None])[0])
                new += 1
            if new == 0:
                break
            p += 1
        if urls:
            break
    return urls


def main(pairs):
    for dom, nombre in pairs:
        d = RAW / dom.replace(".", "_")
        urls = crawl(dom, d)
        print(dom, "avisos en listado:", len(urls))
        recs = []
        for u, x in urls.items():
            slug = u.rstrip("/").rsplit("/", 1)[-1]
            if "-en-arriendo" not in slug or not re.match(r"(apartamento|casa|apartaestudio)", slug):
                continue
            if x["city"] and x["city"].strip().lower() != "cali":
                continue
            if x["price"] and not (1_200_000 <= x["price"] <= 2_000_000):
                continue
            if x["beds"] is not None and x["beds"] < 2:
                continue
            pid = slug.rsplit("_", 1)[-1]
            h = fetch(u, d / "det" / f"{pid}.html")
            if not h:
                continue
            m = re.search(r"window\.VISUALINMUEBLE_INMUEBLE\s*=\s*(\{.*?\});\s*\n", h, re.S)
            if not m:
                continue
            j = json.loads(m.group(1))
            if j.get("retirado"):
                continue
            if not (j.get("gestion") or {}).get("esArriendo"):
                continue
            if (j.get("ciudad") or {}).get("nombre", "").strip().lower() != "cali":
                continue
            desc = j.get("descripcion") or ""
            if es_temporal(desc):
                continue
            tipo = tipo_norm((j.get("tipo_inmueble") or {}).get("nombre_singular") or slug)
            adm = to_int(j.get("valor_admin"))
            fotos = [i["url"] for i in sorted(j.get("imagenes") or [], key=lambda i: i.get("posicion") or 0)
                     if i.get("tipo") == "imagen" and i.get("url")]
            ase = j.get("asesor") or {}
            r = record(
                portal=dom, id=str(j.get("codigo")), url=u, titulo=j.get("nombre"), tipo=tipo,
                canon=to_int(j.get("valor_canon")), administracion=adm or None,
                admin_incluida=admin_incluida(desc), habitaciones=to_int(j.get("n_alcobas")),
                banos=to_int(j.get("n_baños")), area_m2=j.get("area_construida") or None,
                parqueaderos=to_int(j.get("n_garajes")), estrato=to_int(j.get("n_estrato")) or None,
                barrio=(j.get("barrio") or {}).get("nombre"), zona=None, direccion=None,
                lat=j.get("latitud"), lon=j.get("longitud"),
                fecha_publicacion=None, fecha_actualizacion=None, fecha_fuente=None,
                fotos=fotos, inmobiliaria=nombre, telefono=ase.get("telefono") or None,
                descripcion=short(desc))
            if cumple(r):
                recs.append(r)
        save_part(dom.replace(".", "_"), recs)


if __name__ == "__main__":
    a = sys.argv[1:]
    main(list(zip(a[0::2], a[1::2])))
