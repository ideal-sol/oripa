"""The sole OLD Test game input is a private read-only file, never a Compose environment value."""
import json
import os
from pathlib import Path
import re
import subprocess

import old_test_game as game
import old_test_host as host
import old_test_simple as simple
from old_test_simple_source import PLATFORM, require

KEY_FILE = Path("/etc/oripa-v2/old-test-game.env")
DEST = "/var/www/backend/.env"
SERVICE = "test-api"
CHECK = r"""
require "vendor/autoload.php";
$app = require "bootstrap/app.php";
$app->make(\Illuminate\Contracts\Console\Kernel::class)->bootstrap();
$key = config("v2_draw.player_key");
exit(is_string($key) && strlen($key) >= 32 && hash_equals(stream_get_contents(STDIN), $key)
    && config("v2_draw.game_probes") === false
    && \App\Domain\Catalog\Services\V2GachaPurchaseRight::paymentClassification() === "test" ? 0 : 1);
"""


def secret():
    simple.trusted(KEY_FILE.parent, private=True, directory=True)
    raw = host.checked_file(KEY_FILE, True)
    require(KEY_FILE.stat().st_nlink == 1 and re.fullmatch(rb"V2_GAME_PLAYER_KEY=[0-9a-f]{96}\n", raw),
            "game_input_invalid")
    return raw.rstrip(b"\n").split(b"=", 1)[1]


def volume():
    return dict(type="bind", source=str(KEY_FILE), target=DEST, read_only=True, bind={"create_host_path": False})


def project_mount(model):
    svc = model["services"][SERVICE]
    require("V2_GAME_PLAYER_KEY" not in svc["environment"]
            and not any(m["target"] == DEST for m in svc["volumes"]), "game_input_conflict")
    # Compose renders create_host_path=false as an empty bind mapping.
    svc["volumes"].append(dict(volume(), bind={}))


def registration(api):
    secret()
    require(api["Config"]["Labels"]["org.opencontainers.image.revision"] == game.BASE
            and not game.mounted(api), "game_previous_source_changed")
    command, env = host.canonical.compose(api)
    model = host.canonical.decoded(command + ["config", "--format", "json"], environment=env)
    project_mount(model)
    model["services"][SERVICE]["image"] = "approved-runtime-image"
    projected = dict(api, Mounts=api["Mounts"] + [
        dict(Type="bind", Source=str(KEY_FILE), Destination=DEST, RW=False)])
    return dict(compose=simple.digest(model), configuration=host.stable_container(projected))


def admitted(api, source):
    mounts = game.mounted(api)
    cfg = api["Config"]
    item = host.cached_source("api", source)
    require(item and item["source"] == item["revision"] == cfg["Labels"]["org.opencontainers.image.revision"] == source
            and item["repository"] == PLATFORM and item["target"] == "old-test" and item["role"] == "api"
            and item["identity"] == item["verified_local_identity"] == api["Image"]
            and len(mounts) == 1 and mounts[0]["Type"] == "bind" and mounts[0]["Source"] == str(KEY_FILE)
            and mounts[0]["RW"] is False and not any(k.startswith("V2_GAME_PLAYER_KEY=") for k in cfg["Env"]),
            "game_mount_or_image_changed")


def mount_change(target, current, image, binding, session):
    plan = json.loads(host.checked_file(simple.SESSIONS / session / "plan.json", True))
    require(target == "api" and plan["session"] == session and simple.digest(plan) == binding
            and game.selected(plan, plan["migration"]["files"])
            and simple.asset(plan, target, host.cached(plan, target)) == image
            and registration(current) == host.config(plan)["containers"]["api"]["game_mount"],
            "game_switch_not_approved")
    return {"volumes": [volume()]}


def probe(args, descriptors=()):
    # No config values, hashes, PHP errors or subprocess output in the journal.
    result = subprocess.run(args + ["-r", CHECK], input=secret(), pass_fds=descriptors, timeout=30,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    require(result.returncode == 0, "game_effective_setting_failed")


def candidate(plan, item):
    settings = host.config(plan)
    api = host.container(settings, "api")
    image = simple.asset(plan, "api", item)
    require(game.selected(plan, plan["migration"]["files"])
            and registration(api) == settings["containers"]["api"]["game_mount"],
            "game_projection_changed")
    host.compose_binding(api, settings["containers"]["api"])
    command, env = host.canonical.compose(api)
    model = host.canonical.decoded(command + ["config", "--format", "json"], environment=env)
    values = model["services"][SERVICE]["environment"]
    require(all(isinstance(v, str) and re.fullmatch("[A-Za-z_][A-Za-z_0-9]*", k) for k, v in values.items())
            and "V2_GAME_PLAYER_KEY" not in values, "game_candidate_environment_changed")
    args = ["/usr/bin/docker", "run", "--rm", "-i", "--pull=never", "--network=none", "--read-only",
            "--log-driver=none", "--no-healthcheck", "--cap-drop=ALL", "--security-opt=no-new-privileges",
            "--tmpfs=/tmp:rw,noexec,nosuid,size=16m", "--mount", f"type=bind,source={KEY_FILE},target={DEST},readonly"]
    # Never transfer application variables into the Docker client's environment.
    require(all("\n" not in v and "\r" not in v for v in values.values()), "game_multiline_environment")
    with os.fdopen(os.memfd_create("candidate-env"), "wb+") as stream:
        for name, value in values.items():
            stream.write(f"{name}={value}\n".encode())
        stream.seek(0)
        fd = stream.fileno()
        probe(args + ["--env-file", f"/proc/self/fd/{fd}", "--entrypoint", "php", image], (fd,))


def verify_live(api, identity):
    admitted(api, game.SOURCE)
    require(api["Image"] == identity and api["State"]["Running"], "game_api_not_running")
    probe(["/usr/bin/docker", "exec", "-i", api["Id"], "php"])
