"""Single-site, same-image Stripe TEST configuration exception to the ordinary ENV fence."""
from contextlib import nullcontext
import copy
import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path

import old_test_deploy as canonical
import old_test_host as host
import old_test_simple as simple
import old_test_worker_host as worker
from old_test_simple_source import require

MODE = "V2_STRIPE_MODE"
SECRET = "V2_STRIPE_SECRET_KEY"
PUBLIC = "V2_STRIPE_PUBLISHABLE_KEY"
WEBHOOK = "V2_STRIPE_WEBHOOK_SECRET"
WORKER = "V2_STRIPE_WORKER_ENABLED"
PROVIDER = "V2_PAYMENT_CREDIT_CARD_PROVIDER"
FILES = (MODE, SECRET, PUBLIC, WEBHOOK)
KEYS = {*FILES, WORKER, PROVIDER}
# Exact effective states before and after each independently observed transition.
PHASES = {
    "initial": (("false", "univapay"), ("false", "univapay")),
    "workers": (("false", "univapay"), ("true", "univapay")),
    "provider": (("true", "univapay"), ("true", "stripe")),
    "stop-new": (("true", "stripe"), ("true", "univapay")),
}


def read(path):
    return json.loads(host.checked_file(path, True))


def fingerprint(raw):
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def override(phase):
    values = {key: "${" + key + ":?required}" for key in KEYS}
    return {"services": {"test-api": {"environment": values}}}


def validate(phase, old, new):
    before, after = PHASES[phase]
    require((old.get(WORKER, "false"), old.get(PROVIDER)) == before and
            (new.get(WORKER), new.get(PROVIDER)) == after, "stripe_phase_out_of_order")
    require(new.get(MODE) == "test" and re.fullmatch(r"rk_test_[A-Za-z0-9]+", new.get(SECRET, ""))
            and re.fullmatch(r"pk_test_[A-Za-z0-9]+", new.get(PUBLIC, ""))
            and re.fullmatch(r"whsec_[A-Za-z0-9]+", new.get(WEBHOOK, "")), "stripe_test_settings_required")
    changes = {k for k in old.keys() | new.keys() if old.get(k) != new.get(k)}
    if phase == "initial":
        require(all(not old.get(k) for k in FILES) and changes <= KEYS, "stripe_initial_scope_changed")
    else:
        require(changes == ({WORKER} if phase == "workers" else {PROVIDER}), "stripe_delta_exceeds_phase")


def env_path(labels):
    files = set(labels["com.docker.compose.project.environment_file"].split(","))
    require(len(files) == 1, "stripe_existing_env_file_required")
    return Path(files.pop())


def switch_values(raw, phase):
    for key, before, after in zip((WORKER, PROVIDER), *PHASES[phase]):
        pattern = rb"(?m)^" + key.encode() + rb"=([^\r\n]*)$"
        values = re.findall(pattern, raw)
        require(len(values) == 1 and values[0] in (before.encode(), after.encode()), "stripe_env_switch_drift")
        raw = re.sub(pattern, key.encode() + b"=" + after.encode(), raw)
    return raw


def publish_switches(api, phase, guard):
    path = env_path(api["Config"]["Labels"])
    raw = host.checked_file(path, True)
    after = switch_values(raw, phase)
    replace_private(path, raw, after, guard)


