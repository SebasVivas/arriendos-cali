"""Construye data/facebook.json a partir de lo extraído de Facebook Marketplace.

Entradas (raw/facebook/):
  - detalles_dump.json   : salida persistida de get_page_text (una línea JSON por aviso)
  - detalles_resto.jsonl : avisos que quedaron fuera del primer volcado
Salida: data/facebook.json con el esquema común (ESQUEMA.md).

Uso: python3 -I scripts/facebook/construir_facebook.py
"""
import json
import re
import unicodedata
from datetime import date, datetime, timedelta
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent.parent
RAW = BASE / "raw" / "facebook"
OUT = BASE / "data" / "facebook.json"
HOY = date(2026, 12, 8)
HORA_CORTE = datetime(2026, 12, 8, 20, 0)  # hora aproximada de la extracción

# Barrios / sectores de Cali y su zona. Solo los que se pueden asignar con seguridad.
BARRIOS = [
    ("Valle del Lili", "sur", ["valle del lili", "valle de lili", "valle del lily"]),
    ("Ciudad 2000", "sur", ["ciudad 2000", "ciudad dos mil", "ciudad 2.000"]),
    ("Bochalema", "sur", ["bochalema", "bocha "]),
    ("Hacienda Kachipay", "sur", ["kachipay", "cachipay"]),
    ("Parque Vivero", "sur", ["parque vivero", "vivero parque"]),
    ("Ciudad Meléndez", "sur", ["ciudad melendez"]),
    ("Meléndez", "sur", ["melendez"]),
    ("Ciudad Pacífica", "sur", ["ciudad pacifica"]),
    ("El Caney", "sur", ["caney"]),
    ("El Ingenio", "sur", ["el ingenio"]),
    ("Pance", "sur", ["pance"]),
    ("Capri", "sur", ["capri"]),
    ("Gran Limonar", "sur", ["gran limonar"]),
    ("El Limonar", "sur", ["limonar"]),
    ("Ciudad Jardín", "sur", ["ciudad jardin"]),
    ("Tequendama", "sur", ["tequendama"]),
    ("San Fernando", "sur", ["san fernando"]),
    ("Colseguros Andes", "sur", ["colseguros"]),
    ("Champagnat", "sur", ["champagnat", "champanat", "champañat"]),
    ("El Guabal", "sur", ["guabal"]),
    ("La Selva", "sur", ["la selva"]),
    ("Santa Elena", "sur", ["santa helena", "santa elena"]),
    ("El Dorado", "sur", ["el dorado"]),
    ("Cristóbal Colón", "sur", ["cristobal colon"]),
    ("Las Granjas", "sur", ["las granjas"]),
    ("Las Acacias", "sur", ["las acacias"]),
    ("San Cristóbal", "sur", ["san cristobal"]),
    ("Prados del Sur", "sur", ["prados del sur", "prados sur"]),
    ("El Lido", "sur", ["lido"]),
    ("Los Cámbulos", "sur", ["cambulos"]),
    ("Ciudad del Campo", "sur", ["ciudad del campo"]),
    ("Las Vegas de Comfandi", "sur", ["vegas de comfandi"]),
    ("Primitivo Crespo", "oriente", ["primitivo crespo"]),
    ("20 de Julio", "oriente", ["20 de julio", "veinte de julio"]),
    ("Villa del Sur", "oriente", ["villa del sur"]),
    ("San Carlos", "oriente", ["san carlos"]),
    ("Ricardo Balcázar", "oriente", ["ricardo balcazar"]),
    ("El Troncal", "oriente", ["troncal"]),
    ("Villacolombia", "oriente", ["villacolombia", "villa colombia"]),
    ("Nueva Floresta", "oriente", ["nueva floresta"]),
    ("Alfonso López", "oriente", ["alfonso lopez"]),
    ("Prados de Oriente", "oriente", ["prados de oriente"]),
    ("Ciudadela Comfandi", "oriente", ["ciudadela comfandi"]),
    ("Barrio Obrero", "centro", ["barrio obrero"]),
    ("Bretaña", "centro", ["bretana"]),
    ("Alameda", "centro", ["alameda"]),
    ("Centro", "centro", ["centro de cali"]),
    ("Evaristo García", "norte", ["evaristo garcia"]),
    ("Salomia", "norte", ["salomia"]),
    ("Versalles", "norte", ["versalles"]),
    ("Chipichape", "norte", ["chipichape"]),
    ("Vipasa", "norte", ["vipasa"]),
    ("La Flora", "norte", ["la flora"]),
    ("Prados del Norte", "norte", ["prados del norte"]),
    ("Menga", "norte", ["menga"]),
    ("La Merced", "norte", ["la merced"]),
    ("Santa Mónica", "norte", ["santa monica"]),
    ("Granada", "norte", ["granada"]),
    ("Brisas de los Álamos", "norte", ["brisas de los alamos"]),
    ("Los Álamos", "norte", ["los alamos"]),
    ("Villa del Prado", "norte", ["villa del prado"]),
    ("Villa del Sol", "norte", ["villa del sol"]),
    ("Los Guaduales", "norte", ["guaduales"]),
    ("Calima", "norte", ["calima"]),
    ("Altos de Miraflores", "oeste", ["altos de miraflores"]),
    ("Aguacatal", "oeste", ["aguacatal"]),
    ("Terrón Colorado", "oeste", ["terron colorado"]),
    ("Santa Rita", "oeste", ["santa rita"]),
    ("Cristo Rey", "oeste", ["cristo rey"]),
    ("Normandía", "oeste", ["normandia"]),
    ("Bellavista", "oeste", ["bellavista"]),
    ("El Peñón", "oeste", ["el penon"]),
]
ZONA_TXT = [("sur", r"\b(sur de cali|al sur|zona sur|sur cali|cali sur|sur central)\b"),
            ("norte", r"\b(norte de cali|al norte|zona norte|norte cali|cali norte)\b"),
            ("oeste", r"\b(oeste de cali|al oeste|zona oeste)\b"),
            ("oriente", r"\b(oriente de cali|al oriente|zona oriente)\b")]


