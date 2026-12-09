import sys, re, json
def load_state(path):
    h = open(path, encoding='utf-8').read()
    m = re.search(r'<script id="result-state" type="application/json">(.*?)</script>', h, re.S)
    s = m.group(1)
    s = s.replace('&q;', '"').replace('&a;', '&').replace('&s;', "'").replace('&l;', '<').replace('&g;', '>')
    return json.loads(s)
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
