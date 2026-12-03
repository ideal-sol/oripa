"""Administrator-enrolled, same-image application settings for the OLD Test API."""
import copy
import json
from pathlib import Path
import re
import subprocess
import tempfile

import old_test_deploy as canonical
import old_test_host as host
import old_test_simple as simple
from old_test_simple_source import require
from old_test_stripe_env import env_path, fingerprint, replace_private

OPERATION = "api-env"
OVERLAY = "api-env.compose.json"
# Application namespaces cannot affect the host CLI, loader or Compose environment.
APP_KEY = re.compile(r"(?:V2|ORIPA_FEATURE|FEATURE)_[A-Z][A-Z0-9_]{0,100}")
RESTRICTED = re.compile(
    r"(?:^|_)(?:MODE|PROVIDER|DB|DATABASE|REDIS|CACHE|QUEUE|HOST|PORT|URL|URI|DOMAIN|ENDPOINT|"
    r"ORIGIN|CONNECTION|DRIVER|DSN|PROXY|MAIL|SMTP|SMS|WEBHOOK|AUTH[A-Z]*|SESSION|COOKIE|"
    r"CSRF|CORS|MFA|OTP|TLS|SSL|SECUR[A-Z]*|VERIFY|VERIFICATION|DEBUG|LOG|CREDENTIAL[A-Z]*|"
    r"SECRET[A-Z]*|KEY[A-Z]*|TOKEN[A-Z]*|PASS(?:WORD|WD)?|SIGN[A-Z]*|CERT[A-Z]*|"
    r"WORKER|TRANSPORT|EGRESS|BYPASS|GATE|LIVE|OIDC|WEBAUTHN|LOGIN|MAILER|NOTIFY|IPS?|"
    r"HOSTS|ALLOWED|DESTINATION|STORE_ID|METHODS_ENABLED|DATA_SOURCE|CLIENT_ID|DISK)(?:_|$)"
)
VALUE = re.compile(r"[A-Za-z0-9_.-]{0,128}")


def approval(record):
    require(isinstance(record, dict) and set(record) == {"service", "classification", "changes"}
            and record["service"] == "api" and record["classification"] == "ordinary-application-setting",
            "api_env_approval_required")
    changes = record["changes"]
    require(isinstance(changes, dict) and changes, "api_env_empty_selection")
    for key, change in changes.items():
        require(APP_KEY.fullmatch(key) and not RESTRICTED.search(key), "api_env_reserved_setting")
        require(isinstance(change, dict) and {"before", "after"} <= change.keys()
                <= {"before", "after", "file_before", "file_after"}, "api_env_invalid_transition")
        for value in change.values():
            require(value is None or isinstance(value, str) and VALUE.fullmatch(value)
                    and not value.lower().startswith(("sk_", "rk_", "pk_", "whsec_", "ghp_")),
                    "api_env_scalar_required")
        require(change["before"] != change["after"], "api_env_no_effect")
    return changes


def edited(raw, changes):
    """Change only whole, unambiguous assignments. Preserve other lines byte-for-byte."""
    require(not raw or raw.endswith(b"\n"), "api_env_line_boundary")
    result = []
    found = set()
    for line in raw.splitlines(keepends=True):
        body = line.rstrip(b"\r\n")
        if not body.strip() or body.lstrip().startswith(b"#"):
            result.append(line)
            continue
        match = re.fullmatch(rb"([A-Za-z_][A-Za-z0-9_]*)=(.*)", body)
        require(match is not None, "api_env_unsupported_assignment")
        name, value = match.groups()
        # Do not mistake lines inside a continued or multiline value for settings.
        stripped = value.strip()
        quote = stripped[:1]
        if quote in (b"'", b'"', b'\x60'):
            quoted = re.escape(quote)
            require(re.fullmatch(quoted + rb"(?:\\.|[^" + quoted + rb"\\])*" + quoted + rb"(?:\s+#.*)?",
                                 stripped) is not None, "api_env_unsupported_quoting")
        require(not stripped.endswith(b"\\"), "api_env_line_continuation")
        key = name.decode("ascii")
        if key not in changes:
            result.append(line)
            continue
        change = changes[key]
        previous = change.get("file_before", change["before"])
        require(key not in found and previous is not None and value == previous.encode(), "api_env_file_drift")
        found.add(key)
        desired = change.get("file_after", change["after"])
        if desired is not None:
            result.append(name + b"=" + desired.encode() + line[len(body):])
    for key in sorted(changes.keys() - found):
        change = changes[key]
        require(change.get("file_before", change["before"]) is None, "api_env_missing_assignment")
        desired = change.get("file_after", change["after"])
        if desired is not None:
            result.append((key + "=" + desired + "\n").encode())
    return b"".join(result)