def sin_tildes(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()


def cargar():
    recs = []
    d = json.loads((RAW / "detalles_dump.json").read_text())
    body = d[0]["text"].split("---\n", 1)[1]
    for l in body.split("\n"):
        l = l.strip()
        if l.startswith("{"):
            try:
                recs.append(json.loads(l))
            except json.JSONDecodeError:
                pass  # línea cortada por la herramienta; está en detalles_resto.jsonl
    for l in (RAW / "detalles_resto.jsonl").read_text().splitlines():
        if l.strip():
            recs.append(json.loads(l))
    return recs


def canon(pr):
    if not pr:
        return None
    seg = [s for s in pr.split("/")[0].split("$") if re.search(r"\d", s)]
    return int(re.sub(r"\D", "", seg[0])) if seg else None


def fecha(pub, bucket):
    """Devuelve (fecha_publicacion, fecha_fuente)."""
    if pub:
        p = sin_tildes(pub)
        m = re.search(r"hace (\d+|un|una) (minuto|hora|dia|semana|mes)", p)
        if "mas de una semana" in p:
            return None, f"relativa: '{pub.split('·')[0].strip()}' (solo indica antes de {HOY - timedelta(days=7)})"
        if m:
            n = 1 if m.group(1) in ("un", "una") else int(m.group(1))
            u = m.group(2)
            if u == "minuto":
                f = (HORA_CORTE - timedelta(minutes=n)).date()
            elif u == "hora":
                f = (HORA_CORTE - timedelta(hours=n)).date()
            elif u == "dia":
                f = HOY - timedelta(days=n)
            elif u == "semana":
                f = HOY - timedelta(days=7 * n)
            else:
                f = HOY - timedelta(days=30 * n)
            return f.isoformat(), f"relativa: hace {m.group(1)} {u}{'s' if n > 1 else ''} (texto: '{pub.split('·')[0].strip()}')"
    if bucket == 1:
        return None, "sin fecha en el aviso; aparece con el filtro de Marketplace 'últimas 24 horas'"
    if bucket == 7:
        return None, f"sin fecha en el aviso; aparece con el filtro de Marketplace 'últimos 7 días' (entre {HOY - timedelta(days=7)} y {HOY})"
    if bucket == 30:
        return None, f"sin fecha en el aviso; aparece con el filtro de Marketplace 'últimos 30 días' (entre {HOY - timedelta(days=30)} y {HOY})"
    return None, "sin fecha en el aviso"


def barrio_zona(texto):
    t = sin_tildes(texto)
    mejor = None
    for nombre, zona, claves in BARRIOS:
        for c in claves:
            m = re.search(r"\b" + re.escape(c.strip()) + r"\b", t)
            if m and (mejor is None or m.start() < mejor[0]):
                mejor = (m.start(), nombre, zona)
    if mejor:
        return mejor[1], mejor[2]
    for zona, rx in ZONA_TXT:
        if re.search(rx, t):
            return None, zona
    return None, None


def sin_sustitutos(s):
    """Quita mitades de emoji sueltas (el recorte a 400 caracteres en el navegador puede partir un emoji)."""
    return s.encode("utf-8", "ignore").decode("utf-8") if s else s


def limpiar_desc(s):
    s = sin_sustitutos(s)
    s = re.sub(r"\s*Ver (menos|más)\s*$", "", s or "").strip()
    s = re.sub(r"\s*Ver\s*$", "", s).strip()
    s = s.replace("[hidden information]", "[dato oculto]")
    return s[:400]


def main():
    recs = cargar()
    vistos, salida, motivos = set(), [], {}

    def descartar(r, m):
        motivos[m] = motivos.get(m, 0) + 1

    for r in recs:
        if r["id"] in vistos:
            continue
        vistos.add(r["id"])
        full = sin_tildes(f"{r['t']} {r['det']} {r['desc']}")
        c = canon(r["pr"])
        if not r["id"].isdigit():
            descartar(r, "id_redactado_por_la_herramienta"); continue
        if c is None or not (1_200_000 <= c <= 2_000_000):
            descartar(r, "precio_fuera_de_rango"); continue
        if r["loc"] and not r["loc"].startswith("Cali"):
            descartar(r, "ubicacion_no_cali"); continue
        if "dias" in r["f"] or re.search(r"por dias|por noche|vacacional|temporada", full):
            descartar(r, "por_dias"); continue
        if "venta" in r["f"] or re.search(r"\ben venta\b|se vende|\bvende\b", full):
            descartar(r, "venta_o_comercial"); continue
        if re.search(r"jamundi|yumbo|guabinas|pangola|palmira|candelaria|puerto tejada", sin_tildes(r["t"] + " " + r["desc"])):
            descartar(r, "otro_municipio"); continue
        if r["tp"] == "habitacion" or "habitacion" in r["f"] or re.search(r"roomie|compartir apartamento", full):
            descartar(r, "habitacion_suelta"); continue
        if r["h"] is None:
            descartar(r, "habitaciones_desconocidas"); continue
        if r["h"] < 2:
            descartar(r, "menos_de_2_habitaciones"); continue
        tipo = r["tp"] if r["tp"] in ("apartamento", "casa", "apartaestudio") else None
        if tipo is None:
            descartar(r, "tipo_desconocido"); continue

        fpub, ffuente = fecha(r["pub"], r["d"])
        barrio, zona = barrio_zona(f"{r['t']} {r['desc']}")
        inmo = r["v"]
        if inmo == "particular" and "txt_inmo" in r["f"] and not re.search(r"sin inmobiliaria|no inmobiliaria", full):
            inmo = None  # el texto habla de inmobiliaria pero el vendedor no lo es claramente
        tel = re.search(r"\b3\d{9}\b", r["desc"] or "")
        salida.append({
            "portal": "facebook",
            "id": r["id"],
            "url": f"https://www.facebook.com/marketplace/item/{r['id']}/",
            "titulo": sin_sustitutos(r["t"]),
            "tipo": tipo,
            "canon": c,
            "administracion": r["ad"],
            "admin_incluida": r["ai"],
            "habitaciones": r["h"],
            "banos": r["b"],
            "area_m2": r["a"],
            "parqueaderos": r["pq"],
            "estrato": r["e"],
            "barrio": barrio,
            "zona": zona,
            "direccion": None,
            "lat": None,
            "lon": None,
            "fecha_publicacion": fpub,
            "fecha_actualizacion": None,
            "fecha_fuente": ffuente,
            "fotos": [],
            "inmobiliaria": inmo,
            "telefono": tel.group(0) if tel else None,
            "descripcion": limpiar_desc(r["desc"]),
        })
    OUT.write_text(json.dumps(salida, ensure_ascii=False, indent=1))
    print(f"leidos {len(recs)} | guardados {len(salida)}")
    print("descartes:", json.dumps(motivos, ensure_ascii=False))
    con_fecha = [x for x in salida if x["fecha_publicacion"]]
    print("con fecha:", len(con_fecha), sorted(x["fecha_publicacion"] for x in con_fecha))
    print("con filtro 7d:", sum("7 días" in x["fecha_fuente"] for x in salida),
          "| 30d:", sum("30 días" in x["fecha_fuente"] for x in salida),
          "| 24h:", sum("24 horas" in x["fecha_fuente"] for x in salida))
    print("zonas:", {z: sum(x["zona"] == z for x in salida) for z in ("sur", "norte", "oeste", "oriente", "centro", None)})
    print("tipos:", {t: sum(x["tipo"] == t for x in salida) for t in ("apartamento", "casa", "apartaestudio")})


if __name__ == "__main__":
    main()
