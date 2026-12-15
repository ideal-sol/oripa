"""Exercise the reviewed vhost in a disposable Nginx instance on loopback."""
import base64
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
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            src = ROOT / "scripts/ops/fast_preview"
            maps = (src / "nginx.conf").read_text()
            server = (src / "nginx-server.conf").read_text()
            server = server.replace("/etc/nginx/oldtest-fast.htpasswd", str(users))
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
            gateway = subprocess.Popen(["node", str(src / "gateway.mjs"), tmp, tmp + "/gateway"])
            self.addCleanup(gateway.wait, 5)
            self.addCleanup(gateway.terminate)
            for _ in range(100):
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
                    def fetch(host, path, auth=False, fast=False, method="GET"):
                        headers = {"Host": host + ".luxe-pack.biz",
                                   "Cookie": "__Host-oripa_user_session=formal; __Host-oldfast_user_session=fast; "
                                             "__Host-oldfast_admin_session=admin; unrelated=private",
                                   "X-XSRF-TOKEN": "sample"}
                        if auth:
                            headers["Authorization"] = "Basic " + base64.b64encode(b"test:fixture").decode()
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
                    for host, path, expected in [
                        ("test", "/", "storefront"), ("test", "/api/v2/gachas?x=1", "api"),
                        ("admin-test", "/login", "admin"), ("admin-test", "/admin/api/v2/me", "api"),
                    ]:
                        self.assertEqual(fetch(host, path).code, 401)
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
                        self.assertEqual(fetch(host, path).code, 401)
                    self.assertIn(b"X-Oldfast-Page", fetch("test", "/html", True).read())
                    self.assertEqual(json.load(fetch("test", "/_oldfast/revision", True)), {"generation":"fixture"})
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
