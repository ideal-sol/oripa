"""Installed OLD Test adapters. Private site data is bound by the plan's registry digest."""

import hashlib
import json
import re
import runpy
import subprocess
import time
from pathlib import Path

import old_test_deploy as canonical
import old_test_simple as simple
from old_test_simple_source import PLATFORM, SITE, require


def checked_file(path, private=False):
    for parent in path.parents:
        simple.trusted(parent, directory=True)
    simple.trusted(path, private=private)
    return path.read_bytes()


def config(plan):
    raw = checked_file(simple.BINDINGS, True)
    require(
        plan["environment"] == "old-test"
        and simple.SESSION.fullmatch(plan["session"]),
        "old_site_policy_changed",
    )
    simple.verify_registry(plan, raw)
    settings = json.loads(raw)["site"]
    require(
        hashlib.sha256(Path("/etc/machine-id").read_bytes()).hexdigest() == settings["machine"],
        "wrong_machine",
    )
    return settings


def approved(plan, guard):
    guard()
    config(plan)
    folder = simple.SESSIONS / plan["session"]
    bound = json.loads(checked_file(folder / "plan.json", True))
    if "ordinary_policy" in plan:
        simple.shape(plan, plan["targets"])
        simple.ordinary_policy(plan["targets"], plan["ordinary_policy"])
        journal = json.loads(checked_file(folder / "journal.json", True))
        require(bound == plan and journal["plan"] == simple.digest(plan) and not journal.get("terminal"),
                "ordinary_session_closed_or_changed")
        deadline = journal.get("request_deadline", 0)
        require(type(deadline) is int and deadline <= time.time() + 3600, "invalid_verification_deadline")
        return folder, {"expires": deadline}
    go = json.loads(checked_file(folder / "go.json", True))
    require(
        bound == plan
        and go["plan"] == simple.digest(plan)
        and go["session"] == plan["session"]
        and go["decision"] == "GO"
        and type(go["issued"]) is int
        and type(go["expires"]) is int
        and 0 < go["expires"] - go["issued"] <= 3600
        and go["issued"] <= time.time() < go["expires"],
        "approved_session_required",
    )
    return folder, go


def pinned(ref):
    path = Path(ref["path"])
    require(hashlib.sha256(checked_file(path)).hexdigest() == ref["sha256"], "registered_tool_changed")
    return runpy.run_path(str(path))


def reconcile_stopped(plan, journal):
    """Read outcomes of recorded intents. Never dispatch, retry or grant a receipt."""
    settings = config(plan)
    affected, _ = simple.shape(plan, plan["targets"])
    require(journal["plan"] == simple.digest(plan), "reconciliation_plan_changed")
    observations = {}
    for key, status in journal.get("completed", {}).items():
        if status != "STARTED":
            continue
        op, target = key.split("/", 1)
        outcome = "requires_readonly_reconciliation"
        if op == "switch" and target in affected:
            item = journal["assets"][simple.asset_role(target)]
            desired = simple.asset(plan, simple.asset_role(target), item)
            if target in settings["containers"]:
                outcome = observed_service(plan, target, desired)
            elif target == "storefront":
                import old_test_storefront_host as sf
                live, _ = sf.current(settings)
                outcome = "done" if live == desired else "previous" if live == plan["previous"][target] else "unknown"
            else:
                import old_test_worker_host as worker
                spec = settings["worker_specs"][target]
                expected = worker.values(plan, target, settings, desired)[spec["kind"]]
                outcome = "pin_matches" if worker.read_pin(spec)[1] == expected else "pin_differs"
        elif op == "migrate" and target in plan["migration"]["files"]:
            import old_test_migration_host as db
            outcome = "in_ledger" if target in db.ledger(plan, settings) else "absent_from_ledger"
        elif op in ("drain", "resume") and target in plan["migration"]["writers"]:
            outcome = pinned(settings["warm"])["active_info"]([target])[target]
        observations[key] = outcome
    return observations


def call(plan, guard, operation, target="", data=None):
    site = simple.Site(plan)
    site.guard = guard
    return site.call(operation, target, data)


def cached(plan, role):
    repo = SITE if role == "storefront" else PLATFORM
    return cached_source(role, plan["sources"][repo]["sha"])


def cached_source(role, sha):
    require(simple.SHA.fullmatch(sha) and role in ("api", "admin", "sms", "storefront"), "asset_key_invalid")
    path = simple.SESSIONS / "assets" / role / (sha + ".json")
    if path.exists():
        return json.loads(checked_file(path, True))


