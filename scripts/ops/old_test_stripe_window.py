"""Two administrator-enrolled transitions for the accepted OLD Test Stripe release."""
from contextlib import contextmanager
import re
import select
import subprocess
import time

import old_test_api_env as app
import old_test_host as host
import old_test_simple as simple
import old_test_stripe_env as stripe
from old_test_simple_source import require

OPERATION = "stripe-window-env"
SESSIONS = {"STRIPE-WINDOW-LIVE-20261203": "live", "STRIPE-WINDOW-TEST-20261203": "test"}
RELEASE = "STRIPE-LINK-PA757-20261203"
PLAN = "sha256:40858c6154811124dbb6322910851090703d2a931526e3980b0475fb8a2fd8b4"
SOURCE = "5a0d742a92e5da1bcf43c6722af82092fc9ef81a"
IMAGE = "sha256:d2133e95087e34b6271b5affd2ad54b5640220b6da949daf7a0417053b02a7de"
EVENTS = {"checkout.session.completed", "checkout.session.expired", "checkout.session.async_payment_succeeded",
          "checkout.session.async_payment_failed", "charge.refunded", "charge.dispute.created", "charge.dispute.closed"}


def enrollment(site, session):
    profile = site.get("stripe_window", {})
    require(session in SESSIONS and profile.get("release") == RELEASE and profile.get("release_plan") == PLAN
            and re.fullmatch(r"acct_[A-Za-z0-9]+", profile.get("account", ""))
            and all(simple.DIGEST.fullmatch(profile.get(key, "")) for key in ("test_values", "live_values")),
            "stripe_window_not_enrolled")
    return profile, SESSIONS[session]


def values_valid(values, mode):
    return (isinstance(values, dict) and set(values) == set(stripe.FILES) and all(isinstance(v, str) for v in values.values())
            and values[stripe.MODE] == mode
            and re.fullmatch(r"(?:rk|sk)_" + mode + "_[A-Za-z0-9]+", values[stripe.SECRET])
            and re.fullmatch(r"pk_" + mode + "_[A-Za-z0-9]+", values[stripe.PUBLIC])
            and re.fullmatch(r"whsec_[A-Za-z0-9]+", values[stripe.WEBHOOK]))


def changes(api, mode):
    # Construct secrets only in memory. Plan, overlay, command arguments and receipts contain no values.
    profile = stripe.read(simple.BINDINGS)["site"]["stripe_window"]
    path = stripe.env_path(api["Config"]["Labels"])
    raw = host.checked_file(path, True)
    saved = stripe.read(path.with_name("stripe-test-rollback-20261203.json"))
    current = dict(item.split("=", 1) for item in api["Config"]["Env"])
    old = {k: current.get(k) for k in stripe.FILES}
    previous = "test" if mode == "live" else "live"
    require(api["Image"] == IMAGE and api["Config"]["Labels"]["org.opencontainers.image.revision"] == SOURCE
            and current.get(stripe.PROVIDER) == "stripe" and current.get(stripe.WORKER) == "true"
            and current.get("V2_STRIPE_LINK_ENABLED") == "true" and values_valid(saved, "test")
            and simple.digest(saved) == profile["test_values"] and values_valid(old, previous)
            and simple.digest(old) == profile[previous + "_values"], "stripe_window_runtime_or_backup_changed")
    disk = {}
    for key in stripe.FILES:
        matches = re.findall(rb"(?m)^" + key.encode() + rb"=([^\r\n]*)\r?$", raw)
        require(len(matches) == 1 and matches[0].isascii(), "stripe_window_file_invalid")
        disk[key] = matches[0].decode("ascii")
    wanted = disk if mode == "live" else saved
    require(values_valid(wanted, mode) and simple.digest(wanted) == profile[mode + "_values"]
            and (disk == wanted or (mode == "test" and disk == old)), "stripe_window_material_changed")
    return {key: {"before": old[key], "file_before": disk[key], "after": wanted[key]} for key in stripe.FILES}


def dashboard(site, session):
    profile, mode = enrollment(site, session)
    proof = stripe.read(simple.SESSIONS / session / "dashboard.json")
    require(proof.get("session") == session and proof.get("account") == profile["account"]
            and proof.get("live_values") == profile["live_values"] and proof.get("release_plan") == PLAN
            and type(proof.get("valid_until")) is int and time.time() < proof["valid_until"]
            and proof.get("endpoint") == "https://test.luxe-pack.biz/webhooks/v2/stripe"
            and proof.get("events") == sorted(EVENTS)
            and all(proof.get(key) is True for key in ("dedicated_live_account", "endpoint_enabled",
                    "signature_verified", "keys_match_account", "dashboard_followup_assigned",
                    "outgoing_mode_deliveries_drained")),
            "stripe_window_dashboard_unverified")
    if mode == "test":
        require(proof.get("browser_finished") is True and proof.get("deliveries_settled") is True,
                "stripe_window_live_activity_unsettled")


def predecessor(api, session):
    if SESSIONS[session] == "test":
        live = simple.SESSIONS / "STRIPE-WINDOW-LIVE-20261203"
        plan, log = stripe.read(live / "plan.json"), stripe.read(live / "journal.json")
        require(log.get("terminal") == "PASS" and log.get("plan") == simple.digest(plan)
                and plan["operation"] == OPERATION and plan["phase"] == "live" and plan["release"] == PLAN
                and log["successor"] == api["Id"], "stripe_window_live_predecessor_required")


