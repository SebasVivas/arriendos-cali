"""Pedidos de busqueda de avisos nuevos, guardados en Supabase (tabla pedidos).

El boton "Buscar nuevos" de la pagina crea un pedido en estado 'pendiente'. Un trigger en
Supabase lanza al instante este proceso en GitHub Actions (workflow_dispatch); la revision
programada cada 10 minutos queda de respaldo. Si hay pedidos pendientes (o es la busqueda
diaria o una corrida manual), los pasa a 'buscando', corre actualizar.py y al final los
cierra como 'listo' o 'error'. Usa la misma clave publica de la pagina (supabase.json).

Uso:
    python3 pedidos.py decidir --evento schedule --cron "7 11 * * *"
    python3 pedidos.py decidir --evento workflow_dispatch --origen boton
    python3 pedidos.py cerrar --ids 4,5 --estado listo --nuevos 7
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
SB = json.loads((RAIZ / "supabase.json").read_text(encoding="utf-8"))
CRON_DIARIO = "7 11 * * *"          # 6:07 a. m. en Colombia; debe coincidir con .github/workflows/actualizar.yml
MINUTOS_COLGADO = 90                # un pedido 'buscando' mas viejo que esto quedo huerfano


def api(metodo, ruta, cuerpo=None, prefer="return=representation"):
    h = {"apikey": SB["key"], "Content-Type": "application/json", "Prefer": prefer}
    if not SB["key"].startswith("sb_"):
        h["Authorization"] = "Bearer " + SB["key"]
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    req = urllib.request.Request(f"{SB['url']}/rest/v1/{ruta}", data=datos, headers=h, method=metodo)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            texto = r.read().decode()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Supabase respondio {e.code} en {metodo} {ruta}: {e.read().decode()[:300]}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"Supabase no respondio en {metodo} {ruta}: {e.reason}") from e
    return json.loads(texto) if texto.strip() else None


def ahora():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def escribir_salida(**kv):
    linea = "".join(f"{k}={v}\n" for k, v in kv.items())
    print(linea, end="")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(linea)


def decidir(evento, cron, origen_pedido=""):
    """Nunca hace fallar la corrida: si Supabase no responde, la busqueda diaria o manual igual corre
    (sin pedido que cerrar) y la revision de cada 10 minutos simplemente no busca."""
    try:
        # Un pedido que quedo 'buscando' por una corrida que murio se cierra como error
        limite = (datetime.now(timezone.utc) - timedelta(minutes=MINUTOS_COLGADO)).strftime("%Y-%m-%dT%H:%M:%SZ")   # sin "+": en la URL se leeria como espacio
        api("PATCH", f"pedidos?estado=eq.buscando&creado=lt.{limite}",
            {"estado": "error", "detalle": "la busqueda no termino", "terminado": ahora()}, prefer="return=minimal")
    except RuntimeError as e:
        print(f"aviso: {e}", file=sys.stderr)

    pendientes = []
    try:
        pendientes = api("GET", "pedidos?estado=eq.pendiente&select=id&order=id")
    except RuntimeError as e:
        print(f"aviso: no se pudieron leer los pedidos: {e}", file=sys.stderr)

    # Si hay pedidos esperando, se atienden esos. Un disparo del boton sin pedidos pendientes (otro
    # clic que ya atendio una corrida anterior) no vuelve a buscar.
    a_mano = evento == "workflow_dispatch" and origen_pedido != "boton"
    if pendientes or a_mano or (evento == "schedule" and cron == CRON_DIARIO):
        if pendientes:
            ids = ",".join(str(p["id"]) for p in pendientes)
            try:
                api("PATCH", f"pedidos?id=in.({ids})", {"estado": "buscando"}, prefer="return=minimal")
            except RuntimeError as e:
                print(f"aviso: {e}", file=sys.stderr)
            return escribir_salida(buscar="true", ids=ids, origen="boton")
        origen = "manual" if evento == "workflow_dispatch" else "diario"
        try:
            ids = str(api("POST", "pedidos", {"origen": origen, "estado": "buscando", "persona": None})[0]["id"])
        except RuntimeError as e:
            print(f"aviso: no se pudo anotar el pedido, se busca igual: {e}", file=sys.stderr)
            ids = ""
        return escribir_salida(buscar="true", ids=ids, origen=origen)

    escribir_salida(buscar="false", ids="", origen="")


def cerrar(ids, estado, nuevos, detalle):
    if not ids:
        return
    cambio = {"estado": estado, "terminado": ahora(), "detalle": (detalle or None)}
    if nuevos is not None:
        cambio["nuevos"] = nuevos
    try:
        api("PATCH", f"pedidos?id=in.({ids})", cambio, prefer="return=minimal")
        print(f"pedidos {ids} -> {estado}")
    except RuntimeError as e:   # la pagina ya quedo publicada; no marcar la corrida como fallida por esto
        print(f"aviso: no se pudo cerrar el pedido: {e}", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="accion", required=True)
    d = sub.add_parser("decidir")
    d.add_argument("--evento", required=True)
    d.add_argument("--cron", default="")
    d.add_argument("--origen", default="", help="'boton' cuando lo lanza el trigger de Supabase")
    c = sub.add_parser("cerrar")
    c.add_argument("--ids", default="")
    c.add_argument("--estado", choices=["listo", "error"], required=True)
    c.add_argument("--nuevos", type=int)
    c.add_argument("--detalle", default="")
    a = ap.parse_args()
    if a.accion == "decidir":
        decidir(a.evento, a.cron, a.origen)
    else:
        cerrar(a.ids, a.estado, a.nuevos, a.detalle)


if __name__ == "__main__":
    main()
