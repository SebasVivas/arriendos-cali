"""Clasificados El País - Finca Raíz (fincaraiz.elpais.com.co): listados de alquiler en Cali + ficha de cada aviso.

La ficha trae 'Publicado: dd/mm/aaaa', zona, barrio, alcobas, baños, área, estrato y teléfono.
Uso: python3 -I elpais.py
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import RAW, SIN_FICHA, fetch, record, cumple, motivo_no_cumple, tipo_norm, short, strip_tags, admin_incluida, zona_from_text, save_part, es_temporal, to_int  # noqa: E402

D = RAW / "elpais"
BASE = "https://fincaraiz.elpais.com.co"


def listado(tipo, d=D):
    out = {}
    p = 1
    while p <= 40:
        h = fetch(f"{BASE}/avisos/alquiler/{tipo}/cali" + (f"?page={p}" if p > 1 else ""), d / f"list_{tipo}_{p:02d}.html")
        if not h:
            break
        new = 0
        for a in re.findall(r'<article class="flexArticle">(.*?)</article>', h, re.S):
            mu = re.search(r'href="(https://fincaraiz\.elpais\.com\.co/aviso/[^"]+)"', a)
            if not mu:
                continue
            u = mu.group(1)
            if u in out:
                continue
            t = strip_tags(a)
            mc = re.search(r"(\w[\w ]*),\s*(\d+)\s*alcoba", t)
            mpz = re.search(r"\$\s*([\d.]+)", t)
            out[u] = dict(ciudad=(re.search(r"\n\s*([^\n,]+),\s*\d+\s*alcoba", "\n" + t) or [None, None])[1],
                          alcobas=to_int(mc.group(2)) if mc else None,
                          precio=to_int(mpz.group(1)) if mpz else None)
            new += 1
        if new == 0:
            break
        p += 1
    return out


_NOMBRES = {}


def nombre_inmob(slug, d=D):
    """Nombre del anunciante según el <h1> de su página en el portal (guardada en d/inmob); si no se puede leer, el slug."""
    if slug not in _NOMBRES:
        h = fetch(f"{BASE}/inmobiliarias/{slug}", d / "inmob" / f"{slug}.html") or ""
        m = re.search(r"<h1[^>]*>([^<]+)<", h)
        _NOMBRES[slug] = strip_tags(m.group(1)).strip() if m and m.group(1).strip() else slug
    return _NOMBRES[slug]


def campo(txt, label):
    m = re.search(rf"\n\s*{label}:\s*\n?\s*([^\n]+)", txt)
    return m.group(1).strip() if m else None


def candidatos(d=D, verbose=False):
    """Avisos de los listados de apartamentos y casas (páginas en d). Cada uno trae el id del portal y, si con lo que
    dice el listado ya se sabe que no sirve (otra ciudad, menos de 2 alcobas, precio fuera de rango), el motivo."""
    cands = {}
    for tipo in ("apartamentos", "casas"):
        lst = listado(tipo, d)
        if verbose:
            print(tipo, "en listado:", len(lst))
        for u, x in lst.items():
            descarte = None
            if x["ciudad"] and x["ciudad"].strip().lower() != "cali":
                descarte = "fuera de Cali (listado)"
            elif x["alcobas"] is not None and x["alcobas"] < 2:
                descarte = "menos de 2 alcobas (listado)"
            elif x["precio"] and not (1_200_000 <= x["precio"] <= 2_000_000):
                descarte = "precio fuera de rango (listado)"
            if u in cands and descarte:
                continue
            pid = re.search(r"-(?:vp|ag|[a-z]{2})(\d+)(?:-|$)", u)
            pid = pid.group(1) if pid else u.rsplit("-", 1)[-1]
            cands[u] = dict(x, id=pid, url=u, descarte=descarte)
    return list(cands.values())


def ficha(c, d=D):
    """Descarga (en d/det) y convierte la ficha de un candidato. Devuelve (registro, None) o (None, motivo)."""
    u, pid = c["url"], c["id"]
    h = fetch(u, d / "det" / f"{pid}.html")
    if not h:
        return None, SIN_FICHA
    cut = h.find("También te puede interesar")
    main_h = h[:cut] if cut > 0 else h
    txt = strip_tags(re.sub(r"<script.*?</script>|<style.*?</style>|<!--.*?-->", "", main_h, flags=re.S))
    if campo(txt, "Ciudad") and campo(txt, "Ciudad").lower() != "cali":
        return None, "fuera de Cali"
    mp = re.search(r"\$\s*([\d.]{7,})\s*\n\s*ID WEB", txt)
    canon = to_int(mp.group(1)) if mp else None
    mf = re.search(r"Publicado:\s*(\d{2})/(\d{2})/(\d{4})", txt)
    fecha = f"{mf.group(3)}-{mf.group(2)}-{mf.group(1)}" if mf else None
    ii = txt.find("Otras Características")
    jj = txt.find("CONTACTAR Y RECIBIR")
    bloque = txt[ii:jj] if ii > 0 and jj > ii else ""
    lines = [l.strip() for l in bloque.split("\n")[1:] if l.strip()]
    desc = max(lines, key=len) if lines else ""
    if len(desc) < 40:
        desc = ""
    feats = " ".join(l for l in lines if len(l) < 40)
    mj = re.search(r'"@type":"(?:Apartment|House|SingleFamilyResidence|Residence)","name":"([^"]+)"', h)
    titulo = mj.group(1) if mj else None
    if es_temporal((titulo or "") + " " + desc):
        return None, "arriendo temporal"
    adm_inc = admin_incluida(desc)
    if adm_inc is None and "Incluida Administración" in feats:
        adm_inc = True
    tipo_txt = "apartamento" if "/apartamentos-" in u else ("casa" if "/casas-" in u else u)
    mslug = re.search(r"-vp\d+-([a-z0-9]+)$", u, re.I)
    inmob = nombre_inmob(mslug.group(1), d) if mslug else None  # anunciante corporativo (slug en la URL); en avisos 'ag' no aparece
    # cada foto aparece en varios tamaños (sin prefijo = original, gallery_, normal_, small_...): se toma la mayor que esté en la página
    variantes = {}
    for pre, fid, ext in re.findall(r"https://cdn\.clasificados\.elpais\.com\.co/uploads/advices/images/([a-z]+_)?(\d+-\d+)\.(jpe?g|png|webp)", main_h):
        variantes.setdefault(fid, {})[pre] = f"https://cdn.clasificados.elpais.com.co/uploads/advices/images/{pre}{fid}.{ext}"
    fotos = []
    for fid, vs in variantes.items():
        for pre in ("", "gallery_", "normal_"):
            if pre in vs:
                fotos.append(vs[pre])
                break
    mtel = re.search(r"\n\s*(\d{7,10})\s*\n\s*Mostrar teléfono", txt)
    area = campo(txt, "Área")
    r = record(
        portal="fincaraiz.elpais.com.co", id=pid, url=u, titulo=titulo, tipo=tipo_norm(tipo_txt), canon=canon,
        administracion=None, admin_incluida=adm_inc,
        habitaciones=to_int(campo(txt, "No. de Alcobas")), banos=to_int(campo(txt, "No. de Baños")),
        area_m2=float(area.replace(".", "").replace(",", ".")) if area and re.search(r"\d", area) else None,
        parqueaderos=None, estrato=to_int(campo(txt, "Estrato")), barrio=campo(txt, "Barrio"),
        zona=zona_from_text(campo(txt, "Zona") or ""), direccion=None, lat=None, lon=None,
        fecha_publicacion=fecha, fecha_actualizacion=None,
        fecha_fuente="'Publicado: dd/mm/aaaa' en la ficha del aviso" if fecha else None,
        fotos=fotos, inmobiliaria=inmob, telefono=mtel.group(1) if mtel else None,
        descripcion=short(desc))
    return (r, None) if cumple(r) else (None, motivo_no_cumple(r))


def main():
    cands = [c for c in candidatos(D, verbose=True) if not c["descarte"]]
    print("candidatos:", len(cands))
    recs = []
    for c in cands:
        r, _ = ficha(c, D)
        if r:
            recs.append(r)
    save_part("elpais", recs)


if __name__ == "__main__":
    main()
