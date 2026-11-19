"""Local HTTP companion that plans SVGs for the Pi-hosted Plotter Hub UI."""

import argparse
import http.client
import json
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

try:
    from .plan_svg import plan
except ImportError:
    from plan_svg import plan


MAX_UPLOAD_BYTES = 256 * 1024 * 1024
PLAN_LOCK = threading.Lock()
DEFAULT_PLOTTERHUB_URL = "http://[2003:cc:5f20:7d3:ba27:ebff:feec:87a3]"
DEFAULT_ALLOWED_ORIGINS = (
    "http://127.0.0.1:38473",
    "http://my-raspi.local",
    "http://plotterhub.local",
    "http://[2003:cc:5f20:7d3:ba27:ebff:feec:87a3]",
)


class PlannerHandler(BaseHTTPRequestHandler):
    server_version = "PlotterHubPlanner/1.0"

    def _origin_allowed(self) -> bool:
        origin = self.headers.get("Origin")
        return not origin or origin in self.server.allowed_origins

    def _cors(self) -> None:
        origin = self.headers.get("Origin")
        if origin and self._origin_allowed():
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Private-Network", "true")

    def _error(self, status: int, message: str) -> None:
        body = message.encode("utf-8")
        self.send_response(status)
        self._cors()
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        if not self._origin_allowed():
            self._error(403, "Planner request origin is not allowed")
            return
        self.send_response(204)
        self._cors()
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header(
            "Access-Control-Allow-Headers",
            "Content-Type, X-Source-Filename",
        )
        self.end_headers()

    def do_GET(self) -> None:
        if urlparse(self.path).path == "/health":
            if not self._origin_allowed():
                self._error(403, "Planner request origin is not allowed")
                return
            body = b'{"ok":true}'
            self.send_response(200)
            self._cors()
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self._proxy_to_plotterhub()

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path != "/plan":
            self._proxy_to_plotterhub()
            return
        if not self._origin_allowed():
            self._error(403, "Planner request origin is not allowed")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            model = int(parse_qs(parsed.query).get("model", ["2"])[0])
        except ValueError:
            self._error(400, "Invalid content length or plotter model")
            return
        if length <= 0 or length > MAX_UPLOAD_BYTES or model not in range(1, 9):
            self._error(400, "Invalid SVG size or plotter model")
            return
        if not PLAN_LOCK.acquire(blocking=False):
            self._error(409, "The local planner is already busy")
            return
        try:
            with tempfile.TemporaryDirectory(prefix="plotterhub-planner-") as temp:
                source = Path(temp) / "input.svg"
                output = Path(temp) / "output.plob.svg"
                remaining = length
                with source.open("wb") as destination:
                    while remaining:
                        chunk = self.rfile.read(min(1024 * 1024, remaining))
                        if not chunk:
                            raise ValueError("Upload ended before Content-Length")
                        destination.write(chunk)
                        remaining -= len(chunk)
                plan(source, output, model)
                size = output.stat().st_size
                self.send_response(200)
                self._cors()
                self.send_header("Content-Type", "image/svg+xml")
                self.send_header("Content-Length", str(size))
                self.send_header("Content-Disposition", 'attachment; filename="output.plob.svg"')
                self.end_headers()
                with output.open("rb") as result:
                    while chunk := result.read(1024 * 1024):
                        self.wfile.write(chunk)
        except Exception as error:
            self._error(500, f"Planning failed: {error}")
        finally:
            PLAN_LOCK.release()

    def do_PATCH(self) -> None:
        self._proxy_to_plotterhub()

    def do_DELETE(self) -> None:
        self._proxy_to_plotterhub()

    def _proxy_to_plotterhub(self) -> None:
        """Stream one browser request to the configured PlotterHub server."""
        target = urlparse(self.server.plotterhub_url)
        connection = http.client.HTTPConnection(
            target.hostname, target.port or 80, timeout=120)
        try:
            connection.putrequest(
                self.command, self.path, skip_host=True, skip_accept_encoding=True)
            for key, value in self.headers.items():
                if key.lower() not in {"host", "connection", "accept-encoding"}:
                    connection.putheader(key, value)
            connection.putheader("Host", target.netloc)
            connection.putheader("Accept-Encoding", "identity")
            connection.endheaders()

            remaining = int(self.headers.get("Content-Length", "0"))
            while remaining:
                chunk = self.rfile.read(min(1024 * 1024, remaining))
                if not chunk:
                    raise ConnectionError("Browser upload ended early")
                connection.send(chunk)
                remaining -= len(chunk)

            response = connection.getresponse()
            body = None
            if (self.command == "GET" and urlparse(self.path).path == "/"
                    and "text/html" in (response.getheader("Content-Type") or "")):
                body = response.read()
                config = (
                    "<script>window.PLOTTERHUB_ORIGIN="
                    f"{json.dumps(self.server.plotterhub_url.rstrip('/'))};</script>"
                ).encode()
                body = body.replace(b"<head>", b"<head>" + config, 1)

            self.send_response(response.status, response.reason)
            for key, value in response.getheaders():
                if key.lower() not in {"connection", "transfer-encoding", "content-length"}:
                    self.send_header(key, value)
            if body is not None:
                self.send_header("Content-Length", str(len(body)))
            elif response.getheader("Content-Length"):
                self.send_header("Content-Length", response.getheader("Content-Length"))
            self.end_headers()

            if body is not None:
                self.wfile.write(body)
            else:
                while chunk := response.read(1024 * 1024):
                    self.wfile.write(chunk)
        except Exception as error:
            if not self.wfile.closed:
                self._error(502, f"PlotterHub proxy failed: {error}")
        finally:
            connection.close()

    def log_message(self, format_string: str, *args) -> None:
        print(f"{self.client_address[0]} - {format_string % args}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=38473)
    parser.add_argument("--allow-origin", action="append", dest="allowed_origins")
    parser.add_argument("--plotterhub-url", default=DEFAULT_PLOTTERHUB_URL)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), PlannerHandler)
    server.allowed_origins = frozenset(args.allowed_origins or DEFAULT_ALLOWED_ORIGINS)
    server.plotterhub_url = args.plotterhub_url
    print(f"Plotter Hub local planner: http://127.0.0.1:{args.port}", flush=True)
    print(f"Proxying Plotter Hub: {server.plotterhub_url}", flush=True)
    print(f"Allowed Plotter Hub origins: {', '.join(sorted(server.allowed_origins))}", flush=True)
    print("Keep this window open while using Plan locally. Press Ctrl+C to stop.", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
