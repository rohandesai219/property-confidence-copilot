"""Zero-dependency local server: python3 dev_server.py  ->  http://localhost:8000

Serves public/ and the same /api/* handlers the FastAPI app uses on Vercel.
"""
import json
import os
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from copilot import web

ROOT = Path(__file__).parent / "public"
ROUTES_GET = {"/api/health": web.health, "/api/societies": web.societies, "/api/report": web.report, "/api/lawyer-brief": web.brief}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(ROOT), **kw)

    def _send(self, code, body):
        data = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ROUTES_GET:
            return self._send(*ROUTES_GET[path]())
        return super().do_GET()

    def do_POST(self):
        route = {"/api/chat": web.chat, "/api/check": web.check}.get(self.path.split("?")[0])
        if not route:
            return self._send(404, {"error": "not found"})
        n = int(self.headers.get("Content-Length", 0) or 0)
        try:
            payload = json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            payload = {}
        self._send(*route(payload, self.client_address[0]))


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    print(f"Property Confidence Copilot running on http://localhost:{port}")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
