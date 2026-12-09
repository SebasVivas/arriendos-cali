"""Utilidades compartidas por los scrapers de inmobiliarias (descarga con caché, filtros, limpieza)."""
import html
import json
import os
import re
import subprocess
import threading
import time
import unicodedata
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent.parent  # raíz del proyecto
# Descargas y partes de los scripts sueltos (python3 -I bienco.py, merge.py...). Por defecto <proyecto>/raw/inmobiliarias;
# la variable de entorno INMOBILIARIAS_RAW la cambia. nuevos.py no las usa: recibe sus carpetas por argumento.
RAW = Path(os.environ.get("INMOBILIARIAS_RAW") or BASE / "raw" / "inmobiliarias")
OUT_PARTS = RAW / "_parts"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
INTENTOS = 1  # intentos por descarga cuando falla la red o el servidor (5xx, 429); nuevos.py lo sube
ESPERA_REINTENTO = 5  # segundos antes de reintentar (se multiplica por el número de intento)

# Motivos con los que una ficha no produce registro por un problema de lectura (no por los criterios).
SIN_FICHA = "ficha no descargada"
SIN_FORMATO = "ficha sin el formato esperado"
PENDIENTE = "pendiente: ficha sin descargar"

_last = {}
_locks = {}
_locks_guard = threading.Lock()
ERRORES = {}  # host -> [(url, código http)] de las descargas fallidas, para explicar un listado vacío


def _lock(host):
    with _locks_guard:
        return _locks.setdefault(host, threading.Lock())


def fetch(url, dest, pause=1.0, force=False, timeout=40, intentos=None):
    """Descarga url a dest (Path) con curl; reutiliza el archivo si ya existe. Devuelve el texto o None.

    Deja al menos `pause` segundos entre peticiones al mismo dominio (también entre hilos) y reintenta
    hasta `intentos` veces (por defecto INTENTOS) si no hubo respuesta, hubo 429 o un error 5xx."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0 and not force:
        return dest.read_text(errors="replace")
    host = re.sub(r"^https?://([^/]+).*", r"\1", url)
    intentos = max(1, intentos or INTENTOS)
    with _lock(host):
        for n in range(intentos):
            wait = pause - (time.time() - _last.get(host, 0))
            if wait > 0:
                time.sleep(wait)
            r = subprocess.run(["curl", "-sL", "--compressed", "--connect-timeout", "20", "-m", str(timeout), "-A", UA,
                                "-H", "Accept-Language: es-CO,es;q=0.9", "-o", str(dest),
                                "-w", "%{http_code}", url], capture_output=True, text=True)
            _last[host] = time.time()
            code = r.stdout.strip()
            if code == "200" and dest.exists():
                return dest.read_text(errors="replace")
            if n + 1 < intentos and (code in ("000", "429", "") or code.startswith("5")):
                time.sleep(ESPERA_REINTENTO * (n + 1))
                continue
            break
    ERRORES.setdefault(host, []).append((url, code or "000"))
    if dest.exists():
        dest.rename(dest.with_suffix(dest.suffix + f".err{code}"))
    return None


def strip_tags(s):
    if s is None:
        return None
    s = re.sub(r"<br\s*/?>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    s = re.sub(r"\s*\n\s*", "\n", s)
    return s.strip()


def short(s, n=400):
    if not s:
        return None
    s = re.sub(r"\s+", " ", strip_tags(s)).strip()
    return s if len(s) <= n else s[: n - 1].rstrip() + "…"


def to_int(x):
    if x is None:
        return None
    if isinstance(x, (int, float)):
        return int(x)
    s = re.sub(r"[^\d]", "", str(x))
    return int(s) if s else None


def norm(s):
    s = unicodedata.normalize("NFD", s or "")
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower().strip()


def tipo_norm(t):
    t = norm(t)
    if "apartaestudio" in t or "aparta estudio" in t or "loft" in t:
        return "apartaestudio"
    if "apartamento" in t or t.startswith("apto"):
        return "apartamento"
    if "casa" in t and "campestre" not in t and "lote" not in t and "local" not in t and "comercio" not in t:
        return "casa"
    return "otro"


def admin_incluida(text):
    """True si el texto dice que el canon incluye la administración; False si dice que no; None si no lo dice."""
    t = norm(text)
    if re.search(r"(no incluye|sin incluir|\bmas|\+)\s*(la\s+|el valor de (la\s+)?)?admin|admin[a-z]*\s+(no\s+(esta\s+)?incluid|aparte|adicional)", t):
        return False
    if re.search(r"admin[a-z]*\.?\s*(ya\s+)?incluid|incluye\s*(la\s+|el valor de (la\s+)?)?admin|incluid[ao]s?\s+(la\s+)?admin|admin[a-z]*\s+inclu", t):
        return True
    return None


def zona_from_text(z):
    z = norm(z)
    for k in ("sur", "norte", "oeste", "oriente", "centro"):
        if re.search(rf"\b{k}\b", z):
            return k
    if "occidente" in z:
        return "oeste"
    return None


def cumple(rec):
    """Criterios del ESQUEMA: Cali, casa/apto (aptoestudio con 2+), 2+ hab, canon 1.2M-2.0M."""
    if rec.get("tipo") not in ("apartamento", "casa", "apartaestudio"):
        return False
    h = rec.get("habitaciones")
    if h is None or h < 2:
        return False
    c = rec.get("canon")
    if c is None or not (1_200_000 <= c <= 2_000_000):
        return False
    return True


def motivo_no_cumple(rec):
    """Por qué un registro armado no pasa cumple(): si no trae ni canon ni habitaciones, la ficha no se pudo leer."""
    if rec.get("canon") is None and rec.get("habitaciones") is None:
        return SIN_FORMATO
    return "no cumple criterios (tipo, habitaciones o canon)"


def es_temporal(text):
    t = norm(text)
    return bool(re.search(r"por dias|por noche|temporada|alquiler vacacional|airbnb|por noches", t))


def save_part(name, recs):
    OUT_PARTS.mkdir(parents=True, exist_ok=True)
    p = OUT_PARTS / f"{name}.json"
    p.write_text(json.dumps(recs, ensure_ascii=False, indent=1))
    print(f"{name}: {len(recs)} avisos -> {p}")


def record(**kw):
    keys = ["portal", "id", "url", "titulo", "tipo", "canon", "administracion", "admin_incluida", "habitaciones",
            "banos", "area_m2", "parqueaderos", "estrato", "barrio", "zona", "direccion", "lat", "lon",
            "fecha_publicacion", "fecha_actualizacion", "fecha_fuente", "fotos", "inmobiliaria", "telefono",
            "descripcion"]
    r = {k: kw.get(k) for k in keys}
    r["fotos"] = r["fotos"] or []
    for k in ("lat", "lon"):
        try:
            r[k] = float(r[k]) if r[k] not in (None, "", 0, "0") else None
        except (TypeError, ValueError):
            r[k] = None
    return r