def replace_private(path, raw, after, guard):
    if raw is not None:
        require(host.checked_file(path, True) == raw, "env_file_changed")
    if raw == after:
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            if raw is not None:
                previous = path.stat()
                os.fchown(stream.fileno(), previous.st_uid, previous.st_gid)
                os.fchmod(stream.fileno(), previous.st_mode & 0o777)
            stream.write(after)
            stream.flush()
            os.fsync(stream.fileno())
            guard()
            if raw is None:
                require(not path.exists(), "env_file_already_exists")
            else:
                require(host.checked_file(path, True) == raw, "env_file_changed")
            os.replace(tmp, path)
            fd = os.open(path.parent, os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        finally:
            tmp.unlink(missing_ok=True)


def project(current, phase, folder):
    labels = current["Config"]["Labels"]
    require(labels["com.docker.compose.service"] == "test-api" and current["Name"] == "/" + canonical.API,
            "stripe_wrong_service")
    switch_values(host.checked_file(env_path(labels), True), phase)
    command, env = canonical.compose(current)
    before = canonical.decoded(command + ["config", "--format", "json"], environment=env)
    path = folder / "stripe.compose.json"
    require(read(path) == override(phase), "stripe_compose_override_changed")
    command += ["-f", str(path)]
    # Compose gives process ENV precedence over its --env-file. Resolve credentials from the file.
    env = {k: v for k, v in env.items() if k not in KEYS}
    env.update(zip((WORKER, PROVIDER), PHASES[phase][1]))
    model = canonical.decoded(command + ["config", "--format", "json"], environment=env)
    service = model["services"]["test-api"]
    require(service["image"] == current["Image"], "stripe_image_changed")
    projected = copy.deepcopy(before)
    projected["services"]["test-api"]["environment"].update({k: service["environment"][k] for k in KEYS})
    require(projected == model, "stripe_compose_scope_changed")
    image, = canonical.decoded(["docker", "image", "inspect", current["Image"]])
    new = dict(v.split("=", 1) for v in image["Config"]["Env"])
    new.update(service["environment"])
    validate(phase, dict(v.split("=", 1) for v in current["Config"]["Env"]), new)
    # Freeze the values just measured for the subsequent Compose process.
    env.update({key: new[key] for key in FILES})
    target = dict(current, Config=dict(current["Config"], Env=[k + "=" + v for k, v in new.items()]))
    service["image"] = "approved-runtime-image"
    return command, env, {"configuration": host.stable_container(target), "compose": simple.digest(model)}


def enroll_context(reg, session, operation="stripe-test-env"):
    site = reg["site"]
    require(reg["environment"] == "old-test" and site["machine"] ==
            hashlib.sha256(Path("/etc/machine-id").read_bytes()).hexdigest(), "stripe_wrong_site")
    if operation == "api-env":
        from old_test_api_env import approval
        profile = site.get("api_env", {}).get("sessions", {}).get(session, {})
        phase = approval(profile.get("approval"))
        procedure = None
    elif operation == "stripe-window-env":
        import old_test_stripe_window as window
        profile, phase = window.enrollment(site, session)
        procedure = None
    else:
        require(operation == "stripe-test-env", "unknown_env_operation")
        profile = site.get("stripe_test_env", {})
        phase = profile.get("sessions", {}).get(session)
        require(phase in PHASES, "stripe_exception_not_enrolled")
        procedure = host.pinned(profile["procedure"])
    require(simple.SESSION.fullmatch(profile["release"]), "env_release_not_enrolled")
    prior = simple.SESSIONS / profile["release"]
    release = read(prior / "plan.json")
    journal = read(prior / "journal.json")
    require(release["environment"] == "old-test" and release["session"] == profile["release"]
            and journal["terminal"] == "Technical PASS" and journal["results"]["api"] == "PASS"
            and release["contract"] in site["contracts"]
            and simple.digest(release) == journal["plan"] == profile["release_plan"], "stripe_release_not_accepted")
    asset = host.cached(release, "api")
    require(journal["assets"]["api"] == asset and simple.asset(release, "api", asset) == asset["identity"],
            "stripe_asset_changed")
    if operation == "stripe-window-env":
        require(asset["source"] == window.SOURCE and asset["identity"] == window.IMAGE, "stripe_window_release_changed")
    return phase, release, asset, procedure


def measurement_scope(plan, asset, deadline):
    phase = simple.digest(plan["phase"]) if plan["operation"] == "api-env" else plan["phase"]
    return dict(plan=simple.digest(plan), target="api", source=asset["source"], identity=asset["identity"],
                operation=plan["operation"], phase=phase, configuration=plan["after"]["configuration"],
                contract=plan["contract"], artifact_id=asset["artifact_id"], artifact_digest=asset["artifact_digest"],
                deadline=deadline)


def authority_inputs(plan, target, scope, guard):
    guard()
    require(target == "api" and simple.SESSION.fullmatch(plan["session"]), "stripe_authority_target")
    folder = simple.SESSIONS / plan["session"]
    raw = host.checked_file(simple.BINDINGS, True)
    reg = json.loads(raw)
    phase, release, asset, _ = enroll_context(reg, plan["session"], plan["operation"])
    log = read(folder / "journal.json")
    deadline = log["request_deadline"]
    require(read(folder / "plan.json") == plan and log["plan"] == simple.digest(plan) and not log.get("terminal")
            and plan["site_policy"] == fingerprint(raw) and plan["phase"] == phase
            and plan["release"] == simple.digest(release) and plan["image"] == asset["identity"]
            and type(deadline) is int and time.time() < deadline <= time.time() + 600
            and scope == measurement_scope(plan, asset, deadline), "stripe_authority_scope")
    material = read(simple.SESSIONS / "security" / ("api-" + asset["source"] + ".json"))
    require(all(material[k] == reg["site"]["php_gate"][k] for k in ("gate", "policy")),
            "stripe_gate_changed")
    return folder, material


def check_pins(settings, api, source):
    for name in ("d4", "univapay-receipts", "univapay-monitor", "f2b-worker", "f2b-purge"):
        spec = settings["worker_specs"][name]
        value = worker.read_pin(spec)[1]
        expected = {"unit": api["Id"], "runner": api["Image"], "identity": (api["Id"], api["Image"], source)}
        require(value == expected[spec["kind"]], "stripe_worker_pin_changed")
        if spec["kind"] == "unit":
            require(api["Id"] in worker.prop(spec["service"], "ExecStart"), "stripe_worker_pin_not_loaded")


def rebind(settings, plan, release, api, guard):
    reader = host.pinned(settings["ordinary_timers"]["reader"])
    source = plan["sources"][simple.PLATFORM]["sha"]
    for name in ("d4", "univapay-receipts", "univapay-monitor"):
        spec = settings["worker_specs"][name]
        raw, prior = worker.read_pin(spec)
        old, new = plan["old_id"], api["Id"]
        if name == "univapay-monitor":
            old, new = (old, api["Image"], source), (new, api["Image"], source)
        require(prior in (old, new), "stripe_worker_reference_unknown")
        def ready():
            if name != "univapay-monitor":
                reader["idle_oneshots"](settings, guard, [name])
            elif not worker.monitor_idle(settings, reader, guard):
                require(spec["kind"] == "identity" and prior == old and old != new
                        and api["Image"] == plan["image"] and api["State"]["Running"]
                        and api["Config"]["Labels"]["org.opencontainers.image.revision"] == source,
                        "stripe_monitor_replacement_changed")
                worker.verify_monitor_replacement(release, settings, reader, api, plan["old_id"], guard,
                                                  wait_for_tick=True)
        worker.replace_pin(name, spec, new, raw, prior, ready, guard)


def entry(args, folder, operation="stripe-test-env"):
    windowed = operation == "stripe-window-env"
    app = operation == "api-env" or windowed
    if windowed:
        import old_test_stripe_window as window
    if app:
        import old_test_api_env as settings_env

    def projected(api, phase, baseline):
        if app:
            if windowed:
                phase = window.changes(api, phase)
            return settings_env.project(api, phase, folder, prewrite=baseline)[2]
        return project(api, phase, folder)[2]

    with simple.runtime_lock(folder, session_directory=True), simple.runtime_lock(simple.SESSIONS, session_directory=True), \
            simple.runtime_lock() as lock, simple.runtime_lock(canonical.F2B_LOCK) as f2b:
        simple.canonical_idle(args.session)
        raw = host.checked_file(simple.BINDINGS, True)
        reg = json.loads(raw)
        site = reg["site"]
        phase, release, asset, procedure = enroll_context(reg, args.session, operation)
        definition = folder / "plan.json"
        journal = folder / "journal.json"
        adoption = simple.SESSIONS / "adoption.json"
        source = asset["source"]
        api = canonical.inspect(canonical.API)
        require(api["Name"] == "/" + site["containers"]["api"]["name"] and api["State"]["Running"]
                and api["Image"] == asset["identity"] and api["Config"]["Labels"]["org.opencontainers.image.revision"]
                == source, "stripe_api_identity_changed")
        log = read(journal) if journal.exists() else {}
        def guard():
            lock()
            f2b()
            require(host.checked_file(simple.BINDINGS, True) == raw, "stripe_registry_changed")
        if args.prepare and not definition.exists():
            require(read(adoption)["current_adoption"]["registry_sha256"] == fingerprint(raw),
                    "stripe_adoption_changed")
            host.container(site, "api")
            compose = host.compose_binding(api, site["containers"]["api"])
            check_pins(site, api, source)
            if app:
                if windowed:
                    window.dashboard(site, args.session)
                    window.predecessor(api, args.session)
                changes = window.changes(api, phase) if windowed else phase
                extra = settings_env.stage(api, changes, folder, site)
            else:
                extra = {}
                simple.persist(folder / "stripe.compose.json", override(phase))
            after = projected(api, phase, {"compose": compose, **extra})
            plan = dict(environment="old-test", operation=operation, session=args.session, phase=phase,
                        site_policy=fingerprint(raw), release=simple.digest(release), sources=release["sources"],
                        contract=release["contract"], artifact=asset["artifact_id"], image=asset["identity"],
                        old_id=api["Id"], before=host.stable_container(api), compose=compose, after=after, **extra)
            guard()
            simple.persist(definition, plan)
        plan = read(definition)
        key = simple.digest(plan)
        require(plan["environment"] == "old-test" and plan["operation"] == operation and
                plan["session"] == args.session and phase == plan["phase"] and plan["release"] == simple.digest(release)
                and plan["image"] == api["Image"] and plan["sources"] == release["sources"]
                and plan["contract"] == release["contract"] and plan["artifact"] == asset["artifact_id"],
                "stripe_plan_changed")
        if args.prepare:
            require(plan["site_policy"] == fingerprint(raw) and log.get("plan", key) == key, "stripe_session_changed")
            if not log:
                simple.persist(journal, {"plan": key})
            print(key)
            return
        require(log.get("plan") == key, "stripe_journal_changed")
        if log.get("terminal") == "PASS":
            print("PASS")
            return
        intended = copy.deepcopy(reg)
        intended["site"]["containers"]["api"].update(plan["after"])
        # persist() uses this exact serialization for the registry.
        next_digest = fingerprint(json.dumps(intended, sort_keys=True, allow_nan=False).encode())
        active_digest = fingerprint(raw)
        accepted = log.get("accepted_registry")
        require(active_digest == plan["site_policy"] or
                (accepted == active_digest == next_digest and log.get("intent") == key), "stripe_registration_drift")
        ad = read(adoption)
        require(simple.DIGEST.fullmatch(ad["current_adoption"]["registry_sha256"]) and
                ad["current_adoption"]["registry_sha256"] in (plan["site_policy"], accepted) and
                (active_digest != plan["site_policy"] or ad["current_adoption"]["registry_sha256"] == active_digest),
                "stripe_adoption_changed")
        if app:
            file_digest = settings_env.file_state(api, plan)[2]
            if accepted or api["Id"] != plan["old_id"]:
                require(log.get("intent") == key, "api_env_successor_without_intent")
                settings_env.successor(api, plan, folder, log)
            elif log.get("intent") != key:
                require(file_digest == plan["env_before"], "api_env_file_without_intent")
            require(settings_env.worker_states(site) == plan["workers"], "api_env_workers_changed")
            if log.get("intent") == key:
                api = settings_env.complete_network(api, plan)
        if accepted is None:
            require(active_digest == plan["site_policy"], "stripe_baseline_changed")
            previous = api["Id"] == plan["old_id"] and host.stable_container(api) == plan["before"]
            if previous:
                require(host.compose_binding(api, site["containers"]["api"]) == plan["compose"]
                        and projected(api, phase, plan) == plan["after"], "stripe_baseline_changed")
                check_pins(site, api, source)
                names = [name for name in (*simple.PIN_ACCEPTANCE, "d4", "univapay-receipts",
                                           "prize-exchange", "scheduled-publish")
                         if plan.get("workers", release["workers"]).get(name) == "active"]
                host.pinned(site["ordinary_timers"]["reader"])["idle_oneshots"](site, guard, names)
            else:
                require(log.get("intent") == key and host.stable_container(api) == plan["after"]["configuration"],
                        "stripe_reconcile_api_before_retry")
            # Site-specific prerequisites include signed webhook acceptance before enabling the worker,
            # and successful scheduled invocations of both existing timers before selecting Stripe.
            if not app:
                require(procedure["ready"](plan, api, guard) is True, "stripe_phase_prerequisites")
            log["request_deadline"] = int(time.time()) + 600
            simple.persist(journal, log)
            scope = measurement_scope(plan, asset, log["request_deadline"])
            site_ops = simple.Site(plan)
            site_ops.guard = guard
            material = site_ops.private_operation("php-gate-inputs", "api", scope)
            receipt = simple.php_measurement(plan, scope, material, folder, guard,
                        lambda data: site_ops.private_operation("authorize-php-request", "api", data))
            def before_effect():
                guard()
                require(receipt["result"] == "PASS" and receipt["binding"] == scope and
                        receipt["measured"] <= time.time() < receipt["expires"], "stripe_receipt_expired")
            before_effect()
            log.update(intent=key, receipt=receipt["receipt_digest"])
            simple.persist(journal, log)
            # On recovery, the API may already be private. Check fresh financial state before reconnecting it.
            private_api = windowed and plan["egress"][0] not in canonical.inspect(canonical.API)["NetworkSettings"]["Networks"]
            fence = window.financial_window(site, args.session) if windowed and (previous or private_api) else nullcontext()
            with fence as financial_guard:
                def cutover_guard():
                    before_effect()
                    if financial_guard:
                        financial_guard()
                if app:
                    api = settings_env.complete_network(canonical.inspect(canonical.API), plan, cutover_guard)
                if previous:
                    if app:
                        changes = window.changes(api, phase) if windowed else phase
                        settings_env.publish(api, dict(plan, phase=changes), cutover_guard)
                    else:
                        publish_switches(api, phase, cutover_guard)
                    spec = dict(environment="old-test", target="api", plan=key, identity=api["Image"],
                                previous=api["Image"], container=api["Id"], compose_digest=plan["compose"])
                    simple.switch_service("api", api["Image"], args.session, key, spec, cutover_guard, env_plan=plan)
            api = host.container(intended["site"], "api")
            require(api["Id"] != plan["old_id"] and api["Image"] == plan["image"], "stripe_successor_unknown")
            if app:
                settings_env.successor(api, plan, folder, log)
                log["successor"] = api["Id"]
                simple.persist(journal, log)
            if windowed:
                window.verify_laravel(api, site, phase)
            rebind(site, plan, release, api, before_effect)
            check_pins(site, api, source)
            host.compose_binding(api, intended["site"]["containers"]["api"])
            route = host.pinned(site["routes"])["route"](release, "api", None, guard)
            require(simple.health("api", simple.http_health("api", route)), "stripe_api_unhealthy")
            before_effect()
            log["accepted_registry"] = next_digest
            simple.persist(journal, log)
        require(log["accepted_registry"] == next_digest, "stripe_accepted_registration_changed")
        api = host.container(intended["site"], "api")
        require(api["Id"] != plan["old_id"], "stripe_successor_unknown")
        host.compose_binding(api, intended["site"]["containers"]["api"])
        check_pins(site, api, source)
        if app:
            settings_env.successor(api, plan, folder, log)
            require(settings_env.worker_states(site) == plan["workers"], "api_env_final_state_changed")
        guard()
        if active_digest != next_digest:
            simple.persist(simple.BINDINGS, intended)
        require(fingerprint(host.checked_file(simple.BINDINGS, True)) == next_digest, "stripe_registration_failed")
        if ad["current_adoption"]["registry_sha256"] != next_digest:
            ad.setdefault("ordinary_adoption_history", []).append(ad["current_adoption"].copy())
            record = {"session": args.session, "plan": key}
            if not app:
                record["phase"] = phase
            ad["current_adoption"]["api_env_activation" if app else "stripe_env_activation"] = record
            ad["current_adoption"]["registry_sha256"] = next_digest
            simple.persist(adoption, ad)
        require(read(adoption)["current_adoption"]["registry_sha256"] == next_digest, "stripe_adoption_failed")
        log.update(terminal="PASS")
        simple.persist(journal, log)
        print("PASS")
