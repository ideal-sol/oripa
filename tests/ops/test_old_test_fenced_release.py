import contextlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import base64
import http.client
import json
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

    def test_composer_transition_checks_both_revisions_forward_resume_and_recovery(self):
        self.check_transition(release.COMPOSER_TRANSITION)

    def test_charge_transition_checks_both_revisions_and_requires_fenced_all(self):
        self.check_transition(release.CHARGE_TRANSITION)

    def test_charge_successor_requires_registered_squash_and_exact_reviewed_diff(self):
        source = "d" * 40
        path = release.CHARGE_DOCKERFILE
        # This gate proves the historical charge successor, not today's Dockerfile.
        raw = subprocess.check_output(["git", "--no-replace-objects", "show",
                                       "91e336fba04867280d09675f3323ba489d37c349:" + path],
                                      cwd=Path(__file__).resolve().parents[2])
        self.assertEqual(release.hashlib.sha256(raw).hexdigest(), release.CHARGE_RECIPE)
        paths = [path, "scripts/ops/old_test_fenced_release.py", "scripts/ops/old_test_contract_enrollment.py",
                 "tests/ops/test_old_test_fenced_release.py", "tests/ops/test_old_test_contract_enrollment.py",
                 "worklogs/new_ver_main.md"]
        responses = [release.CHARGE_BASE.encode(), "\n".join(paths).encode(), b"100644 blob object", raw]
        recipe = dict(source_sha=source, source_recipe_path=path, source_recipe_sha256=release.CHARGE_RECIPE)
        site = dict(php_gate={"recipe": {"path": "fixture"}}, database={"source_repository": "fixture"})
        pins = {release.PRE_CHARGE_API: release.CHARGE_TRANSITION[release.PRE_CHARGE_API],
                source: release.CHARGE_TRANSITION[release.CHARGE_API]}
        with patch("old_test_php_authority.checked", return_value=recipe):
            for revision in pins:
                with patch.object(release.host, "run", side_effect=responses):
                    self.assertEqual(release.writer_blob("apps/api/composer.lock", pins, revision, site), pins[revision])
            for index, replacement in enumerate((b"e" * 40, responses[1] + b"\napps/api/composer.lock",
                                                 b"120000 blob object", raw + b"\n")):
                changed = responses.copy()
                changed[index] = replacement
                with patch.object(release.host, "run", side_effect=changed), self.assertRaisesRegex(
                        release.simple.Hold, "charge_security_source_changed"):
                    release.charge_pins(site, source)
            with self.assertRaisesRegex(release.simple.Hold, "charge_security_source_changed"):
                release.charge_pins(site, "a" * 40)
            with patch.object(release, "charge_pins", return_value=pins):
                self.check_transition(pins, site["php_gate"])

    def check_transition(self, transition, php_gate=None):
        path = "apps/api/composer.lock"
        old, new = transition
        pins = dict(transition)
        inputs = {path: pins, "routes/file.php": "c" * 40}
        spec = {"permit_directory": str(self.root), "unfenced_writer_inputs": inputs,
                "switch_sources": [old, new]}
        site = {"database": {"source_repository": "fixture", "writer_fence": spec}}
        if php_gate:
            site["php_gate"] = php_gate
        labels = {}
        plan = dict(self.plan, targets=["api"], migration={"files": []})
        objects = {f"{sha}:{path}": oid for sha, oid in pins.items()}
        objects.update({f"{sha}:routes/file.php": "c" * 40 for sha in pins})
        import old_test_migration_host as migration
        blob = "d2b394384540934d40321b79863c7c5a9718f459"
        entry = dict(file=release.CHARGE_MIGRATION, kind="additive", ingress="fence", writers=["scheduled-publish"])
        site["database"]["reviewed_additions"] = {blob: entry}
        with patch.object(migration, "files", return_value={release.CHARGE_MIGRATION: blob}), patch.object(
                release.host, "config", return_value=site), patch.object(
                release.host, "container", return_value={"Config": {"Labels": labels}}), patch.object(
                release.host, "checked_file", return_value=b'{"operations":{"prepare-evidence":{}}}'), patch.object(
                release.host, "run", side_effect=lambda argv: objects[argv[-1]].encode()) as git:
            for serving, target in ((old, new), (new, new), (new, old), (old, old)):
                labels["org.opencontainers.image.revision"] = serving
                plan["sources"] = {release.simple.PLATFORM: {"sha": target}}
                if target == release.CHARGE_API or (php_gate and target == new):
                    with self.assertRaisesRegex(release.simple.Hold, "charge_requires_integrated"):
                        release.select(plan, {}, Mock(), Mock())
                    plan.update(targets=list(release.simple.SERVICES), contract="sha256:" + release.CHARGE_CONTRACT,
                                migration={"files": [release.CHARGE_MIGRATION]})
                    plan["sources"][release.simple.SITE] = {"sha": release.CHARGE_SITE}
                    with patch.dict(entry, ingress="online"), self.assertRaisesRegex(
                            release.simple.Hold, "charge_requires_integrated"):
                        release.select(plan, {}, Mock(), Mock())
                    with patch.dict(pins, {old: "1" * 40}), self.assertRaisesRegex(
                            release.simple.Hold, "charge_requires_integrated"):
                        release.select(plan, {}, Mock(), Mock())
                else:
                    plan.update(targets=["api"], migration={"files": []})
                git.reset_mock()
                self.assertIsInstance(release.select(plan, {}, Mock(), Mock()), release.WriterFence)
                self.assertEqual({call.args[0][-1] for call in git.call_args_list},
                                 {f"{sha}:{name}" for sha in {serving, target} for name in inputs})
            for name in inputs:
                with patch.dict(objects, {f"{old}:{name}": "0" * 40}):
                    with self.assertRaisesRegex(release.simple.Hold, "shared_writer_compatibility_unknown"):
                        release.select(plan, {}, Mock(), Mock())

    def test_composer_transition_rejects_unapproved_registrations(self):
        path = "apps/api/composer.lock"
        pins = release.COMPOSER_TRANSITION
        old, new = pins
        for name, registration, source in (
                (path, pins, "0" * 40), ("other.lock", pins, old),
                (path, {old: pins[old]}, old), (path, {**pins, old: pins[new]}, old),
                (path, {**pins, "0" * 40: pins[old]}, new)):
            with self.subTest(name=name, registration=registration, source=source):
                with self.assertRaisesRegex(release.simple.Hold, "shared_writer_compatibility_unknown"):
                    release.writer_blob(name, registration, source)

    def test_glibc_transition_requires_same_enrolled_source_and_reviewed_recipe(self):
        successor = "b" * 40
        pins = {release.PREVIOUS_API: release.COMPOSER_TRANSITION[release.PREVIOUS_API],
                successor: release.COMPOSER_TRANSITION[release.GRADE_API]}
        site = {"php_gate": {"recipe": {"path": "fixture"}}}
        for source, recipe, accepted in ((successor, release.GLIBC_RECIPE, True),
                                         ("c" * 40, release.GLIBC_RECIPE, False),
                                         (successor, "0" * 64, False)):
            with self.subTest(source=source, recipe=recipe), patch("old_test_php_authority.checked", return_value={
                    "source_sha": source, "source_recipe_sha256": recipe}):
                if accepted:
                    for revision, oid in pins.items():
                        self.assertEqual(release.writer_blob("apps/api/composer.lock", pins, revision, site), oid)
                else:
                    with self.assertRaisesRegex(release.simple.Hold, "shared_writer_compatibility_unknown"):
                        release.writer_blob("apps/api/composer.lock", pins, successor, site)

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
        state = {"settled": True, "live_history_consistent": True}
        env = {"Config": {"Env": ["V2_STRIPE_MODE=test"]}}
        with patch.object(check.host, "container", return_value=env), patch.object(
                check.migration, "read_database", return_value=state) as read:
            self.assertTrue(check.financial_state({}, {}, "before", Mock())["safe"])
            for key in state:
                for value in (False, None):
                    with patch.dict(state, {key: value}):
                        self.assertFalse(check.financial_state({}, {}, "closed", Mock())["safe"])
            read.reset_mock()
            env["Config"]["Env"] = ["V2_STRIPE_MODE=live"]
            with self.assertRaisesRegex(release.simple.Hold, "test_mode_required"):
                check.financial_state({}, {}, "before", Mock())
            read.assert_not_called()
        ctrl = self.controller()
        ctrl.enter()
        self.journal["writer_fence"]["release_started_ns"] = time.time_ns()
        self.verify.return_value = False
        with self.assertRaisesRegex(release.simple.Hold, "site_check_failed"):
            ctrl.release()
        self.assertFalse(self.guard.exists())

    @unittest.skipUnless(os.environ.get("OLD_TEST_ISOLATED_IMAGE"), "requires isolated local Docker fixtures")
    def test_fence_allows_settled_live_history_and_rejects_inconsistent_work(self):
        import old_test_ingress_check as check
        pg = subprocess.check_output(["docker", "run", "--pull", "never", "--rm", "-d", "--network", "none",
                                      "--tmpfs", "/var/lib/postgresql/data", "-e", "POSTGRES_HOST_AUTH_METHOD=trust",
                                      "postgres:17-alpine"], text=True, timeout=30).strip()
        self.addCleanup(subprocess.run, ["docker", "stop", pg], check=True, capture_output=True, timeout=30)
        cmd = ["docker", "exec", pg, "psql", "-XqAt", "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-c"]
        for _ in range(60):
            if subprocess.run(cmd + ["SELECT 1"], capture_output=True, timeout=5).returncode == 0:
                break
            time.sleep(0.25)

        def sql(statement):
            return subprocess.check_output(cmd + [statement], text=True, timeout=15).strip()

        sql("""CREATE TABLE payments(id int PRIMARY KEY, provider_code text, status text, amount int, provider_payment_id text);
            CREATE TABLE stripe_checkout_attempts(id int, payment_id int, session_id text, state text);
            CREATE TABLE stripe_checkout_sessions(id int, payment_id int, session_id text, session_status text,
                                                 payment_status text, livemode bool, payment_intent_id text);
            CREATE TABLE payment_commercial_classifications(payment_id int, classification text);
            CREATE TABLE payment_provider_events(provider_code text, external_event_id text, event_type text);
            CREATE TABLE outbox_messages(topic text, status text, deduplication_key text);
            CREATE TABLE payment_point_grants(payment_id int UNIQUE, point_operation_id int);
            CREATE TABLE point_ledger_entries(point_operation_id int, point_type text, amount_delta int);
            INSERT INTO payments VALUES (1,'stripe','succeeded',100,'intent'),(2,'stripe','canceled',100,NULL),
                                        (3,'stripe','canceled',200,NULL),(4,'stripe','succeeded',100,'test-intent');
            INSERT INTO stripe_checkout_sessions VALUES (1,1,'one','complete','paid',true,'intent'),
                (2,2,'two','expired','unpaid',true,NULL),(3,3,'three','expired','unpaid',true,NULL),
                (4,4,'four','complete','paid',false,'test-intent');
            INSERT INTO stripe_checkout_attempts SELECT id,payment_id,session_id,'created' FROM stripe_checkout_sessions;
            INSERT INTO payment_commercial_classifications SELECT id,CASE WHEN id=4 THEN 'test' ELSE 'commercial' END FROM payments;
            INSERT INTO payment_point_grants VALUES (1,11),(4,44);
            INSERT INTO point_ledger_entries VALUES (11,'paid',100),(44,'paid',100);
            INSERT INTO payment_provider_events VALUES ('stripe','receipt:event','checkout.session.completed');
            INSERT INTO outbox_messages VALUES ('payment.stripe','delivered','stripe.receipt:event');""")
        settled = json.loads(sql(check.FINANCE))
        self.assertIs(settled["settled"], True)
        self.assertIs(settled["live_history_consistent"], True)
        self.assertEqual(sum(row["n"] for row in settled["states"] if row["livemode"]), 3)
        # Roll back each mutation inside the disposable fixture. Exercise the reader's actual SELECT.
        select = check.FINANCE[check.FINANCE.index("SELECT json_build_object"):]
        cases = [
            ("UPDATE payments SET status='requires_action' WHERE id=2", "settled"),
            ("UPDATE stripe_checkout_sessions SET session_status='open' WHERE id=2", "settled"),
            ("UPDATE stripe_checkout_attempts SET state='pending' WHERE id=3", "settled"),
            ("UPDATE stripe_checkout_attempts SET session_id='unknown' WHERE id=3", "settled"),
            ("UPDATE payment_commercial_classifications SET classification='test' WHERE payment_id=1", "settled"),
            ("UPDATE stripe_checkout_sessions SET livemode=NULL WHERE id=2", "settled"),
            ("UPDATE outbox_messages SET status='processing'", "settled"),
            ("DELETE FROM outbox_messages", "settled"),
            ("DELETE FROM payment_point_grants WHERE payment_id=1", "live_history_consistent"),
            ("UPDATE point_ledger_entries SET amount_delta=99 WHERE point_operation_id=11", "live_history_consistent"),
            ("UPDATE payments SET provider_payment_id='other' WHERE id=1", "live_history_consistent"),
            ("UPDATE stripe_checkout_sessions SET payment_status='paid' WHERE id=2", "live_history_consistent"),
            ("INSERT INTO payment_point_grants VALUES (3,33)", "live_history_consistent"),
            ("DELETE FROM stripe_checkout_sessions WHERE id=1", "live_history_consistent"),
        ]
        for change, field in cases:
            with self.subTest(change=change):
                self.assertIs(json.loads(sql("BEGIN; " + change + "; " + select))[field], False)
        self.assertEqual(json.loads(sql(check.FINANCE)), settled)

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
