"""Forward repair of the held OLD Test game API, under the ordinary deploy locks."""
from contextvars import ContextVar
import json

import old_test_game as game
import old_test_game_runtime as runtime
import old_test_host as host
import old_test_simple as simple
from old_test_simple_source import require

SESSION = "OLDTEST-GAME-20261222"
ORIGINAL = ["php", "artisan", "serve", "--host=0.0.0.0", "--port=8000"]
FIXED = ORIGINAL + ["--no-reload"]
PRIVATE = ContextVar("game_private_api", default=None)


def scope(plan, journal):
    done = journal["completed"]
    expected = {"prepare-build/api+admin": "PASS", "prepare-build/storefront": "PASS",
                "switch/admin": "PASS", "switch/api": "STARTED"}
    expected.update({"drain/" + name: "PASS" for name in game.WRITERS})
    expected.update({"migrate/" + name: "PASS" for name in game.MIGRATIONS})
    marker = journal["writer_fence"]
    require(plan["session"] == SESSION and game.selected(plan, plan["migration"]["files"])
            and plan["migration"]["writers"] == game.WRITERS and plan["migration"]["backup"] is False
            and done == expected and journal["plan"] == marker["plan"] == simple.digest(plan)
            and not journal.get("terminal")
            and journal["results"] == {"admin": "PASS", "api": "FAIL"}
            and not set(marker).intersection(("release_started_ns", "released_ns", "cancelling")),
            "game_http_scope_changed")


def measured(api):
    # Compare the single authorized command delta against the original immutable
    # registration. A private projection exists only inside locked reconciliation.
    cfg = api["Config"]
    require(cfg["Cmd"] in (ORIGINAL, FIXED), "game_http_command_changed")
    result = dict(api, Config=dict(cfg, Cmd=ORIGINAL))
    pending = PRIVATE.get()
    if pending:
        private, egress, network_id = pending
        nets = api["NetworkSettings"]["Networks"]
        require(set(nets) in ({private}, {private, egress}), "game_http_network_changed")
        if egress not in nets:
            nets = dict(nets, **{egress: {"NetworkID": network_id}})
            result["NetworkSettings"] = dict(api["NetworkSettings"], Networks=nets)
    return result


def http_child(api):
    # Compare inside the admitted API. Never return environment contents.
    script = r"""
$names = ["DB_HOST","DB_DATABASE","DB_USERNAME","DB_PASSWORD","REDIS_HOST","REDIS_PORT",
          "APP_KEY","FILESYSTEM_DISK","APP_ENV"];
$count = 0;
foreach (glob("/proc/[0-9]*/cmdline") as $path) {
    $args = explode(chr(0), (string) @file_get_contents($path));
    if (!in_array("-S", $args, true) || !in_array("0.0.0.0:8000", $args, true)) continue;
    $count++;
    $env = explode(chr(0), (string) @file_get_contents(dirname($path)."/environ"));
    foreach ($names as $name) {
        $value = getenv($name);
        if ($value === false || $value === "" || !in_array($name."=".$value, $env, true)) exit(1);
    }
}
exit($count === 1 ? 0 : 1);
"""
    host.run(["/usr/bin/docker", "exec", api["Id"], "php", "-r", script])


