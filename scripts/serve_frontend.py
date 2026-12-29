"""Local static frontend with the same /api proxy used by Vercel.

Run separately from backend/run.py: python scripts/serve_frontend.py
"""
import argparse
import http.client
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"
HOP_HEADERS = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
               "te", "trailer", "transfer-encoding", "upgrade", "host", "content-length"}


def handler_for(api_origin):
    upstream = urlsplit(api_origin)
    if upstream.scheme not in {"http", "https"} or not upstream.hostname or upstream.path not in {"", "/"}:
        raise ValueError("API origin must be an http(s) host without a path.")

    class FrontendHandler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(FRONTEND), **kwargs)

        def proxy(self):
            size = int(self.headers.get("Content-Length", "0"))
            if size > 6 * 1024 * 1024:
                self.send_error(413)
                return
            body = self.rfile.read(size) if size else None
            headers = {key: value for key, value in self.headers.items() if key.lower() not in HOP_HEADERS}
            connection_type = http.client.HTTPSConnection if upstream.scheme == "https" else http.client.HTTPConnection
            connection = connection_type(upstream.hostname, upstream.port, timeout=90)
            try:
                connection.request(self.command, self.path, body=body, headers=headers)
                response = connection.getresponse()
                data = response.read()
                self.send_response(response.status)
                for key, value in response.getheaders():
                    if key.lower() not in HOP_HEADERS:
                        self.send_header(key, value)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(data)
            except (OSError, http.client.HTTPException):
                self.send_error(502, "Start backend/run.py before making API requests.")
            finally:
                connection.close()

        def do_GET(self):
            if urlsplit(self.path).path.startswith("/api/"):
                return self.proxy()
            return super().do_GET()

        def do_HEAD(self):
            if urlsplit(self.path).path.startswith("/api/"):
                return self.proxy()
            return super().do_HEAD()

        def do_POST(self):
            if urlsplit(self.path).path.startswith("/api/"):
                return self.proxy()
            self.send_error(405)

        do_PUT = do_POST
        do_PATCH = do_POST
        do_DELETE = do_POST
        do_OPTIONS = do_POST

    return FrontendHandler


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=5500)
    parser.add_argument("--api", default="http://127.0.0.1:5000")
    args = parser.parse_args()
    print(f"Frontend: http://127.0.0.1:{args.port}/ -> API: {args.api}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", args.port), handler_for(args.api)).serve_forever()
