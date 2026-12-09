"""Recolector de avisos de arriendo en Cali desde las páginas públicas de Metrocuadrado.

Solo lee HTML público (listado server-side y página de detalle), igual que un visitante.
No usa la API interna de paginación: como el HTML del listado trae solo los primeros 50
resultados, el universo se parte en rebanadas de precio (y, si hace falta, habitaciones,
tipo y estrato) usando los filtros que el propio sitio expone en la URL, hasta que cada
rebanada tenga 50 o menos avisos.

Uso:
  python3 -I metrocuadrado.py listado   <dir_casas>
  python3 -I metrocuadrado.py detalle   <dir_casas>
  python3 -I metrocuadrado.py construir <dir_casas>

<dir_casas> es la carpeta que contiene raw/, data/ y scripts/.
"""
import json
import re
import subprocess
import sys
import time
from datetime import date
from pathlib import Path
from urllib.parse import urlencode

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
BASE = "https://www.metrocuadrado.com"
PRECIO_MIN, PRECIO_MAX = 1_200_000, 2_000_000
CUARTOS = ["2", "3", "4", "5"]  # el sitio devuelve 0 avisos con 6; 1 se excluye por criterio
PAGE_SIZE = 50
PAUSA = 1.1
HOY = date(2026, 12, 8)


# ----------------------------------------------------------------------------- utilidades
def descargar(url, destino):
    """Descarga con curl (UA de escritorio). Devuelve el código HTTP."""
    r = subprocess.run(
        ["curl", "-sL", "--compressed", "-A", UA, "-H", "Accept-Language: es-CO,es;q=0.9",
         "-o", str(destino), "-w", "%{http_code}", url],
        capture_output=True, text=True, timeout=60)
    time.sleep(PAUSA)
    try:
        return int(r.stdout.strip() or 0)
    except ValueError:
        return 0


def rsc_text(path):
    h = Path(path).read_text(encoding="utf-8", errors="replace")
    out = []
    for c in re.findall(r"self\.__next_f\.push\((\[.*?\])\)</script>", h, re.S):
        try:
            arr = json.loads(c)
        except json.JSONDecodeError:
            continue
        if len(arr) > 1 and isinstance(arr[1], str):
            out.append(arr[1])
    return "".join(out)


def initial_results(path):
    t = rsc_text(path)
    i = t.find('"initialResults":')
    if i < 0:
        return None
    obj, _ = json.JSONDecoder().raw_decode(t, i + len('"initialResults":'))
    return obj


def detail_data(path):
    t = rsc_text(path)
    i = t.find('{"data":{"propertyId"')
    if i < 0:
        return None
    obj, _ = json.JSONDecoder().raw_decode(t, i)
    return obj.get("data")