def repair(plan, journal, save, guard, inspect_host, secure):
    from old_test_fenced_release import select

    scope(plan, journal)
    site = host.config(plan)
    spec = site["containers"]["api"]
    image = simple.asset(plan, "api", journal["assets"]["api"])
    require("game_mount" in spec and host.cached(plan, "api") == journal["assets"]["api"],
            "game_http_admission_changed")
    private = site["database"]["private_network"]
    require(private.endswith("_v2_private"), "game_private_network_unknown")
    egress = private[:-len("_private")] + "_api_egress"
    net = host.canonical.decoded(["docker", "network", "inspect", egress])[0]
    require(net["Name"] == egress and net["Id"], "game_egress_unknown")
    token = PRIVATE.set((private, egress, net["Id"]))
    try:
        fence = select(plan, journal, save, guard)
        fence.owned()
        fence.check("closed")
        pre = inspect_host()
        require(pre["identities"]["api"] == image and
                pre["identities"]["admin"] == journal["assets"]["admin"]["identity"]
                and pre["identities"]["storefront"] == plan["previous"]["storefront"],
                "game_repair_runtime_changed")
        current = host.container(site, "api")
        require(current["State"]["Running"] and current["Image"] == image, "game_api_not_running")
        host.compose_binding(current, spec)
        canonical = host.canonical
        folder = simple.SESSIONS / SESSION
        overlay = folder / "game-http.json"
        layer = {"services": {runtime.SERVICE: {"command": FIXED}}}
        command, env = canonical.compose(current)
        require(command[-2:] == ["-f", str(folder / "switch.api.json")], "game_switch_layer_changed")
        switch = canonical.Deployment({}, folder / "switch")
        switch.runtime["api"] = measured(current)
        secure("api", "switch", "api")

        def check():
            guard()
            fence.owned()

        if current["Config"]["Cmd"] == ORIGINAL:
            require(set(current["NetworkSettings"]["Networks"]) == {private}
                    and "game_http" not in journal,
                    "game_http_effect_unknown")
            # Keep the existing final switch layer and its plan binding.
            if overlay.exists():
                require(json.loads(host.checked_file(overlay, True)) == layer, "game_http_layer_changed")
            else:
                simple.persist(overlay, layer)
            command[-2:-2] = ["-f", str(overlay)]
            model = canonical.decoded(command + ["config", "--format", "json"], environment=env)
            service = model["services"][runtime.SERVICE]
            require(service["command"] == FIXED and service["image"] == image, "game_http_override_changed")
            metadata = canonical.decoded(["docker", "image", "inspect", image])[0]
            effective = dict(entry.split("=", 1) for entry in metadata["Config"].get("Env", []))
            effective.update({k: str(v) for k, v in service.get("environment", {}).items()})
            switch.check_image_environment("api", image, effective, current)
            service.update(command=ORIGINAL, image="approved-runtime-image")
            require(simple.digest(model) == spec["game_mount"]["compose"], "game_http_compose_changed")
            fence.check("pre-switch")
            journal["game_http"] = {"previous": current["Id"], "state": "STARTED"}
            save(journal)
            check()
            require(host.container(site, "api")["Id"] == current["Id"], "game_http_container_changed")
            canonical.run(command + ["up", "-d", "--no-build", "--no-deps", "--pull", "never", runtime.SERVICE],
                          environment=env)
        live = host.container(site, "api")
        require(live["Config"]["Cmd"] == FIXED and live["Id"] != journal["game_http"]["previous"]
                and canonical.compose(live)[0][-4:] == ["-f", str(overlay), "-f", str(folder / "switch.api.json")]
                and json.loads(host.checked_file(overlay, True)) == layer, "game_http_recreation_unknown")
        host.compose_binding(live, spec)
        if set(live["NetworkSettings"]["Networks"]) == {private}:
            switch.wait(lambda: switch.readiness("api", image, [private], private=True))
            runtime.verify_live(live, image)
            http_child(live)
            check()
            require(host.container(site, "api")["Id"] == live["Id"], "game_http_private_changed")
            journal["game_http"].update(state="PRIVATE_PASS", container=live["Id"])
            save(journal)
            check()
            canonical.run(["docker", "network", "connect", net["Id"], live["Id"]])
        require(journal["game_http"].get("container") == live["Id"], "game_private_proof_missing")
    finally:
        PRIVATE.reset(token)
    check()
    switch.wait(lambda: switch.readiness("api", image, [private, egress]))
    accepted = host.container(site, "api")
    require(accepted["Id"] == live["Id"], "game_http_successor_changed")
    runtime.verify_live(accepted, image)
    http_child(accepted)
    check()
    journal["game_http"]["state"] = "PASS"
    save(journal)