def layers(current):
    command, env = canonical.compose(current)
    remaining = []
    inherited = {}
    args = iter(command)
    for arg in args:
        if arg != "-f":
            remaining.append(arg)
            continue
        filename = next(args)
        path = Path(filename)
        if path.name == OVERLAY and path.parent.parent == simple.SESSIONS and simple.SESSION.fullmatch(path.parent.name):
            # The current Compose fingerprint was verified against the registry.
            inherited.update(json.loads(host.checked_file(path, True))["services"]["test-api"]["environment"])
        else:
            remaining.extend(("-f", filename))
    return remaining, env, inherited


def overlay(inherited, changes):
    values = inherited.copy()
    for key, change in sorted(changes.items()):
        value = change["after"]
        if value is None:
            values.pop(key, None)
        elif value == change.get("file_after", value):
            values[key] = "${" + key + "-}"
        else:
            values[key] = value
    return json.dumps({"services": {"test-api": {"environment": values}}}, sort_keys=True).encode()


def worker_states(site):
    states = host.pinned(site["warm"])["active_info"](set(simple.WORKERS))
    for name in ("stripe-work", "stripe-reconcile"):
        unit = "oripa-oldtest-" + name
        timer = host.run(["/usr/bin/systemctl", "show", unit + ".timer", "--property=LoadState,ActiveState,Unit"])
        definitions = host.run(["/usr/bin/systemctl", "cat", unit + ".timer", unit + ".service"])
        states[name] = simple.digest([fingerprint(timer), fingerprint(definitions)])
    return states


def successor(api, plan, folder, log):
    files = api["Config"]["Labels"]["com.docker.compose.project.config_files"].split(",")
    require(api["Id"] != plan["old_id"] and api["Image"] == plan["image"]
            and files[-1] == str(folder / OVERLAY) and log.get("successor", api["Id"]) == api["Id"]
            and file_state(api, plan)[2] == plan["env_after"], "api_env_successor_changed")


def stage(api, changes, folder, site):
    path = env_path(api["Config"]["Labels"])
    raw = host.checked_file(path, True)
    new = edited(raw, changes)
    target = folder / OVERLAY
    content = overlay(layers(api)[2], changes)
    replace_private(target, content if target.exists() else None, content, lambda: None)
    nets = api["NetworkSettings"]["Networks"]
    egress, = [(n, e["NetworkID"]) for n, e in nets.items() if n.endswith("_v2_api_egress")]
    return dict(env_before=fingerprint(raw), env_after=fingerprint(new),
                egress=list(egress), workers=worker_states(site))


def file_state(api, plan):
    path = env_path(api["Config"]["Labels"])
    raw = host.checked_file(path, True)
    actual = fingerprint(raw)
    require(actual in (plan["env_before"], plan["env_after"]), "api_env_file_changed")
    return path, raw, actual


def publish(api, plan, guard):
    path, raw, actual = file_state(api, plan)
    if actual != plan["env_after"]:
        new = edited(raw, plan["phase"])
        require(fingerprint(new) == plan["env_after"], "api_env_file_projection_changed")
        replace_private(path, raw, new, guard)


def preview_config(command, environment, path, contents):
    # Compose can open the same absolute file through --env-file, service
    # env_file or included files. Preserve its path and interpolation precedence.
    # The scratch directory on the host stays empty, including on interruption.
    # Keep application ENV out of the mount utilities. Only Compose receives
    # its exact original process environment, including absent and empty keys.
    script = """\
import json, os, shutil, subprocess, sys
scratch, target, *command = sys.argv[1:]
subprocess.run(["/usr/bin/mount", "-n", "-t", "tmpfs", "-o", "mode=0700,nodev,nosuid,noexec",
                "tmpfs", scratch], check=True)
os.umask(0o077)
environment = json.loads(sys.stdin.buffer.readline())
with open(scratch + "/env", "xb") as stream:
    shutil.copyfileobj(sys.stdin.buffer, stream)
subprocess.run(["/usr/bin/mount", "-n", "--bind", scratch + "/env", target], check=True)
os.execvpe(command[0], command, environment)
"""
    with tempfile.TemporaryDirectory() as scratch:
        args = ["/usr/bin/unshare", "--mount", "--propagation", "private", "--", "/usr/bin/python3",
                "-I", "-S", "-B", "-c", script, scratch, str(path), *command, "config", "--format", "json"]
        try:
            result = subprocess.run(args, env={"PATH": "/usr/bin:/bin"}, capture_output=True, timeout=60,
                                    input=json.dumps(environment).encode() + b"\n" + contents)
        except (OSError, subprocess.SubprocessError):
            raise simple.Hold("api_env_compose_preview_failed") from None
    require(result.returncode == 0, "api_env_compose_preview_failed")
    return result.stdout


