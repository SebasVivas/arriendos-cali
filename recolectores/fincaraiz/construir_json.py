"""Construye data/fincaraiz.json a partir de las páginas de listado descargadas.

Uso: python3 -I construir_json.py <salida.json> <carpeta_listado> [<carpeta_listado> ...] [--revisar]

Fuente: el JSON __NEXT_DATA__ de cada página de listado (el objeto de cada aviso en el
listado es idéntico al del detalle, así que no hace falta entrar al detalle).
Criterios (ESQUEMA.md): Cali, arriendo, casa/apartamento (o apartaestudio con 2+ hab),
habitaciones >= 2, canon (price.amount) entre 1.200.000 y 2.000.000 inclusive.
"""
import collections
import json
import re
import sys
from pathlib import Path

SITIO = "https://www.fincaraiz.com.co"
CANON_MIN, CANON_MAX = 1_200_000, 2_000_000
FECHA_FUENTE = "created_at del JSON __NEXT_DATA__ del listado"

# Decisiones manuales para avisos cuya ciudad viene ambigua en el portal (lista con 2 ciudades).
CIUDAD_MANUAL = {
    194672887: (True, "Brisas de los Álamos, Av. 2C # 71 Norte: Cali norte (el portal añade Yumbo por barrios vecinos)"),
    194549421: (True, "Cra 108 # 42-17, conjunto Teka, Bochalema: Cali sur (coordenadas del portal erróneas)"),
    194457574: (False, "Ciudad Guabinas (Jaramillo Mora), lat 3.558: municipio de Yumbo"),
}

# Avisos con habitaciones = 0 en la ficha pero con el número explícito en la descripción.
FICHA_MANUAL = {
    194396545: {"habitaciones": 3, "banos": 2, "nota": "descripción: '3 cómodas habitaciones y dos baños'"},
    193245183: {"habitaciones": 2, "banos": 2, "nota": "descripción: 'dos habitaciones ... baño social y baño privado'"},
}

ZONA_MAP = {
    "sur": "sur",
    "zona norte": "norte",
    "norte": "norte",
    "zona oriente": "oriente",
    "oriente": "oriente",
    "centro": "centro",
    "zona oeste": "oeste",
    "occidente": "oeste",
    "oeste": "oeste",
}

EMOJI_RE = re.compile(
    "[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U00002B00-\U00002BFF\U0000FE0F\U0000200D\U000020E3]"
)
TEL_RE = re.compile(r"(?<![\d])(?:\+?57[\s.-]?)?(3\d{2}|60\d)[\s.-]?(\d{3})[\s.-]?(\d{4})(?![\d])")
ADMIN_NO_RE = re.compile(
    r"no\s+incluye\s+(?:la\s+|el\s+valor\s+de\s+la\s+)?(?:admin|admon|adm\b)"
    r"|(?:admin\w*|admon\w*)\.?\s+no\s+(?:est[aá]\s+)?incluid"
    r"|(?:\+|m[aá]s)\s*(?:la\s+)?(?:admin|admon)\w*"
    r"|sin\s+incluir\s+(?:la\s+)?(?:admin|admon)",
    re.I,
)
ADMIN_SI_RE = re.compile(
    r"(?:admin\w*|admon\w*|adm)\.?\)?\s*(?:est[aá]\s+)?inclu[ií]d[ao]"
    r"|incluye\w*\s+(?:la\s+|el\s+valor\s+de\s+la\s+)?(?:cuota\s+de\s+(?:la\s+)?)?(?:admin|admon|adm\b)"
    r"|\binc\.?\s+(?:admin|admon)"
    r"|inclu[ií]d[ao]\s+(?:la\s+)?(?:admin|admon)"
    r"|con\s+(?:la\s+)?(?:admin|admon)\w*\s+incluid",
    re.I,
)
ADMIN_VALOR_RE = re.compile(
    r"(?:admin\w*|admon\w*)\.?[^\d$\n]{0,25}\$?\s*(\d{1,3}(?:[.,]\d{3})+|\d{5,7})(?![\d.,]*\d)",
    re.I,
)


