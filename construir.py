"""Une los avisos de arriendo de todas las fuentes, quita duplicados, los
puntua (lo reciente pesa mas) y genera index.html.

Uso:
    python3 construir.py                 # fecha de corte = hoy
    python3 construir.py --hoy 2026-12-08

Entrada:  datos/*.json  (un archivo por fuente, esquema en ESQUEMA.md)
Notas:    notas.json     (lista de textos para "Lo que no está")
Busqueda: actualizacion.json (resumen de la ultima busqueda de nuevos; opcional)
Salida:   index.html     (pagina publicada en GitHub Pages)
"""
import argparse
import json
import math
import re
import unicodedata
from datetime import date, datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
DATOS = RAIZ / "datos"
PLANTILLA = RAIZ / "plantilla.html"
SALIDA = RAIZ / "index.html"
SUPABASE = RAIZ / "supabase.json"   # {"url": ..., "key": ...} clave publica (publishable/anon) para los votos
ORIENTE = RAIZ / "oriente.json"  # barrios excluidos (oriente de Cali)
NOTAS = RAIZ / "notas.json"   # lista de textos: fuentes que no se pudieron leer, etc.
BUSQUEDA = RAIZ / "actualizacion.json"  # resumen de la ultima busqueda de avisos nuevos (lo escribe actualizar.py)

CANON_MIN, CANON_MAX = 1_200_000, 2_000_000
ESTRATO_MIN = 3                # estrato 1 y 2 se descartan; sin dato se conserva y se marca
VIDA_MEDIA_DIAS = 14          # cada 14 dias el peso de recencia cae a la mitad
PESO_RECENCIA, PESO_AJUSTE = 0.6, 0.4

MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio",
         "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]

NOMBRES_PORTAL = {
    "fincaraiz": "Fincaraíz", "metrocuadrado": "Metrocuadrado",
    "ciencuadras": "Ciencuadras", "facebook": "Facebook Marketplace",
    "mercadolibre": "Mercado Libre", "properati": "Properati",
    "fincaraiz.elpais.com.co": "El País Clasificados", "puntopropiedad.com": "Punto Propiedad",
    "bienco.com.co": "Bienco", "unisa.com.co": "Unisa", "aycinmobiliarios.com": "A&C Inmobiliarios",
    "inmobiliariacgv.com": "Inmobiliaria CGV", "arriendo.com": "Arriendo.com",
    "inhousebienesraices.com.co": "InHouse Bienes Raíces", "rentainmobiliaria.com.co": "Renta Inmobiliaria",
    "daesainmobiliaria.com": "Daesa Inmobiliaria", "gerenciainmobiliariacali.com": "Gerencia Inmobiliaria Cali",
    "ftinmobiliaria.com": "FT Inmobiliaria", "heredadinmobiliaria.com": "Heredad Inmobiliaria",
    "hminmobiliaria.com": "HM Inmobiliaria", "masterhouseinmobiliaria.com": "Master House",
    "sejnauiasociados.com": "Sejnaui Asociados",
}


def fecha_larga(d: date) -> str:
    return f"{d.day} de {MESES[d.month - 1]}, {d.year}"


def a_fecha(valor):
    if not valor:
        return None
    try:
        return datetime.strptime(str(valor)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def a_entero(valor):
    if valor is None or valor == "":
        return None
    if isinstance(valor, (int, float)):
        return int(valor) if not math.isnan(valor) else None
    dig = re.sub(r"[^\d]", "", str(valor))
    return int(dig) if dig else None


def a_numero(valor):
    if valor is None or valor == "":
        return None
    try:
        return float(str(valor).replace(",", "."))
    except ValueError:
        return None


def normalizar(texto):
    if not texto:
        return ""
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


# Celulares (3xx xxx xxxx), fijos de Cali (602 xxx xxxx) y numeros largos con separadores
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2190-\u21FF\u2300-\u23FF\u2460-\u24FF\u25A0-\u27BF\u2900-\u297F"
                   "\u2B00-\u2BFF\u3030\u303D\u3297\u3299\uFE0E\uFE0F\u200D\u20E3]")
TELEFONO = re.compile(r"(?<!\d)(?:\+?57[\s.-]*)?(?:3\d{2}|60\d)[\s.-]*\d{3}[\s.-]*\d{2}[\s.-]*\d{2}(?!\d)")

def formato_tel(t):
    d = re.sub(r"\D", "", str(t))[-10:]
    return f"{d[:3]} {d[3:6]} {d[6:]}" if len(d) == 10 else str(t).strip()


