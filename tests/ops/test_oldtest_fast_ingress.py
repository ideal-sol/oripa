"""Exercise the reviewed vhost in a disposable Nginx instance on loopback."""
import base64
from http.server import BaseHTTPRequestHandler
import os
from pathlib import Path
import shutil
import socket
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
        self.send_response(200)
        self.end_headers()
        self.wfile.write(f"{self.server.service} {self.path} {self.headers.get('Authorization')}".encode())

    def log_message(self, *args):
        pass


@unittest.skipUnless(shutil.which("nginx") and shutil.which("openssl"), "requires nginx and openssl")
class IngressTest(unittest.TestCase):
    def test_browser_routes_and_auth(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            root.chmod(0o755)
            active = root / "active"
            active.mkdir()
            (active / "revision.json").write_text('{"generation":"fixture"}')
            for svc in ("storefront", "admin", "api"):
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
            conf = (ROOT / "scripts/ops/fast_preview/nginx.conf").read_text()
            conf = conf.replace("listen 443 ssl;", f"listen 127.0.0.1:{port} ssl;")
            conf = conf.replace("listen [::]:443 ssl;", "")
            conf = conf.replace("listen 80;", "listen unix:" + tmp + "/redirect.sock;")
            conf = conf.replace("listen [::]:80;", "")
            conf = conf.replace("/etc/letsencrypt/live/oldtest-fast-preview", tmp)
            conf = conf.replace("/etc/nginx/oldtest-fast.htpasswd", str(users))
            conf = conf.replace("/var/lib/oldtest-fast-preview", tmp)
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
                    for host, route, expected in [
                        ("fast-test", "/", "storefront"), ("fast-test", "/api/v2/gachas?x=1", "api"),
                        ("fast-admin", "/login", "admin"), ("fast-admin", "/admin/api/v2/me", "api"),
                        ("fast-test", "/_oldfast/revision", "revision"),
                        ("fast-test", "/admin/api/v2/me", None), ("fast-admin", "/api/v2/gachas", None)
                    ]:
                        req = urllib.request.Request(f"https://127.0.0.1:{port}" + route,
                                                     headers={"Host": host + ".luxe-pack.biz"})
                        with self.assertRaises(urllib.error.HTTPError) as denied:
                            urllib.request.urlopen(req, context=tls)
                        if expected is None:
                            self.assertEqual(denied.exception.code, 404)
                            continue
                        self.assertEqual(denied.exception.code, 401)
                        self.assertIn("Basic", denied.exception.headers["WWW-Authenticate"])
                        req.add_header("Authorization", "Basic " + base64.b64encode(b"test:fixture").decode())
                        with urllib.request.urlopen(req, context=tls) as response:
                            body = '{"generation":"fixture"}' if expected == "revision" else f"{expected} {route} None"
                            self.assertEqual(response.read().decode(), body)
                finally:
                    proc.terminate()
                    proc.wait(timeout=10)