def project(current, changes, folder, *, prewrite=None):
    command, env = canonical.compose(current)
    before = canonical.decoded(command + ["config", "--format", "json"], environment=env)
    pending = None
    if prewrite is not None:
        env_file = env_path(current["Config"]["Labels"])
        raw = host.checked_file(env_file, True)
        if fingerprint(raw) != prewrite["env_after"]:
            pending = edited(raw, changes)
            require(fingerprint(pending) == prewrite["env_after"], "api_env_file_projection_changed")
            require(fingerprint(preview_config(command, env, env_file, pending)) == prewrite["compose"],
                    "api_env_write_changes_base_compose")
    old_env = dict(item.split("=", 1) for item in current["Config"]["Env"])
    expected = old_env.copy()
    path = folder / OVERLAY
    command, env, inherited = layers(current)
    require(host.checked_file(path, True) == overlay(inherited, changes), "api_env_overlay_changed")
    command += ["-f", str(path)]
    # Match the protected file as it will be at switch time.
    env = env.copy()
    for key, change in changes.items():
        require(old_env.get(key) == change["before"], "api_env_runtime_drift")
        if change["after"] is None:
            expected.pop(key, None)
        else:
            expected[key] = change["after"]
        value = change.get("file_after", change["after"])
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    if pending is None:
        model = canonical.decoded(command + ["config", "--format", "json"], environment=env)
    else:
        model = json.loads(preview_config(command, env, env_file, pending))
    service = model["services"]["test-api"]
    require(service["image"] == current["Image"], "api_env_image_changed")
    projected = copy.deepcopy(before)
    service_env = projected["services"]["test-api"].setdefault("environment", {})
    for key, change in changes.items():
        if change["after"] is None:
            service_env.pop(key, None)
        else:
            service_env[key] = change["after"]
    require(model == projected, "api_env_compose_scope_changed")
    image, = canonical.decoded(["docker", "image", "inspect", current["Image"]])
    effective = dict(item.split("=", 1) for item in image["Config"].get("Env") or [])
    effective.update(service.get("environment", {}))
    require(effective == expected, "api_env_effective_scope_changed")
    target = dict(current, Config=dict(current["Config"], Env=[k + "=" + v for k, v in effective.items()]))
    service["image"] = "approved-runtime-image"
    return command, env, {"configuration": host.stable_container(target), "compose": simple.digest(model)}


def complete_network(api, plan, reconnect=None):
    """Recognize only the pinned private stage of our own interrupted switch."""
    name, network_id = plan["egress"]
    networks = api["NetworkSettings"]["Networks"]
    if name in networks:
        return api
    require(len(networks) == 1 and next(iter(networks)).endswith("_v2_private"), "api_env_unknown_network")
    virtual = copy.deepcopy(api)
    virtual["NetworkSettings"]["Networks"][name] = {"NetworkID": network_id}
    before = api["Id"] == plan["old_id"]
    expected = plan["before"] if before else plan["after"]["configuration"]
    require(host.stable_container(virtual) == expected, "api_env_unknown_private_container")
    if reconnect is not None:
        switch = canonical.Deployment({}, simple.SESSIONS / plan["session"] / "switch")
        switch.runtime["api"] = virtual
        switch.wait(lambda: switch.readiness("api", plan["image"], list(networks), private=True))
        info, = canonical.decoded(["docker", "network", "inspect", name])
        require(info["Id"] == network_id, "api_env_egress_changed")
        reconnect()
        canonical.run(["docker", "network", "connect", network_id, api["Id"]])
        return switch.runtime_identity("api", plan["image"], list(virtual["NetworkSettings"]["Networks"]))
    return virtual
