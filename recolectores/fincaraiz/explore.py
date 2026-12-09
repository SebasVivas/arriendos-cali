import json
import re
import sys
from pathlib import Path


def load_next(path):
    html = Path(path).read_text(encoding="utf-8", errors="replace")
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        return None, html
    return json.loads(m.group(1)), html


def walk(obj, path="", depth=0, maxdepth=4, out=None):
    if out is None:
        out = []
    if depth > maxdepth:
        return out
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = f"{path}.{k}"
            if isinstance(v, (dict, list)):
                out.append(f"{p} : {type(v).__name__}({len(v)})")
                walk(v, p, depth + 1, maxdepth, out)
            else:
                s = repr(v)
                out.append(f"{p} = {s[:120]}")
    elif isinstance(obj, list):
        if obj:
            walk(obj[0], path + "[0]", depth + 1, maxdepth, out)
    return out


if __name__ == "__main__":
    data, html = load_next(sys.argv[1])
    mode = sys.argv[2] if len(sys.argv) > 2 else "tree"
    if mode == "tree":
        maxd = int(sys.argv[3]) if len(sys.argv) > 3 else 4
        for line in walk(data, maxdepth=maxd):
            print(line)
    elif mode == "path":
        cur = data
        for part in sys.argv[3].split("."):
            if part == "":
                continue
            if isinstance(cur, list):
                cur = cur[int(part)]
            else:
                cur = cur[part]
        print(json.dumps(cur, ensure_ascii=False, indent=1)[: int(sys.argv[4]) if len(sys.argv) > 4 else 20000])
    elif mode == "links":
        links = sorted(set(re.findall(r'href="([^"]+)"', html)))
        for l in links:
            print(l)
    elif mode == "grep":
        s = json.dumps(data, ensure_ascii=False)
        for m in re.finditer(sys.argv[3], s):
            a = max(0, m.start() - 150)
            print(s[a: m.end() + 150])
            print("----")
