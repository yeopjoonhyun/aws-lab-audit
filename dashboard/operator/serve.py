"""Serve only the operator UI and public OAuth settings on loopback."""
import argparse
import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATE = HERE.parents[1] / "infra/dev/dev.tfstate"


def settings(state):
    def resource(kind):
        return next(r for r in state["resources"] if r["type"] == kind)["instances"][0]["attributes"]

    domain = resource("aws_cognito_user_pool_domain")["domain"]
    api = state["outputs"]["endpoint"]["value"]
    if not re.fullmatch(r"lab-audit-dev-[a-f0-9]+", domain) or not re.fullmatch(
        r"https://[a-z0-9]+\.execute-api\.ap-southeast-2\.amazonaws\.com", api
    ):
        raise ValueError("Unexpected dev endpoint")
    return {"domain": f"https://{domain}.auth.ap-southeast-2.amazoncognito.com",
            "client": resource("aws_cognito_user_pool_client")["id"], "api": api,
            "project": resource("aws_lambda_function")["environment"][0]["variables"]["AUDIT_PROJECT"]}


def serve(config):
    routes = {
        "/": ("text/html", HERE / "index.html"),
        "/callback": ("text/html", HERE / "index.html"),
        "/operator.js": ("text/javascript", HERE / "operator.js"),
        "/style.css": ("text/css", HERE.parent / "style.css"),
        "/operator.css": ("text/css", HERE / "operator.css"),
        "/settings": ("application/json", None),
    }

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # OAuth callback URLs contain one-time codes.

        def do_GET(self):
            path = self.path.partition("?")[0]
            if self.headers.get("Host") != "localhost:5173" or path not in routes:
                self.send_error(404)
                return
            mime, file = routes[path]
            body = file.read_bytes() if file else json.dumps(config).encode()
            self.send_response(200)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", "default-src 'self'; base-uri 'none'; "
                             "frame-ancestors 'none'; object-src 'none'; connect-src 'self' "
                             + config["api"] + " " + config["domain"])
            self.end_headers()
            self.wfile.write(body)

    with ThreadingHTTPServer(("127.0.0.1", 5173), Handler) as server:
        print("http://localhost:5173", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--test", action="store_true", help="Use mock browser test endpoints")
    if parser.parse_args().test:
        serve({"api": "https://api.invalid", "domain": "https://login.invalid",
               "client": "demo", "project": "demo"})
    else:
        if not STATE.exists() or not json.loads(STATE.read_text()).get("outputs"):
            parser.error("Deploy the dev infrastructure first or run with --test for check.cjs")
        serve(settings(json.loads(STATE.read_text())))
