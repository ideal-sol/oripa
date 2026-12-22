"""Run just one approved game command against the current accepted OLD Test API."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import old_test_game as game
import old_test_game_runtime as runtime
import old_test_host as host
import old_test_migration_host as db
import old_test_simple as simple
from old_test_simple_source import PLATFORM, require


def active(site, api):
    cfg = api["Config"]
    require(api["State"]["Running"] and api["State"]["Health"]["Status"] == "healthy"
            and cfg["Labels"]["com.docker.compose.service"] == runtime.SERVICE, "game_api_unavailable")
    source = cfg["Labels"]["org.opencontainers.image.revision"]
    runtime.admitted(api, source)
    # Bind to the actual immutable switch file. A tag or an orphaned load is not adoption.
    layers = cfg["Labels"]["com.docker.compose.project.config_files"].split(",")
    layer = Path(layers[-1])
    require(layer.name == "switch.api.json" and layer.parent.parent == simple.SESSIONS
            and simple.SESSION.fullmatch(layer.parent.name), "game_api_switch_unknown")
    plan, journal = (json.loads(host.checked_file(layer.parent / name, True))
                     for name in ("plan.json", "journal.json"))
    require(plan["environment"] == "old-test" and plan["session"] == layer.parent.name
            and journal["plan"] == simple.digest(plan) and journal["terminal"] == "Technical PASS"
            and journal["results"]["api"] == "PASS" and plan["sources"][PLATFORM]["sha"] == source
            and simple.asset(plan, "api", journal["assets"]["api"]) == api["Image"], "game_api_not_accepted")
    if source == game.SOURCE:
        require(journal.get("writer_fence", {}).get("released_ns")
                and game.selected(plan, plan["migration"]["files"])
                and all(journal["completed"].get("migrate/" + name) == "PASS" for name in game.MIGRATIONS),
                "game_transition_unconfirmed")
    host.compose_binding(api, site["containers"]["api"])
    entries = db.files(site, source)
    game.prefix(entries, db.files(site, game.BASE))
    require(game.stage(db.read_database(site, game.SCHEMA), sorted(entries)) == 3, "game_schema_not_ready")
    runtime.probe(["/usr/bin/docker", "exec", "-i", api["Id"], "php"])
    return source


def permits(site):
    root = Path(site["database"]["writer_fence"]["permit_directory"])
    for directory in (*root.parents, root):
        simple.trusted(directory, directory=True)
    for name in ("human-open", "deploy-open"):
        simple.trusted(root / name, private=True)
    require(not list(root.glob("held-*")), "game_ingress_closed")


def run(job):
    require(job in ("publish", "purge"), "game_job_invalid")
    simple.installed_entry()
    with simple.runtime_lock() as guard:
        simple.canonical_idle()
        raw = host.checked_file(simple.BINDINGS, True)
        registry = json.loads(raw)
        site = registry["site"]
        adoption = json.loads(host.checked_file(simple.SESSIONS / "adoption.json", True))["current_adoption"]
        require(registry["environment"] == "old-test" and site["machine"] == hashlib.sha256(
            Path("/etc/machine-id").read_bytes()).hexdigest()
            and adoption["registry_sha256"] == "sha256:" + hashlib.sha256(raw).hexdigest()
            and site.get("game_timers") == ["publish", "purge"], "game_job_not_registered")
        permits(site)
        api = host.container(site, "api")
        source = active(site, api)
        marker = simple.SESSIONS / ".game-running.json"
        guard()
        permits(site)
        record = dict(job=job, source=source, image=api["Image"])
        # On a disconnected Docker client the host cannot infer that Artisan has exited.
        # Keep the marker until an operator reconciles, even across a host restart.
        simple.persist(marker, record)
        result = subprocess.run(["/usr/bin/docker", "exec", api["Id"], "php", "artisan",
                                 "v2:game-gachas:" + job, "--no-interaction", "--quiet"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=480)
        guard()
        require(result.returncode == 0 and host.container(site, "api")["Id"] == api["Id"],
                "game_command_requires_reconciliation")
        marker.unlink()
        print(json.dumps(dict(record, exit_status=0)), flush=True)


if __name__ == "__main__":
    try:
        require(len(sys.argv) == 2, "game_job_invalid")
        run(sys.argv[1])
    except Exception:
        sys.exit("OLD Test game command not confirmed; inspect permits, adoption and intent")