def cargar(carpetas):
    items = []
    for c in carpetas:
        for p in sorted(Path(c).glob("pagina_*.html")):
            html = p.read_text(encoding="utf-8", errors="replace")
            m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
            if not m:
                print("SIN __NEXT_DATA__:", p, file=sys.stderr)
                continue
            d = json.loads(m.group(1))
            items += d["props"]["pageProps"]["fetchResult"]["searchFast"]["data"]
    return items


def limpiar_texto(s):
    if not s:
        return s
    s = EMOJI_RE.sub("", s)
    s = re.sub(r"(^|\s)\?+(?=\s|$|[^\s¿?])", r"\1", s)  # '?' sueltos que eran emojis perdidos
    s = re.sub(r"\s+", " ", s).strip()
    return s


def recortar(s, n=400):
    if not s or len(s) <= n:
        return s
    corte = s[: n - 3]
    if " " in corte[-40:]:
        corte = corte[: corte.rfind(" ")]
    return corte.rstrip(" ,.;:-") + "..."


def zona_de(nombres):
    zs = {ZONA_MAP.get(z.strip().lower()) for z in nombres}
    zs.discard(None)
    return zs.pop() if len(zs) == 1 else None


def foto_grande(url):
    m = re.match(r"^https?://cdn2\.infocasas\.com\.uy/repo/img/([^/?#]+)$", url or "")
    if m:
        return f"https://cdn4.fincaraiz.com.co/repo/img/th.outside1000x750.{m.group(1)}"
    return url


def entero(x):
    if x is None:
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    if v <= 0:
        return None
    return int(v) if v == int(v) else round(v, 1)


def numero_pesos(s):
    v = int(re.sub(r"[.,]", "", s))
    return v


def zonas_por_barrio(items):
    # Zona mayoritaria por barrio principal, aprendida de los avisos del propio portal que traen
    # una sola zona (todo el listado). Las etiquetas de zona del portal son ruidosas (p. ej. Pance
    # marcado "centro"), así que la zona del barrio manda si es clara (>= 70 % de los avisos).
    zona_por_loc = collections.defaultdict(collections.Counter)
    for it in items:
        L = it.get("locations") or {}
        z = zona_de([x["name"] for x in L.get("zone") or []])
        lm = L.get("location_main") or {}
        if z and lm.get("location_type") == "neighbourhood":
            zona_por_loc[lm.get("id")][z] += 1
    zona_barrio = {}
    for loc_id, cnt in zona_por_loc.items():
        z, n = cnt.most_common(1)[0]
        share = n / sum(cnt.values())
        if share >= 0.7 and (n >= 2 or share == 1.0):
            zona_barrio[loc_id] = z
    return zona_barrio