MINUSCULAS = {"de", "del", "la", "las", "los", "el", "y", "en"}


def nombre_propio(texto):
    """'la flora' / 'LA FLORA' / 'Valle Del Lili' -> 'La Flora', 'Valle del Lili'."""
    if not texto:
        return texto
    t = re.sub(r"\s+", " ", str(texto)).strip()
    salida = []
    for i, w in enumerate(t.lower().split(" ")):
        if i and w in MINUSCULAS:
            salida.append(w)
        elif re.fullmatch(r"[ivx]+", w) and i:
            salida.append(w.upper())  # numerales romanos: Alfonso Lopez II
        else:
            salida.append(w[:1].upper() + w[1:])
    return " ".join(salida)


def limpiar(aviso, fuente_archivo):
    """Normaliza tipos y descarta lo que no cumple los criterios."""
    a = dict(aviso)
    a["portal"] = a.get("portal") or fuente_archivo
    a["canon"] = a_entero(a.get("canon"))
    a["administracion"] = a_entero(a.get("administracion"))
    a["habitaciones"] = a_entero(a.get("habitaciones"))
    a["banos"] = a_entero(a.get("banos"))
    a["parqueaderos"] = a_entero(a.get("parqueaderos"))
    a["estrato"] = a_entero(a.get("estrato"))
    a["area_m2"] = a_numero(a.get("area_m2"))
    a["lat"] = a_numero(a.get("lat"))
    a["lon"] = a_numero(a.get("lon"))
    if a["area_m2"] is not None and a["area_m2"] > 600:
        a["area_m2"] = None  # dato mal leido: ningun inmueble de este canon mide eso (hubo un 2025, un ano)
    if a["administracion"] is not None and a["administracion"] > 1_500_000:
        a["administracion"] = None  # dato corrupto (precio repetido en admin)
    fotos = [f for f in (a.get("fotos") or []) if isinstance(f, str) and f.startswith("http")]
    a["fotos"] = list(dict.fromkeys(fotos))
    a["barrio"] = nombre_propio(a.get("barrio"))
    # Los portales traen emojis en titulos y descripciones; la pagina no los muestra
    for campo in ("titulo", "descripcion"):
        if a.get(campo):
            a[campo] = re.sub(r"[ \t]{2,}", " ", EMOJI.sub("", a[campo])).strip()
    desc = (a.get("descripcion") or "").strip()
    a["descripcion"] = desc[:400]
    # Telefono: el del portal; si no hay, los que el anunciante escribio en la descripcion
    tels = [a["telefono"]] if a.get("telefono") else []
    tels += [re.sub(r"\D", "", t)[-10:] for t in TELEFONO.findall(desc)]
    a["telefonos"] = list(dict.fromkeys(formato_tel(t) for t in tels if t))[:3]
    a.pop("telefono", None)

    if not a.get("url") or a["canon"] is None or a["habitaciones"] is None:
        return None, "sin url, canon o habitaciones"
    if not (CANON_MIN <= a["canon"] <= CANON_MAX):
        return None, "canon fuera de rango"
    if a["habitaciones"] < 2:
        return None, "menos de 2 habitaciones"
    tipo = normalizar(a.get("tipo"))
    if tipo and not any(t in tipo for t in ("apartamento", "casa", "apartaestudio")):
        return None, f"tipo {tipo}"
    if a["estrato"] is not None and a["estrato"] < ESTRATO_MIN:
        return None, f"estrato menor a {ESTRATO_MIN}"
    comuna = comuna_oriente(a)
    if comuna:
        return None, f"oriente de Cali|{comuna}"
    return a, None


def _cargar_oriente():
    datos = json.loads(ORIENTE.read_text(encoding="utf-8"))
    pares = [(normalizar(b), c) for c, barrios in datos["comunas"].items() for b in barrios]
    pares.sort(key=lambda x: -len(x[0]))  # primero los nombres mas largos
    return [(re.compile(r"(^| )" + re.escape(b) + r"( |$)"), b, c) for b, c in pares]


BARRIOS_ORIENTE = None


