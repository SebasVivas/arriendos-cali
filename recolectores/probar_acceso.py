"""Prueba si cada portal responde a una descarga automática desde esta máquina.

Pide la primera página del listado de cada portal y dice si llegó contenido real
o una página de bloqueo. Sirve para saber qué portales pueden actualizarse desde
la nube (GitHub) y cuáles necesitan el Mac.

Uso: python3 recolectores/probar_acceso.py
"""
import time
import urllib.error
import urllib.request

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

WASI = ("/search?business_type%5B0%5D=for_rent&order_by=created_at&order=desc&page=1"
        "&for_sale=0&for_rent=1&for_temporary_rent=0&for_transfer=0&lax_business_type=1")

# (portal, url, texto que solo aparece si llegó el listado de verdad)
PRUEBAS = [
    ("fincaraiz", "https://www.fincaraiz.com.co/arriendo/casas-y-apartamentos/cali/valle-del-cauca", "searchFast"),
    ("metrocuadrado", "https://www.metrocuadrado.com/apartamento/arriendo/cali/?search=form&leaseRange=1200000"
                      "&leaseRange=2000000&roomList=2", "initialResults"),
    ("ciencuadras", "https://www.ciencuadras.com/arriendo/cali/casa-apartamento/desde-1200000/hasta-2000000", "results-"),
    ("puntopropiedad", "https://www.puntopropiedad.com/arriendo/apartamentos/cali/f_2-habitaciones,1200000-2000000-precio",
     "resemmedia"),
    ("elpais", "https://fincaraiz.elpais.com.co/avisos/alquiler/apartamentos/cali", "/avisos/"),
    ("bienco", "https://bienco.com.co/api/properties?city=76001&biz=1&perpage=50&page=1", '"data"'),
    ("unisa", "https://www.unisa.com.co/inmuebles", "data-url="),
    ("wasi (gerenciainmobiliariacali)", "https://gerenciainmobiliariacali.com" + WASI, "-alquiler-"),
    ("homlity (aycinmobiliarios)", "https://aycinmobiliarios.com/inmuebles/g/arriendo/c/cali/?pagina=1", "/inmueble"),
    ("arriendo.com", "https://arriendo.com/co/wp-json/wp/v2/properties?es_locations=179&per_page=5&page=1&_fields=id,link",
     '"link"'),
]

BLOQUEO = ("Just a moment", "challenge-platform", "cf-chl", "Access Denied", "captcha", "Attention Required")


def probar(url, marcador):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "es-CO,es;q=0.9"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            cuerpo, codigo = r.read().decode("utf-8", "replace"), r.status
    except urllib.error.HTTPError as e:
        cuerpo, codigo = e.read().decode("utf-8", "replace"), e.code
    except Exception as e:  # noqa: BLE001  la prueba reporta cualquier falla de red
        return "ERROR", 0, time.time() - t0, type(e).__name__
    if marcador in cuerpo:
        veredicto = "OK"
    elif any(b.lower() in cuerpo.lower() for b in BLOQUEO):
        veredicto = "BLOQUEADO"
    else:
        veredicto = "SIN LISTADO"
    return veredicto, codigo, time.time() - t0, f"{len(cuerpo) // 1024} KB"


if __name__ == "__main__":
    for portal, url, marcador in PRUEBAS:
        v, codigo, seg, detalle = probar(url, marcador)
        print(f"{portal:32} {v:12} http {codigo:<4} {seg:5.1f} s  {detalle}", flush=True)
        time.sleep(1)