def convertir(items, revisar=False):
    """Aplica los criterios y la normalización a los avisos crudos del listado (todos, para que la
    zona por barrio se aprenda del listado completo).

    Devuelve (registros, excluidos, notas, vistos): registros ordenados por fecha de publicación
    (más reciente primero), conteo de excluidos por motivo, notas de decisiones y el conjunto de
    ids únicos leídos.
    """
    zona_barrio = zonas_por_barrio(items)
    vistos = set()
    out = []
    excluidos = collections.Counter()
    notas = []
    for it in items:
        pid = it["id"]
        if pid in vistos:
            excluidos["duplicado"] += 1
            continue
        vistos.add(pid)
        if (it.get("operation_type") or {}).get("name") != "Arriendo":
            excluidos["operación no arriendo"] += 1
            continue
        tipo_raw = ((it.get("property_type") or {}).get("name") or "").lower()
        tipo = {"apartamento": "apartamento", "casa": "casa", "apartaestudio": "apartaestudio"}.get(tipo_raw)
        if tipo is None:
            excluidos[f"tipo {tipo_raw}"] += 1
            continue
        price = it.get("price") or {}
        canon = price.get("amount")
        if price.get("hidePrice") or canon is None or not (CANON_MIN <= canon <= CANON_MAX):
            excluidos["canon fuera de rango"] += 1
            continue
        manual = FICHA_MANUAL.get(pid, {})
        hab = manual.get("habitaciones") or it.get("bedrooms") or None
        if not hab or hab < 2:
            excluidos["habitaciones < 2 o sin dato"] += 1
            continue
        L = it.get("locations") or {}
        ciudades = [x["name"] for x in L.get("city") or []]
        if pid in CIUDAD_MANUAL:
            ok, razon = CIUDAD_MANUAL[pid]
            notas.append(f"{pid}: ciudad ambigua {ciudades} -> {'incluido' if ok else 'excluido'} ({razon})")
            if not ok:
                excluidos["fuera de Cali (Yumbo)"] += 1
                continue
        elif ciudades != ["Cali"]:
            excluidos[f"ciudad {ciudades} sin decisión"] += 1
            notas.append(f"{pid}: ciudad {ciudades} sin decisión manual: excluido")
            continue
        texto = (it.get("title") or "") + " " + (it.get("description") or "")
        if re.search(r"por\s+d[ií]as|por\s+noches?|temporada|vacacional|airbnb", texto, re.I):
            excluidos["por días / temporada"] += 1
            notas.append(f"{pid}: excluido por mención de días/temporada")
            continue

        # Administración
        desc_raw = it.get("description") or ""
        ce = (it.get("commonExpenses") or {}).get("amount") or 0
        incl = it.get("include_administration")
        admin_val = ce if ce and ce > 0 else None
        admin_origen = "commonExpenses" if admin_val else None
        if admin_val is None:
            for m in ADMIN_VALOR_RE.finditer(desc_raw):
                v = numero_pesos(m.group(1))
                if 30_000 <= v <= 1_000_000 and v != canon:
                    admin_val = v
                    admin_origen = f"descripción: '{m.group(0).strip()}'"
                    break
        if incl:
            admin_incl = True
        elif ce and ce > 0:
            admin_incl = False
        elif ADMIN_NO_RE.search(desc_raw):
            admin_incl = False
        elif ADMIN_SI_RE.search(desc_raw):
            admin_incl = True
        else:
            admin_incl = None

        # Ubicación
        lm = L.get("location_main") or {}
        nbs = [x["name"] for x in L.get("neighbourhood") or []]
        if lm.get("location_type") == "neighbourhood":
            barrio = lm.get("name")
        elif len(set(nbs)) == 1:
            barrio = nbs[0]
        else:
            barrio = None
        zona_aviso = zona_de([x["name"] for x in L.get("zone") or []])
        zona, zona_origen = None, None
        if lm.get("location_type") == "neighbourhood" and lm.get("id") in zona_barrio:
            zona = zona_barrio[lm.get("id")]
            zona_origen = "zona mayoritaria del barrio" if zona != zona_aviso else "zone del portal"
        elif zona_aviso:
            zona, zona_origen = zona_aviso, "zone del portal"
        elif lm.get("location_type") == "zone":
            zona = zona_de([lm.get("name") or ""])
            zona_origen = "location_main (zona)" if zona else None
        lat, lon = it.get("latitude"), it.get("longitude")
        if not (isinstance(lat, (int, float)) and isinstance(lon, (int, float))
                and 3.2 <= lat <= 3.65 and -76.7 <= lon <= -76.35):
            if lat or lon:
                notas.append(f"{pid}: coordenadas fuera de Cali ({lat}, {lon}) -> null")
            lat, lon = None, None

        owner = it.get("owner") or {}
        if owner.get("particular") or owner.get("type") != "inmobiliaria":
            inmob = "particular" if owner else None
        else:
            inmob = (owner.get("name") or "").strip() or None

        tel = None
        mt = TEL_RE.search(desc_raw)
        if mt:
            tel = "".join(mt.groups())

        fotos = [foto_grande(im.get("image")) for im in (it.get("images") or []) if im.get("image")]
        if not fotos and it.get("img"):
            fotos = [foto_grande(it["img"])]

        direccion = (it.get("address") or "").strip() if it.get("showAddress") else ""
        area = entero(it.get("m2apto")) or entero(it.get("m2Built")) or entero(it.get("m2"))

        rec = {
            "portal": "fincaraiz",
            "id": str(pid),
            "url": SITIO + it["link"] if (it.get("link") or "").startswith("/") else it.get("link"),
            "titulo": limpiar_texto(it.get("title")),
            "tipo": tipo,
            "canon": int(canon),
            "administracion": admin_val,
            "admin_incluida": admin_incl,
            "habitaciones": int(hab),
            "banos": manual.get("banos") or entero(it.get("bathrooms")),
            "area_m2": area,
            "parqueaderos": entero(it.get("garage")),
            "estrato": entero(it.get("stratum")),
            "barrio": barrio,
            "zona": zona,
            "direccion": direccion or None,
            "lat": lat,
            "lon": lon,
            "fecha_publicacion": it.get("created_at") or None,
            "fecha_actualizacion": it.get("updated_at") or None,
            "fecha_fuente": FECHA_FUENTE if it.get("created_at") else None,
            "fotos": fotos,
            "inmobiliaria": inmob,
            "telefono": tel,
            "descripcion": recortar(limpiar_texto(desc_raw)),
        }
        out.append(rec)
        if revisar:
            if admin_origen and admin_origen != "commonExpenses":
                print(f"[admin] {pid} canon {canon} -> {admin_val} ({admin_origen})")
            if admin_incl is not None and not incl and not ce:
                print(f"[admin_incl] {pid} -> {admin_incl}: ", (ADMIN_NO_RE.search(desc_raw) or ADMIN_SI_RE.search(desc_raw)).group(0))
            if tel:
                print(f"[tel] {pid} -> {tel}: '{mt.group(0)}'")
            if zona_origen and zona_origen != "zone del portal":
                print(f"[zona] {pid} {lm.get('name')} portal={zona_aviso} -> {zona} ({zona_origen})")
            if manual:
                notas.append(f"{pid}: ficha con habitaciones 0; {manual['nota']}")

    out.sort(key=lambda r: (r["fecha_publicacion"] or "", r["id"]), reverse=True)
    return out, excluidos, notas, vistos


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    revisar = "--revisar" in sys.argv
    salida = Path(args[0])
    items = cargar(args[1:])
    out, excluidos, notas, vistos = convertir(items, revisar)

    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")

    print("items leídos:", len(items), "| únicos:", len(vistos), "| guardados:", len(out))
    print("excluidos:", dict(excluidos))
    for n in notas:
        print("nota:", n)
    fechas = [r["fecha_publicacion"] for r in out if r["fecha_publicacion"]]
    print("con fecha:", len(fechas), "| rango:", min(fechas) if fechas else None, "a", max(fechas) if fechas else None)
    for campo in ("administracion", "admin_incluida", "banos", "area_m2", "parqueaderos", "estrato",
                  "barrio", "zona", "direccion", "lat", "telefono", "inmobiliaria"):
        print(f"  {campo}: {sum(1 for r in out if r[campo] is not None)} con dato")
    print("  fotos: ", collections.Counter(len(r["fotos"]) for r in out))
    print("  tipo:", collections.Counter(r["tipo"] for r in out))
    print("  zona:", collections.Counter(r["zona"] for r in out))
    print("  admin_incluida:", collections.Counter(r["admin_incluida"] for r in out))


if __name__ == "__main__":
    main()
