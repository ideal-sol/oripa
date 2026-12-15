"""Exercise the reviewed vhost in a disposable Nginx instance on loopback."""
import base64
import hashlib
from http.server import BaseHTTPRequestHandler
import os
from pathlib import Path
import shutil
import socket
import json
import socketserver
import ssl
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[2]


class Reply(BaseHTTPRequestHandler):
    def do_GET(self):
        self.rfile.read(int(self.headers.get("Content-Length", "0")))
        if self.path.endswith(("0005", "/burst.woff2")):
            time.sleep(.04)  # Exercise a full local listener backlog.
        if self.path.startswith("/__nextjs_font/") and self.headers.get("Origin") != "http://127.0.0.1:8000":
            self.send_error(403)
            return
        if self.headers.get("Upgrade"):
            self.protocol_version = "HTTP/1.1"
            if (self.headers.get("Origin") != "http://127.0.0.1:8000"
                    or self.headers.get("Host") != "127.0.0.1:8000"
                    or "Cookie" in self.headers or "Authorization" in self.headers):
                self.send_error(403)
                return
            key = self.headers["Sec-WebSocket-Key"] + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
            self.send_response(101)
            self.send_header("Connection", "Upgrade")
            self.send_header("Upgrade", "websocket")
            self.send_header("Sec-WebSocket-Accept", base64.b64encode(hashlib.sha1(key.encode()).digest()).decode())
            self.send_header("Set-Cookie", "blocked=true")
            self.end_headers()
            payload = self.server.service.encode()
            self.wfile.write(bytes([129, len(payload)]) + payload)
            return
        if self.path.startswith(("/api/v2/content/assets/", "/api/v2/catalog/presentation-assets/")):
            if any(k in self.headers for k in ("Cookie", "Authorization", "X-XSRF-TOKEN")):
                self.send_error(400)
                return
            if "0003" in self.path or (self.server.service == "api" and "0001" not in self.path):
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html" if "0004" in self.path else "image/png")
            self.send_header("Set-Cookie", "blocked=true")
            self.end_headers()
            if self.command == "GET":
                self.wfile.write(self.server.service.encode())
            return
        self.send_response(200)
        if self.path == "/html":
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<html><head></head><body></body></html>")
            return
        self.send_header("Set-Cookie", "__Host-oripa_user_session=test; Path=/; Secure; HttpOnly")
        self.send_header("Set-Cookie", "unrelated=blocked; Secure; Path=/")
        self.end_headers()
        self.wfile.write(json.dumps([self.server.service, self.path, self.headers.get("Authorization"),
                                     self.headers.get("Cookie"), self.headers.get("X-XSRF-TOKEN")]).encode())

    do_POST = do_GET
    do_HEAD = do_GET

    def log_message(self, *args):
        pass


