"""Receptor local: recibe POST con JSON desde la pestaña del navegador y lo guarda en raw/facebook/."""
import http.server, sys, re
from pathlib import Path

RAW = Path(__file__).resolve().parent.parent.parent / "raw" / "facebook"
RAW.mkdir(parents=True, exist_ok=True)

class H(http.server.BaseHTTPRequestHandler):
    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Private-Network", "true")
    def do_OPTIONS(self):
        self.send_response(204); self._cors(); self.end_headers()
    def do_POST(self):
        m = re.search(r"name=([A-Za-z0-9_\-]+)", self.path)
        name = m.group(1) if m else "sin_nombre"
        n = int(self.headers.get("Content-Length", 0))
        data = self.rfile.read(n)
        (RAW / f"{name}.json").write_bytes(data)
        self.send_response(200); self._cors(); self.end_headers()
        self.wfile.write(b"ok")
    def log_message(self, *a):
        pass

http.server.HTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 8765), H).serve_forever()
