import contextlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import base64
import http.client
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts/ops"))
import old_test_fenced_release as release

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "docs/operations/deployment"


class FencedReleaseTest(unittest.TestCase):
    def setUp(self):
        stack = self.stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.plan = {"session": "TEST-FENCE"}
        self.journal = {"assets": {}}
        stack.enter_context(patch.object(release, "prepared_image_evidence",
                                         return_value=contextlib.nullcontext(lambda: None)))
        stack.enter_context(patch.object(release.simple, "trusted"))
        self.verify = stack.enter_context(patch("old_test_ingress_check.check", return_value=True))
        self.guard = self.root / "deploy-open"
        self.human = self.root / "human-open"
        for file in (self.guard, self.human):
            file.touch(mode=0o600)

    def controller(self):
        return release.WriterFence(self.plan, {"permit_directory": str(self.root)}, self.journal,
                                   Mock(), lambda: None)

    def test_persistent_ownership_and_manual_closure(self):
        ctrl = self.controller()
        ctrl.enter()
        self.assertFalse(self.guard.exists())
        self.controller().enter()
        self.human.unlink()
        self.controller().release()
        self.assertTrue(self.guard.exists())
        self.assertFalse(self.human.exists())
        self.assertGreater(self.journal["writer_fence"]["duration_ns"], 0)

    def test_foreign_and_human_maintenance(self):
        self.human.unlink()
        with self.assertRaisesRegex(release.simple.Hold, "human_ingress_closed"):
            self.controller().enter()
        self.assertTrue(self.guard.exists())
        self.human.touch()
        self.controller().enter()
        other = release.WriterFence({"session":"OTHER-FENCE"}, {"permit_directory":str(self.root)},
                                   {}, Mock(), lambda:None)
        with self.assertRaises(FileNotFoundError):
            other.enter()
        self.assertFalse(self.guard.exists())

    def test_crash_at_open_publication(self):
        ctrl = self.controller()
        ctrl.enter()
        self.journal["writer_fence"]["release_started_ns"] = time.time_ns()
        os.link(ctrl.held, self.guard)
        self.controller().release()
        self.assertFalse(ctrl.held.exists())
        self.assertTrue(self.guard.exists())

    def test_pre_effect_cancellation_and_post_intent_hold(self):
        ctrl = self.controller()
        ctrl.enter()
        ctrl.cancel_if_untouched()
        self.assertTrue(self.guard.exists())
        self.assertIn("last_cancelled_fence", self.journal)
        self.controller().enter()
        self.journal["completed"] = {"migrate/example": "STARTED"}
        self.controller().cancel_if_untouched()
        self.assertFalse(self.guard.exists())

    def test_listener_drains_only_after_forwarded_connections_finish(self):
        import old_test_ingress_check as check
        listening = b"0: 0100007F:0050 00000000:0000 0A"
        active = b"1: 0100007F:0050 0100007F:ABCD 01"
        peer = socket.socket(socket.AF_UNIX)
        self.addCleanup(peer.close)
        path = self.root / "api.sock"
        peer.bind(str(path))
        with patch.object(check.simple, "trusted"), patch.object(check.host, "container", return_value={"Id": "api"}), patch.object(
                check.host, "run", side_effect=[b"u_str LISTEN", listening + b"\n" + active,
                                                b"u_str LISTEN", listening]) as inspect, patch.object(check.time, "sleep"):
            check.drain_requests({}, {"api_port": 80, "forward_sockets": [str(path)]}, lambda: None)
            self.assertEqual(inspect.call_count, 4)

    def test_reviewed_online_and_shared_writer_compatibility(self):
        import json
        import old_test_migration_host as migration
        sha, old, blob = "a"*40, "b"*40, "c"*40
        plan = dict(self.plan, targets=["api"], sources={release.simple.PLATFORM: {"sha": sha}},
                    migration={"files": ["add.php"]})
        scope = {"permit_directory": str(self.root), "unfenced_writer_inputs": {"routes/file.php": blob}}
        settings = {"database": {"reviewed_additions": {blob: {}}, "source_repository": "fixture", "writer_fence": scope}}
        entry = {"ingress": "online"}
        with patch.object(release.host, "config", return_value=settings), patch.object(
                migration, "files", return_value={"add.php": blob}), patch.object(
                migration, "classification", return_value=entry), patch.object(release.host, "container",
                return_value={"Config": {"Labels": {"org.opencontainers.image.revision": old}}}), patch.object(
                release.host, "checked_file", return_value=json.dumps({"operations":{"prepare-evidence":{}}})), patch.object(
                release.host, "run", return_value=blob.encode()) as git:
            self.assertIsNone(release.select(plan, {}, Mock(), Mock()))
            self.assertFalse(git.called)
            entry["ingress"] = "fence"
            self.assertIsInstance(release.select(plan, {}, Mock(), Mock()), release.WriterFence)
            self.assertEqual(git.call_count, 2)
            git.return_value = old.encode()
            with self.assertRaisesRegex(release.simple.Hold, "shared_writer_compatibility_unknown"):
                release.select(plan, {}, Mock(), Mock())

    def test_ambiguous_finance_does_not_open_a_partial_release(self):
        import old_test_ingress_check as check
        states = dict(open=0, uncertain=0, live=0, unfinished_sessions=0)
        with patch.object(check.host, "container", return_value={"Config": {"Env": ["V2_STRIPE_MODE=test"]}}), patch.object(
                check.migration, "read_database", return_value=states):
            self.assertTrue(check.financial_state({}, {}, "before", Mock())["safe"])
            for key in states:
                states[key] = 1
                self.assertFalse(check.financial_state({}, {}, "closed", Mock())["safe"])
                states[key] = 0
        ctrl = self.controller()
        ctrl.enter()
        self.journal["writer_fence"]["release_started_ns"] = time.time_ns()
        self.verify.return_value = False
        with self.assertRaisesRegex(release.simple.Hold, "site_check_failed"):
            ctrl.release()
        self.assertFalse(self.guard.exists())

    @unittest.skipUnless(shutil.which("nginx"), "requires an isolated nginx binary")
    def test_proxy_auth_webhook_replay_and_backend_replacement(self):
        ng = shutil.which("nginx")
        writes = []
        class Backend(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
            def do_POST(self):
                code = 200
                if self.path == "/stripe" and self.headers.get("X-Fixture-Signature") != "valid":
                    code = 400
                if code == 200:
                    writes.append(self.path)
                self.send_response(code)
                self.end_headers()

        def backend(port):
            server = ThreadingHTTPServer(("127.0.0.1", port), Backend)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            return server
        live = backend(0)
        backend_port = live.server_port
        self.addCleanup(lambda: (live.shutdown(), live.server_close()))
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        config = self.root / "nginx.conf"
        responses = (EXAMPLES/"old-test-ingress-responses.conf.example").read_text().replace("/run/nginx/",str(self.root)+"/")
        guard = (EXAMPLES/"old-test-ingress-guard.conf.example").read_text().replace("/var/lib/oripa-old-test-ingress",str(self.root))
        import hashlib
        passwd = self.root/"users"
        passwd.write_text("fixture:{SHA}"+base64.b64encode(hashlib.sha1(b"test").digest()).decode()+"\n")
        peer = f"127.0.0.1:{backend_port}"
        (self.root / "guard.conf").write_text(guard)
        forward = (EXAMPLES / "old-test-ingress-forward.conf.example").read_text()
        forward = forward.replace("/run/nginx/oldtest-private/api.sock", str(self.root / "api.sock"))
        forward = forward.replace("/etc/nginx/oldtest-private/ingress-guard.conf", str(self.root / "guard.conf"))
        forward = forward.replace("127.0.0.1:8000", peer)
        normal = f"set $oldtest_ingress_backend oldtest_api; {guard} proxy_request_buffering on; proxy_pass http://$oldtest_ingress_backend;"
        config.write_text(f"""daemon off; master_process off; error_log {self.root}/error.log; pid {self.root}/pid;
events {{}} http {{ access_log off; {responses} {forward}
upstream oldtest_api {{ server unix:{self.root}/api.sock; }}
server {{ listen 127.0.0.1:{port}; server_name old.test; auth_basic Restricted; auth_basic_user_file {passwd};
location / {{ {normal} }}
location = /stripe {{ auth_basic off; if ($request_method != POST) {{ return 405; }} {normal} }}
location = /_oldtest/ingress-state {{ allow 127.0.0.1; deny all; auth_basic off;
 set $oldtest_ingress_backend oldtest_ingress_open; {guard} proxy_pass http://$oldtest_ingress_backend; }} }}
server {{ listen 127.0.0.1:{port}; server_name separate.test; location / {{proxy_pass http://{peer};}} }} }}""")
        child = subprocess.Popen([ng, "-p", str(self.root), "-c", str(config)],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        def stop():
            child.terminate()
            child.communicate(timeout=10)
        self.addCleanup(stop)
        def request(method, path, *, auth=False, signed=False, name="old.test", direct=False):
            conn = http.client.HTTPConnection("127.0.0.1", backend_port if direct else port, timeout=2)
            headers = {"Host":name}
            if auth:
                headers["Authorization"]="Basic "+base64.b64encode(b"fixture:test").decode()
            if signed:
                headers["X-Fixture-Signature"]="valid"
            try:
                conn.request(method, path, headers=headers)
                response=conn.getresponse()
                response.read()
                return response.status
            finally:
                conn.close()
        for _ in range(80):
            try:
                if request("GET","/_oldtest/ingress-state")==204:
                    break
            except OSError:
                pass
            if child.poll() is not None:
                self.fail(child.stderr.read().decode())
            time.sleep(.05)
        self.assertEqual(request("GET","/"),401)
        self.assertEqual(request("POST","/stripe"),400)
        slow = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
        self.addCleanup(slow.close)
        slow.putrequest("POST", "/stripe", skip_host=True)
        for key, value in (("Host", "old.test"), ("Content-Length", "4"), ("X-Fixture-Signature", "valid")):
            slow.putheader(key, value)
        slow.endheaders(b"x")
        ctrl=self.controller()
        ctrl.enter()
        slow.send(b"xxx")
        self.assertEqual(slow.getresponse().status, 503)
        self.assertEqual(request("GET","/"),401)
        self.assertEqual(request("POST","/pay",auth=True),503)
        self.assertEqual(request("POST","/stripe",signed=True),503)
        self.assertEqual(request("GET","/_oldtest/ingress-state"),503)
        live.shutdown()
        live.server_close()
        live=backend(backend_port)
        self.assertEqual(request("POST","/stripe",signed=True),503)
        self.assertEqual(request("GET","/health",direct=True),200)
        self.assertEqual(request("GET","/health",name="separate.test"),200)
        self.assertEqual(writes,[])
        ctrl.release()
        self.assertEqual(request("POST","/stripe"),400)
        self.assertEqual(request("POST","/stripe",signed=True),200)
        self.assertEqual(writes,["/stripe"])
