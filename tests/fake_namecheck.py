"""A fake of the shared name check (name-check of the single sign-on stack): POST /check {"names": [...]} ->
{"allowed": bool}. It refuses any name that contains a fake word ("badword1"): the real list is private and never in
this repository."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

FAKE_WORD = "badword1"


class FakeNameCheck:
    def __init__(self):
        self.down = False
        self.calls = []
        self.srv = None

    @property
    def url(self):
        return f"http://127.0.0.1:{self.srv.server_address[1]}"

    def start(self):
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)))
                fake.calls.append(body)
                if fake.down or self.path != "/check":
                    self.send_response(503 if fake.down else 404)
                    self.end_headers()
                    return
                ok = not any(FAKE_WORD in n.lower() for n in body["names"])
                out = json.dumps({"allowed": ok}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        return self

    def stop(self):
        self.srv.shutdown()
