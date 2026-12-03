"""Read-only verification for an enrolled OLD Test proxy fence."""
import hashlib
import re
import stat
import time
from pathlib import Path

import old_test_host as host
import old_test_migration_host as migration
import old_test_simple as simple
from old_test_simple_source import require


# Run against the existing verified database binding in a read-only transaction.
# Only aggregate state crosses the database boundary.
FINANCE = """BEGIN READ ONLY; SET LOCAL statement_timeout='5s';
SELECT json_build_object('database',current_database(),
 'open', (SELECT count(*) FROM public.payments WHERE provider_code='stripe' AND status NOT IN ('succeeded','failed','expired','canceled')),
 'uncertain', (SELECT count(*) FROM public.stripe_checkout_attempts a
   LEFT JOIN public.stripe_checkout_sessions s ON s.payment_id=a.payment_id AND s.session_id=a.session_id
   WHERE a.state='pending' OR (a.state='created' AND s.id IS NULL)),
 'live', (SELECT count(*) FROM public.stripe_checkout_sessions WHERE livemode),
 'unfinished_sessions', (SELECT count(*) FROM public.stripe_checkout_sessions WHERE session_status IS NULL OR session_status NOT IN ('complete','expired')),
 'states', (SELECT json_agg(row_to_json(q)) FROM
    (SELECT s.session_status,s.payment_status,p.status,count(*) n FROM public.stripe_checkout_sessions s
     JOIN public.payments p ON p.id=s.payment_id GROUP BY 1,2,3 ORDER BY 1,2,3) q),
 'latest', (SELECT coalesce(max(id),0) FROM public.stripe_checkout_attempts),
 'attempts', (SELECT count(*) FROM public.stripe_checkout_attempts));
ROLLBACK;"""


def financial_state(plan, settings, phase, guard):
    """Default for the enrolled Stripe TEST site. Other schemas require a reviewed reader."""
    guard()
    api = host.container(settings, "api")
    env = dict(pair.split("=", 1) for pair in api["Config"]["Env"])
    require(env.get("V2_STRIPE_MODE") == "test", "writer_fence_test_mode_required")
    state = migration.read_database(settings, FINANCE)
    return {"safe": all(state[key] == 0 for key in ("open", "uncertain", "live", "unfinished_sessions")),
            "snapshot": simple.digest(state)}


def drain_requests(settings, spec, guard):
    # Existing clients can still have forwarded requests when admission closes.
    # Observe TCP peers at the actual API listener inside its network namespace.
    api = host.container(settings, "api")
    port = spec["api_port"]
    require(type(port) is int and 0 < port < 65536, "writer_fence_port_invalid")
    sockets = {Path(path) for path in spec["forward_sockets"]}
    require(sockets, "writer_fence_forwarders_required")
    for path in sockets:
        for parent in path.parents:
            simple.trusted(parent, directory=True)
        require(path.is_absolute() and stat.S_ISSOCK(path.lstat().st_mode)
                and not path.parent.stat().st_mode & 0o007, "writer_fence_forwarder_permissions")
    for attempt in range(20):
        guard()
        # A request buffered at the public listener must cross a second permit
        # check at a private socket. Wait for peers already past that check.
        peers_idle = True
        for path in sockets:
            peers = host.run(["/usr/sbin/ss", "-xHan", "src", str(path)])
            states = [row.split()[1] for row in peers.splitlines()]
            require(b"LISTEN" in states, "writer_fence_forwarder_unknown")
            peers_idle = peers_idle and states == [b"LISTEN"]
        table = host.run(["/usr/bin/docker", "exec", api["Id"], "cat", "/proc/net/tcp", "/proc/net/tcp6"])
        rows = [line.split() for line in table.splitlines() if b"local_address" not in line]
        local = [row[3] for row in rows if int(row[1].split(b":")[1], 16) == port]
        require(b"0A" in local, "writer_fence_listener_unknown")
        if peers_idle and all(state in (b"0A", b"06") for state in local):
            return
        if attempt < 19:
            time.sleep(0.25)
    raise simple.Hold("writer_fence_requests_still_active")


def check(plan, journal, phase, guard):
    settings = host.config(plan)
    spec = settings["database"]["writer_fence"]
    # Pin the route inventory, Basic/allowlist rules, OLD listeners and return
    # service together. Use a local canary to also exercise the active workers.
    effective = host.run(["/usr/sbin/nginx", "-T"])
    require(spec["configuration"], "writer_fence_route_inventory_required")
    for ref in spec["configuration"]:
        path = Path(ref["path"])
        raw = host.checked_file(path)
        require(hashlib.sha256(raw).hexdigest() == ref["sha256"] and
                b"# configuration file " + str(path).encode() + b":\n" + raw in effective,
                "writer_fence_proxy_changed")
    root = Path(spec["permit_directory"])
    public = (root / "deploy-open").is_file() and (root / "human-open").is_file()
    require(phase not in ("closed", "pre-switch", "accepted") or not public, "writer_fence_open")
    # Probe only loopback, using the enrolled virtual host and its real TLS certificate.
    require(spec["canary_hosts"], "writer_fence_canary_required")
    for name in spec["canary_hosts"]:
        require(re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", name), "writer_fence_host_invalid")
        status = host.run(["/usr/bin/curl", "-q", "--noproxy", "*", "--max-time", "4", "--silent",
                           "--resolve", name + ":443:127.0.0.1", "--output", "/dev/null",
                           "--write-out", "%{http_code}", "https://" + name + "/_oldtest/ingress-state"])
        require(status == (b"204" if public else b"503"), "writer_fence_proxy_not_effective")
    if phase == "closed":
        drain_requests(settings, spec, guard)
    if phase == "released":
        return True
    guard()
    current = host.container(settings, "api")
    # An operator may have put Laravel in maintenance independently of the proxy.
    # Inspect it before replacing its container; never execute artisan up.
    host.run(["/usr/bin/docker", "exec", current["Id"], "php", "-r",
              'require "vendor/autoload.php"; $a=require "bootstrap/app.php"; '
              '$a->make(Illuminate\\Contracts\\Console\\Kernel::class)->bootstrap(); '
              'exit($a->isDownForMaintenance()?1:0);'])
    baseline = {"api_id": current["Id"], "image": current["Image"]}
    if plan["migration"]["files"]:
        baseline["ledger"] = migration.inventory(plan, "api", None, guard)["ledger"]
    if phase == "before":
        journal["pre_fence_runtime"] = simple.digest(baseline)
    if phase == "unchanged":
        require(journal["pre_fence_runtime"] == simple.digest(baseline), "writer_fence_baseline_changed")
    inspect = (host.pinned(spec["financial_reader"])["financial_state"]
               if "financial_reader" in spec else financial_state)
    state = inspect(plan, settings, phase, guard)
    require(isinstance(state, dict) and state.get("safe") is True and
            simple.DIGEST.fullmatch(state.get("snapshot", "")), "writer_fence_financial_state_unknown")
    if phase == "before":
        journal["financial_snapshot"] = state["snapshot"]
    if phase == "closed" and not any(k.startswith(("drain/", "migrate/", "switch/"))
                                     for k in journal["completed"]):
        require(journal.get("financial_snapshot") == state["snapshot"], "writer_fence_financial_state_changed")
    return True