def verify_laravel(api, site, mode):
    script = r"""
require 'vendor/autoload.php';
$app = require 'bootstrap/app.php';
$app->make(Illuminate\Contracts\Console\Kernel::class)->bootstrap();
foreach (['mode','publishable_key','secret_key','webhook_secret'] as $key) {
    $values['V2_STRIPE_'.strtoupper($key)] = config('v2_stripe.'.$key);
}
ksort($values);
if (config('v2_payment.credit_card_provider') !== 'stripe' ||
    config('v2_stripe.worker_enabled') !== true || config('v2_stripe.link_enabled') !== true) exit(1);
echo 'sha256:'.hash('sha256', json_encode($values, JSON_THROW_ON_ERROR));
"""
    result = host.run(["/usr/bin/docker", "exec", api["Id"], "php", "-d", "display_errors=0", "-r", script])
    require(result.decode() == site["stripe_window"][mode + "_values"], "stripe_window_effective_config_changed")


# Refuse unresolved work on either side of the transition, including a receipt without a delivered job.
# Only closed, consistent terminal sessions qualify for opposite-mode lookup.
CLEAR = """
SELECT NOT EXISTS (SELECT FROM payments WHERE provider_code='stripe'
                   AND status NOT IN ('succeeded','failed','expired','canceled'))
 AND NOT EXISTS (SELECT FROM stripe_checkout_attempts a LEFT JOIN stripe_checkout_sessions s
                 ON s.payment_id=a.payment_id AND s.session_id=a.session_id
                 WHERE a.state='pending' OR (a.state='created' AND s.id IS NULL))
 AND NOT EXISTS (SELECT FROM stripe_checkout_sessions s JOIN payments p ON p.id=s.payment_id
                 LEFT JOIN payment_commercial_classifications c ON c.payment_id=p.id
                 WHERE s.session_status IS NULL OR s.session_status NOT IN ('complete','expired')
                 OR (p.status='succeeded' AND (s.session_status <> 'complete' OR s.payment_status IS DISTINCT FROM 'paid'))
                 OR (p.status <> 'succeeded' AND s.session_status <> 'expired')
                 OR s.livemode IS NULL OR c.classification IS DISTINCT FROM
                    CASE WHEN s.livemode THEN 'commercial' ELSE 'test' END)
 AND NOT EXISTS (SELECT FROM outbox_messages WHERE topic='payment.stripe' AND status <> 'delivered')
 AND NOT EXISTS (SELECT FROM payment_provider_events e WHERE e.provider_code='stripe'
                 AND e.external_event_id LIKE 'receipt:%' AND e.event_type IN
                 ('checkout.session.completed','checkout.session.expired','checkout.session.async_payment_succeeded',
                  'checkout.session.async_payment_failed','charge.refunded','charge.dispute.created','charge.dispute.closed')
                 AND NOT EXISTS (SELECT FROM outbox_messages o WHERE o.topic='payment.stripe'
                     AND o.deduplication_key='stripe.receipt:' || substr(e.external_event_id,9) AND o.status='delivered'))
"""


@contextmanager
def financial_window(site, session):
    """Hold new writes only across the same-image switch. A disconnected client releases its transaction."""
    dashboard(site, session)
    db = host.container(site, "postgres")
    db_env = dict(v.split("=", 1) for v in db["Config"]["Env"])
    api = stripe.canonical.inspect(stripe.canonical.API)
    api_env = dict(v.split("=", 1) for v in api["Config"]["Env"])
    network = site["database"]["private_network"]
    endpoint = db["NetworkSettings"]["Networks"][network]
    require(api["Image"] == IMAGE and db["State"]["Running"] and api_env.get("DB_CONNECTION") == "pgsql"
            and api_env.get("DB_USERNAME") == db_env["POSTGRES_USER"] and api_env.get("DB_DATABASE") == db_env["POSTGRES_DB"]
            and api["NetworkSettings"]["Networks"][network]["NetworkID"] == endpoint["NetworkID"]
            and api_env.get("DB_HOST") in set(endpoint.get("Aliases") or []) | {endpoint["IPAddress"]},
            "stripe_window_database_changed")
    command = ["/usr/bin/docker", "exec", "-i", db["Id"], "psql", "-XqAt", "-v", "ON_ERROR_STOP=1",
               "-U", db_env["POSTGRES_USER"], "-d", db_env["POSTGRES_DB"]]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          bufsize=0) as pg:
        def confirm(sql):
            try:
                pg.stdin.write((sql + ";\n").encode())
                require(select.select([pg.stdout], [], [], 8)[0] and pg.stdout.readline() == b"t\n",
                        "stripe_window_financial_hold")
            except (BrokenPipeError, OSError):
                raise simple.Hold("stripe_window_transaction_lost") from None
        try:
            confirm("BEGIN; SET LOCAL statement_timeout='5s'; SET LOCAL idle_in_transaction_session_timeout='6min'; "
                    "LOCK TABLE payments, stripe_checkout_attempts, stripe_checkout_sessions, "
                    "payment_provider_events, outbox_messages IN SHARE MODE NOWAIT; " + CLEAR)
            def held():
                dashboard(site, session)
                confirm("SELECT true")
            yield held
        finally:
            # EOF rolls back even when the caller raises. Never commit any work.
            pg.stdin.close()