def stable_container(current):
    # Docker/Compose changes generated labels, addresses and IDs on recreate.
    # Bind the actual authority-bearing settings independently of image selection.
    cfg, host = current["Config"], current["HostConfig"]
    networks = {}
    for name, endpoint in current["NetworkSettings"]["Networks"].items():
        identifier = endpoint["NetworkID"]
        if not identifier and not current["State"]["Running"]:
            network = canonical.decoded(["/usr/bin/docker", "network", "inspect", name])[0]
            require(
                network["Name"] == name and re.fullmatch("[0-9a-f]{64}", network["Id"]),
                "stopped_container_network_unknown",
            )
            identifier = network["Id"]
        networks[name] = identifier
    return simple.digest(
        {
            "process": {k: cfg.get(k) for k in ("Entrypoint", "Cmd", "User", "WorkingDir")},
            "environment": sorted(cfg.get("Env") or []),
            "mounts": sorted((m["Type"], m["Source"], m["Destination"], m["RW"]) for m in current["Mounts"]),
            "networks": networks,
            "host": {
                k: host.get(k)
                for k in (
                    "Privileged",
                    "CapAdd",
                    "CapDrop",
                    "Devices",
                    "SecurityOpt",
                    "PidMode",
                    "IpcMode",
                    "PortBindings",
                    "ReadonlyRootfs",
                    "RestartPolicy",
                )
            },
        }
    )


def admin_node_images(settings):
    registration = settings.get("admin_gate", {}).get("node_22_24_transition")
    if registration is None:
        return None
    require(isinstance(registration, dict) and set(registration) == {"previous_image", "source"}
            and isinstance(registration["previous_image"], str) and simple.DIGEST.fullmatch(registration["previous_image"])
            and isinstance(registration["source"], str) and simple.SHA.fullmatch(registration["source"]),
            "admin_node_registration_invalid")
    item = cached_source("admin", registration["source"])
    if item is None:
        return None  # Cold acquisition has not admitted a successor yet.
    require(item["role"] == "admin" and item["repository"] == PLATFORM and item["target"] == "old-test"
            and item["arch"] == "linux/amd64" and item["source"] == item["revision"] == registration["source"]
            and item["identity"] == item["verified_local_identity"] and simple.DIGEST.fullmatch(item["identity"])
            and item["identity"] != registration["previous_image"], "admin_node_admission_changed")
    return registration["previous_image"], item["identity"]


def container(settings, role):
    spec = settings["containers"][role]
    current = canonical.inspect(spec["name"])
    measured = current
    images = admin_node_images(settings) if role == "admin" else None
    if images and current["Image"] == images[1]:
        # Compare the verified successor to the enrolled predecessor fingerprint.
        # Preserve the real inspect result for the exact-image and runtime gates.
        cfg = current["Config"]
        env = cfg["Env"]
        source = settings["admin_gate"]["node_22_24_transition"]["source"]
        require([v for v in env if v.startswith("NODE_VERSION=")] == ["NODE_VERSION=22.24.0"]
                and cfg["Labels"].get("org.opencontainers.image.revision") == source,
                "admin_node_successor_changed")
        prior_env = ["NODE_VERSION=22.23.5" if v == "NODE_VERSION=22.24.0" else v for v in env]
        measured = dict(current, Config=dict(cfg, Env=prior_env))
    if role == "api" and "game_mount" in spec:
        import old_test_game as game

        if game.mounted(current):
            from old_test_game_runtime import admitted

            admitted(current, game.SOURCE)
            from old_test_game_http import measured as measure_api

            measured = measure_api(current)
            spec = dict(spec, configuration=spec["game_mount"]["configuration"])
        else:
            require(current["Config"]["Labels"]["org.opencontainers.image.revision"] == game.BASE,
                    "game_predecessor_changed")
    require(
        current["Name"] == "/" + spec["name"] and stable_container(measured) == spec["configuration"],
        "old_container_configuration_changed_" + role,
    )
    return current


