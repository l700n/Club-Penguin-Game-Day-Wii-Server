import os
import socket
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import gameday

APP_NAME = "gdserver"
HOST = "0.0.0.0"
PORT = 80
RAW_PORTS = (443, 8080, 8000)
DEBUG = "--debug" in sys.argv[1:] or os.environ.get("GD_DEBUG") == "1"


class Server(ThreadingHTTPServer):
    allow_reuse_address = os.name != "nt"


class Handler(BaseHTTPRequestHandler):
    def version_string(self):
        return "Nintendo Wii (http)"

    def log_message(self, fmt, *args):
        gameday.log(f"{self.client_address[0]} - - [{self.log_date_time_string()}] {fmt % args}")

    def reply(self, body, ctype="text/plain", extra=None):
        self.send_response(200)
        self.send_header("Content-type", ctype)
        self.send_header("NODE", "wifiappe1")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        gameday.dlog(f"\n[GET] {self.headers.get('Host')}{self.path}")
        self.reply(b"ok", "text/html", {"X-Organization": "Nintendo"})

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0) or 0)
        except ValueError:
            length = 0
        raw = self.rfile.read(length).decode("latin-1")
        host = (self.headers.get("Host") or "").split(",")[0].strip()
        path = self.path.split("?")[0]
        gameday.dlog("\n" + "=" * 60)
        gameday.dlog(f"[POST] {host}{self.path}   from {self.client_address[0]}")

        if path == "/ac":
            self.reply(gameday.handle_ac(raw))
        elif path == "/pr":
            self.reply(gameday.handle_pr(raw))
        elif path.endswith("submit.php"):
            self.reply(gameday.handle_submit(raw))
        else:
            gameday.dlog("  (unknown path) raw body: " + raw)
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()


def raw_listener(port):
    sk = socket.socket()
    if os.name != "nt":
        sk.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sk.bind(("0.0.0.0", port))
    except OSError as e:
        gameday.dlog(f"(cannot listen on {port}: {e} i might be deaf)")
        return
    sk.listen(5)

    def loop():
        while True:
            c, a = sk.accept()
            c.settimeout(3)
            try:
                d = c.recv(4096)
            except Exception:
                d = b""
            gameday.dlog(f"RAW CONNECTION on port {port} from {a}: {d[:200]!r}")
            c.close()

    threading.Thread(target=loop, daemon=True).start()


def banner():
    print(f" * Serving Game Day server '{APP_NAME}'")
    if HOST == "0.0.0.0":
        print(" * Running on all addresses (0.0.0.0)")
        print(f" * Running on http://127.0.0.1:{PORT}")
    else:
        print(f" * Running on http://{HOST}:{PORT}")
    if DEBUG:
        print(f" * DEBUG mode on. Raw listeners on ports {', '.join(str(p) for p in RAW_PORTS)}")
    print("Press CTRL+C to quit", flush=True)


if __name__ == "__main__":
    gameday.set_debug(DEBUG)
    try:
        try:
            server = Server((HOST, PORT), Handler)
        except OSError as e:
            print(f"Cannot listen on port {PORT}: {e}")
            print("Something else is already using this port.")
            sys.exit(1)
        for p in RAW_PORTS:
            raw_listener(p)
        banner()
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nExiting")