@unittest.skipUnless(shutil.which("nginx") and shutil.which("openssl") and shutil.which("node"), "requires nginx and openssl")
class IngressTest(unittest.TestCase):
    def test_browser_routes_and_auth(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            root.chmod(0o755)
            active = root / "active"
            active.mkdir()
            (active / "revision.json").write_text('{"generation":"fixture"}')
            for svc in ("storefront", "admin", "api", "formal"):
                server = socketserver.UnixStreamServer(str(active / svc), Reply)
                self.addCleanup(server.server_close)
                self.addCleanup(server.shutdown)
                server.service = svc
                os.chmod(active / svc, 0o666)
                threading.Thread(target=server.serve_forever, daemon=True).start()
            subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
                            "-subj", "/CN=localhost", "-addext", "subjectAltName=IP:127.0.0.1",
                            "-days", "1", "-keyout", str(root / "privkey.pem"),
                            "-out", str(root / "fullchain.pem")], check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            digest = subprocess.check_output(["openssl", "passwd", "-apr1", "-stdin"], input=b"fixture\n")
            users = root / "users"
            users.write_bytes(b"test:" + digest)
            users.chmod(0o644)
            machine = root / "probe"
            machine.write_bytes(b"machine:" + digest)
            machine.chmod(0o644)
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            src = ROOT / "scripts/ops/fast_preview"
            maps = (src / "nginx.conf").read_text()
            server = (src / "nginx-server.conf").read_text()
            maps = maps.replace("/etc/nginx/oldtest-storefront.htpasswd", str(users))
            maps = maps.replace("/etc/nginx/oldtest-fast.htpasswd", str(machine))
            server = server.replace("/var/lib/oldtest-fast-preview", tmp)
            server = server.replace("/run/oldtest-fast-gateway/http", tmp + "/gateway")
            conf = maps + f"""
            server {{
                listen 127.0.0.1:{port} ssl;
                server_name test.luxe-pack.biz admin-test.luxe-pack.biz;
                ssl_certificate {root}/fullchain.pem;
                ssl_certificate_key {root}/privkey.pem;
                {server}
                location / {{
                    proxy_set_header Authorization "";
                    proxy_pass http://unix:{active}/formal:;
                }}
            }}
            """
            gateway = subprocess.Popen(["node", str(src / "gateway.mjs"), tmp, tmp + "/gateway", str(active / "formal")])
            self.addCleanup(gateway.wait, 5)
            self.addCleanup(gateway.terminate)
            for _ in range(300):
                if (root / "gateway").is_socket():
                    break
                time.sleep(.04)
            self.assertTrue((root / "gateway").is_socket())
            (root / "gateway").chmod(0o666)
            paths = " ".join(f"{kind}_temp_path {tmp}/{kind};" for kind in
                             ("client_body", "proxy", "fastcgi", "uwsgi", "scgi"))
            (root / "nginx.conf").write_text("daemon off; master_process off; pid " + tmp +
                "/pid; error_log stderr; events {} http { access_log off; " + paths + conf + "}")
            with subprocess.Popen(["nginx", "-p", tmp, "-c", str(root / "nginx.conf")],
                                  stderr=subprocess.PIPE) as proc:
                try:
                    for _ in range(100):
                        if (root / "pid").exists() or proc.poll() is not None:
                            break
                        time.sleep(.03)
                    if proc.poll() is not None:
                        self.fail(proc.stderr.read().decode())
                    tls = ssl.create_default_context(cafile=str(root / "fullchain.pem"))
                    def fetch(host, path, auth=False, fast=False, method="GET", origin=None, probe=False):
                        headers = {"Host": host + ".luxe-pack.biz",
                                   "Cookie": "__Host-oripa_user_session=formal; __Host-oldfast_user_session=fast; "
                                             "__Host-oldfast_admin_session=admin; unrelated=private",
                                   "X-XSRF-TOKEN": "sample"}
                        if origin:
                            headers["Origin"] = origin
                        if probe:
                            headers["X-Oldfast-Probe"] = "1"
                        if auth:
                            pair = b"machine:fixture" if auth == "machine" else b"test:fixture"
                            headers["Authorization"] = "Basic " + base64.b64encode(pair).decode()
                        if fast:
                            headers["X-Oldfast-Page"] = "fast"
                        data = b"{}" if method == "POST" else None
                        req = urllib.request.Request(f"https://127.0.0.1:{port}" + path, headers=headers, data=data,
                                                     method=method)
                        try:
                            return urllib.request.urlopen(req, context=tls, timeout=5)
                        except urllib.error.HTTPError as exc:
                            return exc

                    marker = root / "fast.enabled"
                    with fetch("admin-test", "/login") as formal:
                        self.assertEqual(formal.headers["X-Oldtest-Mode"], "formal")
                        self.assertEqual(json.load(formal)[0], "formal")
                    marker.touch()
                    self.assertEqual(fetch("test", "/").headers["WWW-Authenticate"], 'Basic realm="Restricted"')
                    self.assertEqual(fetch("test", "/", probe=True).code, 401)
                    self.assertEqual(fetch("test", "/", True, probe=True).code, 401)
                    self.assertEqual(fetch("test", "/", "machine").code, 401)
                    self.assertEqual(fetch("test", "/", "machine", probe=True).code, 200)
                    self.assertEqual(fetch("admin-test", "/_oldfast/revision?check=1").code, 404)
                    self.assertEqual(fetch("admin-test", "/admin/api/v2/me").code, 409)
                    for host, path, expected in [
                        ("test", "/", "storefront"), ("test", "/api/v2/gachas?x=1", "api"),
                        ("admin-test", "/login", "admin"), ("admin-test", "/admin/api/v2/me", "api"),
                    ]:
                        anonymous = 401 if host == "test" else 200
                        with fetch(host, path, fast=True) as reply:
                            self.assertEqual(reply.code, anonymous)
                            if host == "admin-test":
                                self.assertIsNone(reply.headers.get("WWW-Authenticate"))
                                self.assertEqual(json.load(reply)[0], expected)
                        with fetch(host, path, True, True) as response:
                            self.assertEqual(response.code, 200)
                            self.assertIn("no-store", response.headers["Cache-Control"])
                            self.assertEqual(response.headers["X-Oldtest-Mode"], "fast")
                            svc, uri, basic, cookies, csrf = json.load(response)
                            self.assertEqual((svc, uri, basic), (expected, path, None))
                            if expected == "api":
                                self.assertEqual(csrf, "sample")
                                expected_cookie = "__Host-oripa_user_session=fast" if host == "test" else "__Host-oripa_admin_session=admin"
                                self.assertEqual(cookies, expected_cookie)
                            else:
                                self.assertFalse(cookies)
                            if expected == "api" and host == "test":
                                self.assertEqual(response.headers.get_all("Set-Cookie"),
                                                 ["__Host-oldfast_user_session=test; Path=/; Secure; HttpOnly"])
                            else:
                                self.assertIsNone(response.headers.get("Set-Cookie"))
                        self.assertEqual(fetch(host, path, fast=True).code, anonymous)
                    self.assertIn(b"X-Oldfast-Page", fetch("test", "/html", True).read())
                    self.assertEqual(json.load(fetch("test", "/_oldfast/revision", True)), {"generation":"fixture"})
                    asset = "/api/v2/content/assets/abcdef12-3456-7890-abcd-12345678000"
                    catalog = asset.replace("content/assets", "catalog/presentation-assets") + "2/content"
                    font = "/__nextjs_font/geist-latin.woff2"
                    origin = "https://test.luxe-pack.biz"
                    self.assertEqual(fetch("test", font, True, origin=origin).code, 200)
                    self.assertEqual(fetch("test", font, True, origin="https://other.invalid").code, 403)
                    self.assertEqual(fetch("test", font+"/other", True, origin=origin).code, 403)
                    # Model a multiplexed browser burst at the trusted Nginx socket.
                    for path in (asset+"5", "/burst.woff2"):
                        clients = []
                        try:
                            for _ in range(20):
                                client = socket.socket(socket.AF_UNIX)
                                clients.append(client)
                                client.settimeout(12)
                                client.connect(str(root / "gateway"))
                                client.sendall((f"GET {path} HTTP/1.1\r\nHost: test.luxe-pack.biz\r\n"
                                                "Connection: close\r\n\r\n").encode())
                            for client in clients:
                                with client.makefile("rb") as stream:
                                    self.assertEqual(stream.readline().split()[1], b"200")
                                    stream.read()
                        finally:
                            for client in clients:
                                client.close()
                    for url, expected in [(asset+"1", b"api"), (asset+"2", b"formal"), (catalog, b"formal")]:
                        self.assertEqual(fetch("test", url).code, 401)
                        with fetch("test", url, True) as reply:
                            self.assertEqual(reply.read(), expected)
                            self.assertIsNone(reply.headers.get("Set-Cookie"))
                            self.assertIn("no-store", reply.headers["Cache-Control"])
                        self.assertEqual(fetch("test", url, True, method="HEAD").code, 200)
                        self.assertEqual(fetch("test", url, True, method="POST").code, 409)
                        self.assertEqual(fetch("admin-test", url, True).code, 404)
                    for suffix, status in [("3", 404), ("4", 404), ("2/other", 409), ("", 409),
                                           ("2?override=yes", 409), ("2%2Fother", 400)]:
                        self.assertEqual(fetch("test", asset+suffix, True).code, status)

                    def upgrade(host, path="/_next/hmr?id=demo-1", origin=None, auth=True):
                        host += ".luxe-pack.biz"
                        request = (f"GET {path} HTTP/1.1\r\nHost: {host}\r\nOrigin: https://{origin or host}\r\n"
                                   "Connection: Upgrade\r\nUpgrade: websocket\r\nSec-WebSocket-Version: 13\r\n"
                                   "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\nCookie: test=blocked\r\n")
                        if auth:
                            request += "Authorization: Basic " + base64.b64encode(b"test:fixture").decode() + "\r\n"
                        with socket.create_connection(("127.0.0.1", port), timeout=8) as conn:
                            with tls.wrap_socket(conn, server_hostname="127.0.0.1") as client:
                                client.sendall((request + "\r\n").encode())
                                with client.makefile("rb") as stream:
                                    code = int(stream.readline().split()[1])
                                    headers = []
                                    while line := stream.readline().strip():
                                        headers.append(line.lower())
                                    self.assertFalse(any(h.startswith(b"set-cookie:") for h in headers))
                                    if code == 101:
                                        self.assertEqual(stream.read(1), b"\x81")
                                        return stream.read(stream.read(1)[0]).decode()
                                    return code

                    self.assertEqual(upgrade("test", auth=False), 401)
                    self.assertEqual(upgrade("test"), 403)
                    revision = {}
                    for index, name in enumerate(("storefront", "admin")):
                        ident = str(index) * 20
                        (root / ident).mkdir()
                        (root / ident / "http").symlink_to(active / name)
                        revision[name] = dict(id=ident, mode="dev")
                    (active / "revision.json").write_text(json.dumps(revision))
                    for host, expected in [("test", "storefront"), ("admin-test", "admin")]:
                        if host == "admin-test":
                            self.assertEqual(upgrade(host, auth=False), expected)
                        self.assertEqual(upgrade(host), expected)
                        self.assertEqual(upgrade(host, origin="other.invalid"), 403)
                        self.assertEqual(upgrade(host, "/_next/hmr/other"), 403)
                        self.assertEqual(upgrade(host, "/api/v2/gachas"), 403)
                    revision["admin"]["mode"] = "build"
                    (active / "revision.json").write_text(json.dumps(revision))
                    self.assertEqual(upgrade("admin-test"), 403)
                    self.assertEqual(fetch("test", "/admin/api/v2/me", True, True).code, 404)
                    self.assertEqual(fetch("admin-test", "/api/v2/gachas", True, True).code, 404)
                    for path in ("/webhooks/v2/stripe", "/webhooks/v2/paidy/a", "/webhooks/v2/line",
                                 "/webhooks/v2/univapay/a", "/webhooks/v2/fincode",
                                 "/api/v2/payment-returns/fincode/normal", "/api/v2/auth/external/line/callback",
                                 "/api/v2/auth/external/google/callback"):
                        self.assertEqual(json.load(fetch("test", path, method="POST"))[0], "formal")
                    self.assertEqual(fetch("test", "/api/v2/me", True, False, "POST").code, 409)
                    self.assertEqual(json.load(fetch("test", "/api/v2/me", True, True, "POST"))[0], "api")
                    marker.unlink()
                    self.assertEqual(fetch("test", "/api/v2/me", True, True, "POST").code, 409)
                    self.assertEqual(json.load(fetch("test", "/api/v2/me"))[0], "formal")
                finally:
                    proc.terminate()
                    proc.wait(timeout=10)