def comuna_oriente(a):
    """Devuelve el motivo si el aviso esta en el oriente de Cali, o None."""
    global BARRIOS_ORIENTE
    if BARRIOS_ORIENTE is None:
        BARRIOS_ORIENTE = _cargar_oriente()
    barrio = normalizar(a.get("barrio"))
    for patron, nombre, comuna in BARRIOS_ORIENTE:
        if barrio and patron.search(barrio):
            return f"comuna {comuna} ({a.get('barrio')})"
    if not barrio and normalizar(a.get("zona")) == "oriente":
        return "zona oriente segun la fuente (aviso sin barrio)"
    if not barrio and a["lat"] and a["lon"] and a["lon"] > -76.500 and 3.400 < a["lat"] < 3.455:
        return f"coordenadas {a['lat']:.4f}, {a['lon']:.4f} ({a.get('barrio')})"
    return None


def zona_por_coordenadas(lat, lon):
    """Aproximacion gruesa, solo para el filtro de zona."""
    if not lat or not lon or not (3.25 < lat < 3.56 and -76.62 < lon < -76.44):
        return None
    if lat >= 3.462:
        return "norte"
    if lon <= -76.548 and lat >= 3.40:
        return "oeste"
    if lat <= 3.425:
        return "sur"
    return "centro"


def completar_zonas(avisos):
    """Zona por barrio (la mas comun entre avisos que la traen); si no, por coordenadas."""
    votos = {}
    for a in avisos:
        b, z = normalizar(a.get("barrio")), normalizar(a.get("zona"))
        if b and z in ("norte", "sur", "oeste", "centro"):
            votos.setdefault(b, {}).setdefault(z, 0)
            votos[b][z] += 1
    for a in avisos:
        z = normalizar(a.get("zona"))
        if z in ("norte", "sur", "oeste", "centro"):
            a["zona"] = z
            continue
        b = normalizar(a.get("barrio"))
        if b in votos:
            a["zona"] = max(votos[b], key=votos[b].get)
        else:
            a["zona"] = zona_por_coordenadas(a["lat"], a["lon"])


def distancia_m(a, b):
    if None in (a["lat"], a["lon"], b["lat"], b["lon"]) or a.get("ubic_aprox") or b.get("ubic_aprox"):
        return None  # la ubicacion aproximada (centro del barrio) no sirve para cruzar
    dy = (a["lat"] - b["lat"]) * 111_000
    dx = (a["lon"] - b["lon"]) * 111_000 * math.cos(math.radians(a["lat"]))
    return math.hypot(dx, dy)


def mismo_inmueble(a, b):
    """Mismo inmueble publicado en dos portales (criterio conservador)."""
    if a["portal"] == b["portal"]:
        return False
    if a["canon"] != b["canon"] or a["habitaciones"] != b["habitaciones"]:
        return False
    if a["banos"] and b["banos"] and a["banos"] != b["banos"]:
        return False
    if a["area_m2"] and b["area_m2"]:
        if abs(a["area_m2"] - b["area_m2"]) > 2:
            return False
    else:
        return False  # sin area en ambos no hay como confirmar
    ca, cb = codigo_web(a), codigo_web(b)
    if ca and cb:
        return ca == cb
    d = distancia_m(a, b)
    if d is not None:
        return d < 300
    ba, bb = normalizar(a.get("barrio")), normalizar(b.get("barrio"))
    return bool(ba) and bool(bb) and (ba == bb or ba in bb or bb in ba)


def codigo_web(a):
    """Codigo de referencia que algunas inmobiliarias (Bienco) repiten en todos los portales."""
    m = re.search(r"c[oó]digo\s*web\s*:?\s*(\d{5,7})", a.get("descripcion") or "", re.I)
    return m.group(1) if m else None


def clave(a):
    """Identificador estable de un aviso para guardar votos: portal + id (o la URL si no hay id)."""
    return f"{a['portal']}:{a.get('id') or a['url']}"


def fusionar(grupo):
    """El aviso principal es el mas reciente; los demas quedan como 'tambien en'."""
    grupo.sort(key=lambda x: (x["_fecha"] or date.min), reverse=True)
    base = dict(grupo[0])
    base["tambien_en"] = [{"portal": g["portal"], "url": g["url"]} for g in grupo[1:]]
    base["claves"] = [clave(g) for g in grupo]
    # Nuevo solo si ninguno de los avisos fusionados era conocido antes de la busqueda automatica
    descubiertos = [g.get("descubierto") for g in grupo]
    base["descubierto"] = None if None in descubiertos else min(descubiertos)
    for g in grupo[1:]:
        for campo in ("administracion", "banos", "area_m2", "parqueaderos", "estrato",
                      "barrio", "zona", "inmobiliaria", "descripcion", "direccion"):
            if base.get(campo) in (None, "") and g.get(campo) not in (None, ""):
                base[campo] = g[campo]
        base["telefonos"] = list(dict.fromkeys(base["telefonos"] + g["telefonos"]))[:3]
        if base.get("ubic_aprox") and g.get("lat") and not g.get("ubic_aprox"):
            base["lat"], base["lon"], base["ubic_aprox"] = g["lat"], g["lon"], False
        if len(g["fotos"]) > len(base["fotos"]):
            base["fotos"] = g["fotos"]
    return base