def compose_identity(current, *, transition=False):
    unsafe = {
        "DOCKER_HOST",
        "DOCKER_CONTEXT",
        "DOCKER_CONFIG",
        "LD_PRELOAD",
        "LD_LIBRARY_PATH",
        "COMPOSE_FILE",
        "COMPOSE_PROFILES",
        "BASH_ENV",
        "ENV",
        "PYTHONPATH",
        "PYTHONHOME",
        "HOME",
    }
    require(
        not any(v.partition("=")[0] in unsafe for v in current["Config"]["Env"]), "unsafe_compose_environment"
    )
    command, env = canonical.compose(current)
    for part in env.get("PATH", "").split(":"):
        path = Path(part)
        require(path.is_absolute(), "unsafe_compose_host_path")
        if path.exists():
            simple.trusted(path.resolve(strict=True), directory=True)
    # Only operator-provisioned Compose inputs may instruct the root coordinator.
    for index, arg in enumerate(command):
        if arg in ("-f", "--env-file"):
            path = Path(command[index + 1])
            checked_file(path)
    raw = canonical.run(command + ["config", "--format", "json"], environment=env)
    model = json.loads(raw)
    service = current["Config"]["Labels"]["com.docker.compose.service"]
    selected = model["services"][service]
    require(not selected.get("privileged") and not selected.get("network_mode"), "unsafe_service_configuration")
    selected["image"] = "approved-runtime-image"
    if transition:
        from old_test_game_http import FIXED, ORIGINAL

        require(selected["command"] == current["Config"]["Cmd"] and selected["command"] in (ORIGINAL, FIXED),
                "game_http_command_changed")
        selected["command"] = ORIGINAL
    return "sha256:" + hashlib.sha256(raw).hexdigest(), simple.digest(model)


def compose_binding(current, policy):
    transition = False
    if "game_mount" in policy:
        import old_test_game as game

        if game.mounted(current):
            from old_test_game_runtime import admitted

            admitted(current, game.SOURCE)
            policy = policy["game_mount"]
            transition = True
    exact, normalized = compose_identity(current, transition=transition)
    require(normalized == policy["compose"], "enrolled_compose_configuration_changed")
    return exact


def service_switch(plan, role, image, guard):
    approved(plan, guard)
    require(role in plan["targets"] and role in ("api", "admin"), "service_outside_plan")
    item = cached(plan, role)
    require(simple.asset(plan, role, item) == image, "unadmitted_switch_image")
    settings = config(plan)
    current = container(settings, role)
    require(
        current["State"]["Running"] and current["Image"] == plan["previous"][role], "service_identity_changed"
    )
    spec = dict(
        environment="old-test",
        target=role,
        plan=simple.digest(plan),
        identity=image,
        container=current["Id"],
        previous=current["Image"],
        compose_digest=compose_binding(current, settings["containers"][role]),
    )
    if role == "api" and "game_mount" in settings["containers"][role]:
        import old_test_game as game

        require(game.selected(plan, plan["migration"]["files"]), "game_transition_outside_plan")
        spec["game_mount"] = True
    if plan["targets"] == ["admin"] and not plan["migration"]["files"]:
        images = admin_node_images(settings)
        if images and {current["Image"], image} == set(images):
            before, after = images
            expected_node = "v22.24.0" if image == after else "v22.23.5"
            require(settings["admin_gate"]["node"] == expected_node, "admin_node_destination_changed")
            spec["admin_node_candidate"] = {
                "services": ["admin"], "migrations": [],
                "previous": {"admin": {"image": before}}, "images": {"admin": {"image_id": after}},
                "image_environment_changes": {"admin": {"NODE_VERSION": {"before": "22.23.5", "after": "22.24.0"}}},
            }
    return spec


def observed_service(plan, role, desired):
    current = container(config(plan), role)
    require(current["State"]["Running"], "service_outcome_requires_reconciliation")
    if current["Image"] == desired:
        return "done"
    require(current["Image"] == plan["previous"][role], "unexpected_service_image")
    return "ready"


def run(argv, timeout=60):
    proc = subprocess.run(argv, capture_output=True, timeout=timeout)
    if proc.returncode:
        # Return a known diagnostic identifier rather than private stderr or argv.
        detail = re.search(
            rb"\b(?:ERR_PNPM_[A-Z_]{2,60}|ENOSPC|EACCES|EROFS|ECONNRESET)\b", proc.stderr + proc.stdout
        )
        reason = Path(argv[0]).name.replace("-", "_") + "_exit_" + str(proc.returncode)
        if detail:
            reason += "_" + detail[0].decode().lower()
        error = subprocess.CalledProcessError(proc.returncode, Path(argv[0]).name)
        error.diagnostic = reason
        raise error
    return proc.stdout