def punto_redondo(a, b):
    """Múltiplo del paso más grande que cae dentro de [a, b], el más cercano al centro."""
    centro = (a + b) / 2
    for paso in (500_000, 100_000, 50_000, 10_000, 5_000, 1_000, 100, 10, 1):
        primero = -(-a // paso) * paso
        if primero <= b:
            cands = range(primero, b + 1, paso)
            return min(cands, key=lambda x: abs(x - centro))
    return a


def url_listado(tipo_path, pmin, pmax, cuartos, estrato=None):
    q = [("search", "form"), ("leaseRange", pmin), ("leaseRange", pmax)]
    q += [("roomList", c) for c in cuartos]
    if estrato is not None:
        q.append(("stratumList", estrato))
    return f"{BASE}/{tipo_path}/arriendo/cali/?{urlencode(q)}"


# ----------------------------------------------------------------------------- fase 1: listado
def fase_listado(dir_casas):
    raw = dir_casas / "raw" / "metrocuadrado" / "listado"
    raw.mkdir(parents=True, exist_ok=True)
    log = []
    avisos = {}

    def consultar(tipo_path, pmin, pmax, cuartos, estrato=None):
        url = url_listado(tipo_path, pmin, pmax, cuartos, estrato)
        nombre = f"{tipo_path}_{pmin}-{pmax}_h{''.join(cuartos)}" + (f"_e{estrato}" if estrato else "") + ".html"
        destino = raw / nombre
        code = descargar(url, destino) if not destino.exists() else 200
        obj = initial_results(destino) if code == 200 else None
        if obj is None:
            log.append({"url": url, "http": code, "total": None, "n": None, "nota": "sin initialResults"})
            print("ERROR", code, url, flush=True)
            return None, None
        res = obj.get("results") or []
        total = obj.get("totalHits")
        log.append({"url": url, "archivo": nombre, "http": code, "total": total, "n": len(res)})
        print(f"{total:5d} {len(res):3d}  {tipo_path} {pmin}-{pmax} h{cuartos} e{estrato}", flush=True)
        return total, res

    def guardar(res, url):
        for r in res:
            mid = r.get("midinmueble")
            if mid and mid not in avisos:
                r = dict(r)
                r["_listado_url"] = url
                avisos[mid] = r

    def recorrer(tipo_path, pmin, pmax, cuartos, estrato=None, nivel=0):
        total, res = consultar(tipo_path, pmin, pmax, cuartos, estrato)
        if total is None:
            return
        if total <= PAGE_SIZE:
            if len(res) < total:
                log.append({"aviso": f"rebanada con total {total} pero solo {len(res)} resultados",
                            "tipo": tipo_path, "rango": [pmin, pmax], "cuartos": cuartos, "estrato": estrato})
            guardar(res, url_listado(tipo_path, pmin, pmax, cuartos, estrato))
            return
        # hay más de 50: partir
        if pmin < pmax:
            # Los cánones se agrupan en cifras redondas: se aísla la cifra más "redonda"
            # del rango como rebanada propia [m, m] y se recorre lo de cada lado.
            m = punto_redondo(pmin, pmax)
            if m > pmin:
                recorrer(tipo_path, pmin, m - 1, cuartos, estrato, nivel + 1)
            recorrer(tipo_path, m, m, cuartos, estrato, nivel + 1)
            if m < pmax:
                recorrer(tipo_path, m + 1, pmax, cuartos, estrato, nivel + 1)
        elif len(cuartos) > 1:
            for c in cuartos:
                recorrer(tipo_path, pmin, pmax, [c], estrato, nivel + 1)
        elif tipo_path == "apartamento-casa":
            for t in ("apartamento", "casa"):
                recorrer(t, pmin, pmax, cuartos, estrato, nivel + 1)
        elif estrato is None:
            for e in range(1, 7):
                recorrer(tipo_path, pmin, pmax, cuartos, e, nivel + 1)
        else:
            log.append({"aviso": "rebanada irreducible con más de 50 avisos; solo se leen 50",
                        "tipo": tipo_path, "rango": [pmin, pmax], "cuartos": cuartos, "estrato": estrato,
                        "total": total})
            guardar(res, url_listado(tipo_path, pmin, pmax, cuartos, estrato))

    total_ref, _ = consultar("apartamento-casa", PRECIO_MIN, PRECIO_MAX, CUARTOS)
    recorrer("apartamento-casa", PRECIO_MIN, PRECIO_MAX, CUARTOS)
    salida = {
        "total_referencia": total_ref,
        "unicos": len(avisos),
        "consultas": log,
        "avisos": list(avisos.values()),
    }
    (raw.parent / "listado_agregado.json").write_text(json.dumps(salida, ensure_ascii=False, indent=1), encoding="utf-8")
    print("total_referencia", total_ref, "unicos", len(avisos), "consultas", len([x for x in log if "url" in x]))


# ----------------------------------------------------------------------------- criterios
EXCLUIR_TEXTO = re.compile(
    r"por\s+d[ií]as|por\s+noche|temporada|vacacional|airbnb|renta\s+corta|rentas\s+cortas|estad[ií]a",
    re.I)


def es_candidato(r):
    motivos = []
    if (r.get("mtiponegocio") or "").lower() != "arriendo":
        motivos.append("negocio")
    if ((r.get("mciudad") or {}).get("nombre") or "").strip().lower() != "cali":
        motivos.append("ciudad")
    tipo = ((r.get("mtipoinmueble") or {}).get("nombre") or "").lower()
    if tipo not in ("apartamento", "casa", "apartaestudio"):
        motivos.append(f"tipo:{tipo}")
    try:
        cuartos = int(r.get("mnrocuartos"))
    except (TypeError, ValueError):
        cuartos = None
    if cuartos is None or cuartos < 2:
        motivos.append("cuartos")
    canon = r.get("mvalorarriendo")
    if not isinstance(canon, (int, float)) or not (PRECIO_MIN <= canon <= PRECIO_MAX):
        motivos.append("canon")
    tags = json.dumps(r.get("ptags") or "", ensure_ascii=False)
    if re.search(r"rentas?\s+cortas?", tags, re.I):
        motivos.append("tag rentas cortas")
    texto = f"{r.get('title') or ''} {r.get('comment') or ''}"
    if EXCLUIR_TEXTO.search(texto):
        motivos.append("texto:" + EXCLUIR_TEXTO.search(texto).group(0))
    return motivos


# ----------------------------------------------------------------------------- fase 2: detalle
def fase_detalle(dir_casas):
    base = dir_casas / "raw" / "metrocuadrado"
    agg = json.loads((base / "listado_agregado.json").read_text(encoding="utf-8"))
    raw = base / "detalle"
    raw.mkdir(parents=True, exist_ok=True)
    estado = {}
    cand = [r for r in agg["avisos"] if not es_candidato(r) or
            all(m.startswith("texto:") for m in es_candidato(r))]  # los de texto dudoso también se revisan
    print("candidatos a detalle:", len(cand), flush=True)
    for k, r in enumerate(cand, 1):
        mid = r["midinmueble"]
        destino = raw / f"{mid}.html"
        if destino.exists() and destino.stat().st_size > 5000:
            estado[mid] = {"http": 200, "cache": True}
            continue
        link = r.get("link") or (r.get("data") or {}).get("murldetalle")
        url = BASE + link if link.startswith("/") else link
        code = descargar(url, destino)
        ok = code == 200 and detail_data(destino) is not None
        estado[mid] = {"http": code, "url": url, "data": ok}
        print(f"{k}/{len(cand)} {code} {'ok' if ok else 'SIN DATA'} {mid}", flush=True)
    (base / "detalle_estado.json").write_text(json.dumps(estado, ensure_ascii=False, indent=1), encoding="utf-8")


# ----------------------------------------------------------------------------- fase 3: construir
def a_int(v):
    if v is None or v == "":
        return None
    try:
        return int(float(str(v).replace(",", ".")))
    except ValueError:
        return None


def iso_fecha(s):
    m = re.match(r"(\d{4}-\d{2}-\d{2})", s or "")
    return m.group(1) if m else None


ZONAS = {"sur": "sur", "norte": "norte", "oeste": "oeste", "oriente": "oriente", "centro": "centro"}


def fase_construir(dir_casas):
    base = dir_casas / "raw" / "metrocuadrado"
    agg = json.loads((base / "listado_agregado.json").read_text(encoding="utf-8"))
    salida, excluidos, descartes = [], [], []
    for r in agg["avisos"]:
        motivos = es_candidato(r)
        mid = r["midinmueble"]
        if motivos:
            excluidos.append({"id": mid, "motivos": motivos, "titulo": r.get("title"),
                              "canon": r.get("mvalorarriendo"), "cuartos": r.get("mnrocuartos"),
                              "ciudad": (r.get("mciudad") or {}).get("nombre")})
            continue
        det_path = base / "detalle" / f"{mid}.html"
        d = detail_data(det_path) if det_path.exists() else None
        d = d or {}
        detail = d.get("detail") or {}

        tipo = ((d.get("propertyType") or r.get("mtipoinmueble") or {}).get("nombre") or "").lower()
        tipo = tipo if tipo in ("apartamento", "casa", "apartaestudio") else "otro"
        canon = a_int(d.get("rentPrice")) or a_int(r.get("mvalorarriendo"))
        admin = a_int(detail.get("adminPrice"))
        if admin == 0:
            admin = None
        total = a_int(d.get("rentTotalPrice"))
        texto = f"{d.get('comment') or r.get('comment') or ''}"
        # rentTotalPrice siempre viene igual a rentPrice (aun con adminPrice), así que no sirve
        # para saber si el canon incluye la administración: solo se usa lo que diga el texto.
        admin_incl = None
        si_incl = re.search(
            r"incluy\w*\b[^.]{0,80}?administraci|"
            r"incluid[ao]\b[^.]{0,80}?administraci|"
            r"administraci[oó]n\s+(?:ya\s+)?incluid|"
            r"con\s+(?:la\s+)?administraci[oó]n\s+(?:ya\s+)?incluid|"
            r"valor\s+de\s+la\s+administraci[oó]n\s+ya\s+incluid",
            texto, re.I)
        no_incl = re.search(r"no\s+incluye\s+(?:la\s+)?administraci|m[aá]s\s+administraci|\+\s*administraci",
                            texto, re.I)
        if si_incl and not no_incl:
            admin_incl = True
            if admin:
                # El portal trae la administración aparte: si el texto cita canon+admin como
                # valor con admin incluida, el canon del portal es neto (no la incluye).
                cifras = {a_int(re.sub(r"[.,\s]", "", x)) for x in re.findall(r"\d{1,3}(?:[.,\s]\d{3})+", texto)}
                admin_incl = False if (canon + admin) in cifras else None
        elif no_incl and not si_incl:
            admin_incl = False
        # Administración del portal claramente errónea (igual o mayor al canon, o irrisoria)
        admin_descartada = None
        if admin and ((canon and admin >= canon) or admin < 30_000):
            admin_descartada, admin = admin, None

        fotos = []
        for im in d.get("images") or []:
            u = im.get("image")
            if u and u not in fotos:
                fotos.append(u)
        if not fotos:
            for g in r.get("mgaleriainmueble") or []:
                fotos.append(f"https://multimedia.metrocuadrado.com/{mid}/{g}_x.jpg")

        coords = d.get("coordinates") or {}
        lat = coords.get("lat")
        lon = coords.get("lon")
        # Coordenadas 0,0 o fuera del municipio de Cali son geocodificación errada del portal
        coords_descartadas = None
        try:
            if not (3.25 <= float(lat) <= 3.56 and -76.75 <= float(lon) <= -76.40):
                coords_descartadas, lat, lon = (lat, lon), None, None
        except (TypeError, ValueError):
            lat = lon = None

        # Fechas: ni el listado ni el detalle públicos traen fecha de publicación.
        # Los únicos datos fechados son eventos del aviso: etiquetas que el anunciante
        # activa (ptags[].fecha_inicio, p. ej. "Bajó de precio") e impulsos pagados
        # (packages.nitro.startDate). Se toma el más reciente como fecha_actualizacion.
        fecha_pub = None
        eventos = []
        for tg in r.get("ptags") or []:
            f = iso_fecha(tg.get("fecha_inicio"))
            if f:
                eventos.append((f, f"listado ptags.fecha_inicio de la etiqueta '{tg.get('nombre')}'"))
        nitro = ((r.get("packages") or {}).get("nitro") or {})
        f = iso_fecha(nitro.get("startDate"))
        if f:
            eventos.append((f, "listado packages.nitro.startDate (inicio de impulso pagado Nitro)"))
        fecha_act, fuente = (max(eventos) if eventos else (None, None))
        if fuente:
            fuente += "; no es fecha de publicación (el sitio no la muestra)"

        empresa = d.get("companyName") or None
        owner = (r.get("OwnerType") or "").lower()
        if owner in ("persona natural", "particular", "propietario"):
            empresa = "particular"
        if empresa:
            empresa = empresa.strip()

        # El teléfono del estado embebido (contactPhone) va detrás del botón "Llamar" con
        # signwall (registro), así que no cuenta como público. Solo se toma si el
        # anunciante lo escribió en la descripción visible.
        mt = re.search(r"(?<!\d)(?:\+?57[\s.-]?)?(3\d{2})[\s.-]?(\d{3})[\s.-]?(\d{4})(?!\d)", texto)
        tel = "".join(mt.groups()) if mt else None

        zona_raw = ((r.get("mzona") or {}).get("nombre") or d.get("zone") or "")
        zona = ZONAS.get(str(zona_raw).strip().lower()) if zona_raw else None

        barrio = d.get("commonNeighborhood") or r.get("mnombrecomunbarrio") or r.get("mbarrio") or None
        url = d.get("link") or (BASE + r["link"])
        descripcion = re.sub(r"\s+", " ", texto).strip()
        if len(descripcion) > 400:
            descripcion = descripcion[:397].rstrip() + "..."

        salida.append({
            "portal": "metrocuadrado",
            "id": mid,
            "url": url,
            "titulo": d.get("title") or r.get("title"),
            "tipo": tipo,
            "canon": canon,
            "administracion": admin,
            "admin_incluida": admin_incl,
            "habitaciones": a_int(d.get("rooms")) or a_int(r.get("mnrocuartos")),
            "banos": a_int(d.get("bathrooms")) if d.get("bathrooms") not in (None, "") else a_int(r.get("mnrobanos")),
            # area = área privada; areac = construida (a veces mal digitada): se prefiere la privada
            "area_m2": (d.get("area") or d.get("areac") or r.get("marea") or r.get("mareac")) or None,
            "parqueaderos": a_int(d.get("garages")) if d.get("garages") not in (None, "") else a_int(r.get("mnrogarajes")),
            "estrato": a_int(d.get("stratum")) or a_int(r.get("estrato")),
            "barrio": barrio,
            "zona": zona,
            "direccion": None,
            "lat": float(lat) if lat not in (None, "") else None,
            "lon": float(lon) if lon not in (None, "") else None,
            "fecha_publicacion": fecha_pub,
            "fecha_actualizacion": fecha_act,
            "fecha_fuente": fuente,
            "fotos": fotos,
            "inmobiliaria": empresa,
            "telefono": tel,
            "descripcion": descripcion or None,
            "_detalle_leido": bool(d),
        })
        if admin_descartada or coords_descartadas:
            descartes.append({"id": mid, "admin_descartada": admin_descartada,
                              "coords_descartadas": coords_descartadas})
    out = dir_casas / "data" / "metrocuadrado.json"
    sin_detalle = [s["id"] for s in salida if not s["_detalle_leido"]]
    for s in salida:
        del s["_detalle_leido"]
    out.write_text(json.dumps(salida, ensure_ascii=False, indent=1), encoding="utf-8")
    (base / "excluidos.json").write_text(json.dumps(excluidos, ensure_ascii=False, indent=1), encoding="utf-8")
    (base / "datos_descartados.json").write_text(json.dumps(descartes, ensure_ascii=False, indent=1), encoding="utf-8")
    print("datos descartados (admin o coords erradas):", len(descartes))
    fechas = sorted(x["fecha_actualizacion"] for x in salida if x["fecha_actualizacion"])
    print("guardados", len(salida), "excluidos", len(excluidos), "sin detalle", len(sin_detalle))
    print("con fecha_publicacion", sum(1 for x in salida if x["fecha_publicacion"]),
          "con fecha_actualizacion", len(fechas), (fechas[0], fechas[-1]) if fechas else None)
    if sin_detalle:
        print("sin detalle:", sin_detalle)


if __name__ == "__main__":
    fase, dir_casas = sys.argv[1], Path(sys.argv[2]).resolve()
    {"listado": fase_listado, "detalle": fase_detalle, "construir": fase_construir}[fase](dir_casas)