def en_cali(lat, lon):
    return bool(lat and lon) and 3.25 < lat < 3.56 and -76.62 < lon < -76.44


def ubicar_por_barrio(avisos):
    """Sin coordenadas: se usa la mediana de los avisos del mismo barrio (marcado como aproximado)."""
    puntos = {}
    for a in avisos:
        if en_cali(a["lat"], a["lon"]):
            puntos.setdefault(normalizar(a.get("barrio")), []).append((a["lat"], a["lon"]))
        else:
            a["lat"] = a["lon"] = None
    for a in avisos:
        a["ubic_aprox"] = False
        if a["lat"] is not None:
            continue
        pts = puntos.get(normalizar(a.get("barrio")))
        if pts and len(pts) >= 2:
            lats, lons = sorted(p[0] for p in pts), sorted(p[1] for p in pts)
            a["lat"], a["lon"] = lats[len(lats) // 2], lons[len(lons) // 2]
            a["ubic_aprox"] = True


def escala(valor, bajo, alto):
    return max(0.0, min(1.0, (valor - bajo) / (alto - bajo)))


def puntuar(a, hoy):
    # Recencia: decae a la mitad cada VIDA_MEDIA_DIAS. Sin fecha = 0.
    # Si solo se sabe "publicado en los ultimos N dias" (filtro de Marketplace), se usa N: el peor caso.
    a["dias_cota"] = None
    if a["_fecha"] is not None:
        dias = max(0, (hoy - a["_fecha"]).days)
        recencia = 0.5 ** (dias / VIDA_MEDIA_DIAS)
    else:
        dias, recencia = None, 0.0
        m = re.search(r"[uú]ltimos (\d+) d[ií]as", a.get("fecha_fuente") or "")
        if m:
            a["dias_cota"] = int(m.group(1))
            recencia = 0.5 ** (a["dias_cota"] / VIDA_MEDIA_DIAS)

    # Ajuste: total mensual, habitaciones, banos, area. Lo que falta vale 0,5.
    admin = 0 if a.get("admin_incluida") else (a["administracion"] or 0)
    total = a["canon"] + admin
    if total <= CANON_MAX:
        p_precio = 0.4 + 0.6 * escala(CANON_MAX - total, 0, CANON_MAX - CANON_MIN)
    else:
        p_precio = 0.4 * (1 - escala(total - CANON_MAX, 0, 500_000))
    p_hab = {2: 0.55, 3: 0.9}.get(a["habitaciones"], 1.0)
    p_ban = 0.5 if not a["banos"] else {1: 0.4, 2: 0.85}.get(a["banos"], 1.0)
    p_area = 0.5 if not a["area_m2"] else escala(a["area_m2"], 45, 110)
    ajuste = 0.35 * p_precio + 0.20 * p_hab + 0.15 * p_ban + 0.30 * p_area

    a["dias"] = dias
    a["total_mes"] = total
    a["admin_desconocida"] = a["administracion"] is None and not a.get("admin_incluida")
    a["recencia"] = round(recencia, 3)
    a["ajuste"] = round(ajuste, 3)
    a["puntaje"] = round(100 * (PESO_RECENCIA * recencia + PESO_AJUSTE * ajuste), 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hoy", help="fecha de corte YYYY-MM-DD (por defecto, hoy)")
    args = ap.parse_args()
    hoy = a_fecha(args.hoy) if args.hoy else date.today()

    avisos, descartes, por_fuente, excluidos_oriente = [], {}, {}, []
    for archivo in sorted(DATOS.glob("*.json")):
        crudos = json.loads(archivo.read_text(encoding="utf-8"))
        ok = 0
        vistos = set()
        for crudo in crudos:
            a, motivo = limpiar(crudo, archivo.stem)
            if a is None:
                motivo, _, detalle = motivo.partition("|")
                descartes[motivo] = descartes.get(motivo, 0) + 1
                if detalle:
                    excluidos_oriente.append(f"{archivo.stem}: {detalle}")
                continue
            if a["url"] in vistos:
                descartes["repetido en la misma fuente"] = descartes.get("repetido en la misma fuente", 0) + 1
                continue
            vistos.add(a["url"])
            a["_fecha"] = a_fecha(a.get("fecha_publicacion")) or a_fecha(a.get("fecha_actualizacion"))
            a["fecha_es_actualizacion"] = not a_fecha(a.get("fecha_publicacion")) and a["_fecha"] is not None
            avisos.append(a)
            ok += 1
        for crudo in crudos:
            pf = por_fuente.setdefault(crudo.get("portal") or archivo.stem, {"leidos": 0, "validos": 0})
            pf["leidos"] += 1
        for a in avisos[len(avisos) - ok:]:
            por_fuente[a["portal"]]["validos"] += 1

    completar_zonas(avisos)
    ubicar_por_barrio(avisos)

    # Duplicados entre portales
    grupos = []
    for a in avisos:
        for g in grupos:
            if any(mismo_inmueble(a, b) for b in g):
                g.append(a)
                break
        else:
            grupos.append([a])
    unicos = [fusionar(g) if len(g) > 1 else {**g[0], "tambien_en": [], "claves": [clave(g[0])]} for g in grupos]

    for a in unicos:
        puntuar(a, hoy)
        a["fecha"] = a["_fecha"].isoformat() if a["_fecha"] else None
        a["fecha_texto"] = fecha_larga(a["_fecha"]) if a["_fecha"] else None
        a["portal_nombre"] = NOMBRES_PORTAL.get(a["portal"], a["portal"])
        for t in a["tambien_en"]:
            t["nombre"] = NOMBRES_PORTAL.get(t["portal"], t["portal"])
        del a["_fecha"]
    unicos.sort(key=lambda x: x["puntaje"], reverse=True)

    # De lo que trajo la ultima busqueda, cuanto queda en la pagina como inmueble nuevo: sin los
    # repetidos de otro portal, los que ya se conocian por otra fuente y los excluidos (oriente, estrato)
    busqueda = json.loads(BUSQUEDA.read_text(encoding="utf-8")) if BUSQUEDA.exists() else None
    if busqueda and "claves" in busqueda:
        recientes = set(busqueda["claves"])
        busqueda["en_pagina"] = sum(1 for a in unicos if a.get("descubierto") and recientes & set(a["claves"]))
        BUSQUEDA.write_text(json.dumps(busqueda, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    meta = {
        "corte": hoy.isoformat(),
        "corte_texto": fecha_larga(hoy),
        "total": len(unicos),
        "duplicados_fusionados": len(avisos) - len(unicos),
        "por_fuente": dict(sorted(por_fuente.items(), key=lambda x: -x[1]["validos"])),
        "nombres_portal": NOMBRES_PORTAL,
        "vida_media": VIDA_MEDIA_DIAS,
        "busqueda": {k: v for k, v in busqueda.items() if k != "claves"} if busqueda else None,
        "nuevos": sum(1 for a in unicos if a.get("descubierto")),
    }
    datos_js = json.dumps({"meta": meta, "avisos": unicos}, ensure_ascii=False)
    datos_js = datos_js.replace("</", "<\\/")
    notas = json.loads(NOTAS.read_text(encoding="utf-8")) if NOTAS.exists() else []
    notas_js = json.dumps(notas, ensure_ascii=False).replace("</", "<\\/")
    sb = json.loads(SUPABASE.read_text(encoding="utf-8")) if SUPABASE.exists() else None
    html = (PLANTILLA.read_text(encoding="utf-8")
            .replace("/*__DATOS__*/null", datos_js)
            .replace("/*__NOTAS__*/[]", notas_js)
            .replace("/*__SUPABASE__*/null", json.dumps(sb)))
    SALIDA.write_text(html, encoding="utf-8")

    print(f"Corte: {fecha_larga(hoy)}")
    for f, v in sorted(por_fuente.items(), key=lambda x: -x[1]["validos"]):
        print(f"  {f:16s} leidos {v['leidos']:4d}  validos {v['validos']:4d}")
    print(f"Validos: {len(avisos)}  duplicados fusionados: {len(avisos) - len(unicos)}  unicos: {len(unicos)}")
    print(f"Con fecha: {sum(1 for a in unicos if a['fecha'])}")
    if descartes:
        print("Descartados:", descartes)
    (RAIZ / "excluidos_oriente.txt").write_text("\n".join(sorted(excluidos_oriente)) + "\n", encoding="utf-8")
    print(f"Excluidos por oriente: {len(excluidos_oriente)} (detalle en excluidos_oriente.txt)")
    print(f"Escrito: {SALIDA.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
