"""Shows the index page on this computer alone, with its Alerts and Approvals live from the folder the connector writes to."""
import http.server
import json
import pathlib
import secrets
import subprocess
import sys
import tempfile
import threading

from systemizer.services.hints.HintLogService import NAME as RECORD
from systemizer.services.notices import NoticeService as notices
from systemizer.services.notices import NoticeStoreService as store
from systemizer.services.pages.SystemPageService import STORE_KEY
from systemizer.services.registers import SystemRegistryService as register

HERE, PORT = "127.0.0.1", 8787
# More than any answer the page sends.
MOST_BYTES = 20000


class Index:
    """The page as the register gives it, built again when a register file has changed."""
    def __init__(self):
        self.lock, self.of, self.page = threading.Lock(), None, ""

    def files(self):
        folders = [register.home(), register.private_home()]
        paths = [f / name for f in folders if f for name in (register.NAME, RECORD)] + sorted((register.home() / "page").glob("*"))
        return [(str(path), path.stat().st_mtime_ns) for path in paths if path.is_file()]

    def html(self):
        with self.lock:
            now = self.files()
            if now != self.of:
                # Charts are laid out in processes of their own, which a server with threads cannot start safely, so the
                # page is built by the command that writes one.
                with tempfile.TemporaryDirectory() as work:
                    target = pathlib.Path(work) / "index.html"
                    done = subprocess.run([sys.executable, "-m", "systemizer", "page", str(target), "--at", str(register.home())],
                                          capture_output=True, text=True, encoding="utf-8")
                    if done.returncode:
                        sys.exit(done.stderr.strip() or done.stdout.strip())
                    self.page, self.of = target.read_text(encoding="utf-8"), now
            return self.page


def handler(index, key, port):
    class Handler(http.server.BaseHTTPRequestHandler):
        def send(self, code, body, kind="application/json"):
            data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
            self.send_response(code)
            for name, value in (("Content-Type", f"{kind}; charset=utf-8"), ("Content-Length", str(len(data))), ("Cache-Control", "no-store"),
                                # No other site may show this page in a frame and borrow the owner's click.
                                ("X-Frame-Options", "DENY"), ("Referrer-Policy", "no-referrer"), ("X-Content-Type-Options", "nosniff")):
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(data)

        def ours(self, keyed):
            """Whether the request came to this address by its own name and, past the page itself, carries the page's key."""
            if self.headers.get("Host") not in (f"{HERE}:{port}", f"localhost:{port}"):
                return False
            return not keyed or secrets.compare_digest(self.headers.get("X-Systemizer-Key", "").encode(), key.encode())

        def do_GET(self):
            if not self.ours(self.path != "/"):
                self.send(403, {"refused": "Not this page."})
            elif self.path == "/":
                try:
                    self.send(200, index.html().replace(STORE_KEY, STORE_KEY.replace("></", f">{key}</"), 1), "text/html")
                except SystemExit as why:
                    self.send(500, str(why), "text/plain")
            elif self.path == "/notices":
                self.send(200, {page: store.every(page) for page in store.PAGES})
            else:
                self.send(404, {"refused": "Nothing is here."})

        def do_POST(self):
            if not self.ours(True) or self.path != "/answer":
                self.send(403, {"refused": "Not this page."})
                return
            try:
                size = int(self.headers.get("Content-Length") or 0)
                if not 0 < size <= MOST_BYTES:
                    raise ValueError
                values = json.loads(self.rfile.read(size))
                if not isinstance(values, dict):
                    raise ValueError
                self.send(200, notices.answer(values))
            except ValueError:
                self.send(400, {"refused": "The answer could not be read."})
            except notices.Refused as why:
                self.send(409, {"refused": str(why)})

        def log_message(self, *_):
            """The page asks every few seconds, so nothing is logged."""
    return Handler


def serve(port=PORT):
    if store.index():
        sys.exit(f"The register's `index` keeps the alerts and approvals of this setup. Open it there: {store.index()}")
    index = Index()
    index.html()
    try:
        server = http.server.ThreadingHTTPServer((HERE, port), handler(index, secrets.token_urlsafe(24), port))
    except OSError as fault:
        sys.exit(f"Port {port} cannot be used: {fault.strerror}. Name another: systemizer serve {port + 1}")
    print(f"index: http://{HERE}:{port} (Ctrl+C stops it)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
