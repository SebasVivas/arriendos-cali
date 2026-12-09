"""Paginas SSR de Ciencuadras: descarga por HTTP simple y lectura del estado embebido.
Uso: python3 -I state.py <pagina.html>   (imprime la estructura del estado)"""
import sys, re, json, gzip, time, urllib.request, urllib.error

UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
PAUSA = 1.2           # segundos minimos entre peticiones (todas van a www.ciencuadras.com)
_ultima = [0.0]


class FallaPortal(Exception):
    """El portal no respondio como se esperaba: red, bloqueo o pagina sin el estado esperado."""


def bajar(url, timeout=40, intentos=3):
    """GET con pausa minima entre peticiones, gzip y reintentos moderados. Devuelve los bytes del cuerpo."""
    error = None
    for n in range(intentos):
        espera = _ultima[0] + PAUSA - time.monotonic()
        if espera > 0:
            time.sleep(espera)
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept-Language': 'es-CO,es;q=0.9',
                                                       'Accept-Encoding': 'gzip'})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read()
                if resp.headers.get('Content-Encoding') == 'gzip':
                    body = gzip.decompress(body)
            return body
        except urllib.error.HTTPError as e:
            error = f'HTTP {e.code}'
            if e.code in (404, 410):      # el aviso ya no existe: reintentar no sirve
                break
        except Exception as e:            # red, timeout, gzip corrupto
            error = f'{type(e).__name__}: {e}'
        finally:
            _ultima[0] = time.monotonic()
        if n < intentos - 1:
            time.sleep(5 * (n + 1))
    raise FallaPortal(f'{url}: {error}')


def parse_state(h, script_id='result-state'):
    """Estado JSON embebido en <script id=script_id>; None si la pagina no lo trae."""
    m = re.search(r'<script id="' + script_id + r'" type="application/json">(.*?)</script>', h, re.S)
    if not m:
        return None
    s = m.group(1)
    s = s.replace('&q;', '"').replace('&a;', '&').replace('&s;', "'").replace('&l;', '<').replace('&g;', '>')
    return json.loads(s)


def load_state(path):
    d = parse_state(open(path, encoding='utf-8').read())
    if d is None:
        raise ValueError(f'{path}: la pagina no trae result-state')
    return d


if __name__ == '__main__':
    d = load_state(sys.argv[1])
    def walk(o, p='', depth=0):
        if depth > 4: return
        if isinstance(o, dict):
            for k, v in o.items():
                t = type(v).__name__
                ln = len(v) if isinstance(v, (list, dict, str)) else ''
                print('  '*depth + f'{k}: {t} {ln}' + (f' = {v!r}'[:120] if not isinstance(v,(list,dict)) else ''))
                walk(v, p+'.'+k, depth+1)
        elif isinstance(o, list) and o:
            walk(o[0], p+'[0]', depth+1)
    walk(d)
