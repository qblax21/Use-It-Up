"""
Tiny loopback-only proxy in front of Ollama.

Why: Ollama (while bound to 127.0.0.1) rejects requests whose Host header isn't localhost / *.local, which is
exactly what `tailscale serve` sends (your .ts.net name) -> HTTP 403. This proxy forwards everything to Ollama
with the Host header rewritten to "localhost:<ollama port>".

CORS is handled here too: the browser's Origin header is NOT passed on, so Ollama's own OLLAMA_ORIGINS allow-list can
never answer 403 to the app (it did, on 2026-12-06, after Ollama restarted with a short list that lacked the Pages
site), and the proxy answers preflights and adds Access-Control-Allow-Origin itself. This is no wider than before:
the proxy only listens on 127.0.0.1 and is reached through `tailscale serve` (tailnet only).

It also answers GET /useitup/gpu itself (never forwarded): how busy the GPU is with *other* programs, so the app
can use the faster model while a game or sim is running (see gpu_watch.py, which must sit next to this file).

Usage:  pythonw ollama-proxy.py [listen_port] [ollama_port]      (defaults: 11436 11434)
Listens on 127.0.0.1 only — never reachable from the network except through `tailscale serve`.
"""
import http.client
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

LISTEN = int(sys.argv[1]) if len(sys.argv) > 1 else 11436
UPSTREAM = int(sys.argv[2]) if len(sys.argv) > 2 else 11434
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from gpu_watch import GpuWatch
    WATCH, WATCH_ERR = GpuWatch(), None
except Exception as e:                     # not Windows / no GPU counters: the app then just skips the check
    WATCH, WATCH_ERR = None, str(e)
CORS_ALLOW_HEADERS = "content-type, authorization"
HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers",
       "transfer-encoding", "upgrade", "host", "content-length"}


class Proxy(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"          # close the connection to end each response (also works for streaming)

    def log_message(self, *args):
        pass

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")

    def _gpu(self):
        try:
            info = WATCH.snapshot() if WATCH else {'available': False, 'error': WATCH_ERR}
        except Exception as e:
            info = {'available': False, 'error': str(e)}
        body = json.dumps(info).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _forward(self):
        if self.command == "GET" and self.path.split("?")[0].rstrip("/") == "/useitup/gpu":
            return self._gpu()
        if self.command == "OPTIONS":      # preflight: answered here, never forwarded
            self.send_response(204)
            self._cors()
            self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, HEAD, PATCH, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", self.headers.get("Access-Control-Request-Headers") or CORS_ALLOW_HEADERS)
            self.send_header("Access-Control-Max-Age", "600")
            if self.headers.get("Access-Control-Request-Private-Network"):
                self.send_header("Access-Control-Allow-Private-Network", "true")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0)) or None
        headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP and k.lower() != "origin"}
        headers["Host"] = f"localhost:{UPSTREAM}"
        if body is not None:
            headers["Content-Length"] = str(len(body))
        conn = http.client.HTTPConnection("127.0.0.1", UPSTREAM, timeout=900)
        try:
            conn.request(self.command, self.path, body=body, headers=headers)
            resp = conn.getresponse()
            self.send_response(resp.status, resp.reason)
            for k, v in resp.getheaders():
                if k.lower() not in HOP and not k.lower().startswith("access-control-"):
                    self.send_header(k, v)
            self._cors()
            self.end_headers()
            self.wfile.flush()
            # read1 hands over whatever has arrived (read(n) would wait for n bytes, holding back the first ~70 tokens).
            # If the phone gives up (first-token timeout, closed tab), the write fails and we close the Ollama
            # connection below, which makes Ollama stop generating instead of finishing an answer nobody reads
            # (and keeping the fallback model waiting for the GPU).
            while True:
                chunk = resp.read1(65536)
                if not chunk:
                    break
                self.wfile.write(chunk)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass                           # client went away
        except Exception as e:             # Ollama down etc.
            try:
                self.send_error(502, f"Ollama unreachable: {e}")
            except Exception:
                pass
        finally:
            conn.close()

    do_GET = do_POST = do_PUT = do_DELETE = do_HEAD = do_OPTIONS = do_PATCH = _forward


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", LISTEN), Proxy).serve_forever()
