"""Prepare an isolated next-start release and its recoverable systemd definition."""

import hashlib
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import subprocess
import tarfile
import tempfile
import time

import old_test_host as host
import old_test_simple as simple
import old_test_timing as timing
from old_test_simple_source import SITE, require

UNIT = re.compile(r"luxe-pack-storefront-old-test-pr[1-9][0-9]*\.service")


def release_path(plan, spec):
    src = plan["sources"][SITE]
    require(
        type(src["pr"]) is int and src["pr"] > 0 and simple.SHA.fullmatch(src["sha"]),
        "invalid_storefront_source",
    )
    name = spec["release_pattern"].replace("{pr}", str(src["pr"]))
    require(re.fullmatch("[a-zA-Z0-9_-]+", name), "invalid_release_name")
    return Path(spec["parent"]) / name


def ref(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return "sha256:" + digest.hexdigest()


@timing.measure("storefront-compiled-hash")
def built_files(release):
    result = hashlib.sha256()
    roots = [release / ".next/server", release / ".next/static"]
    files = [
        release / "pnpm-lock.yaml",
        release / ".next/BUILD_ID",
        release / ".next/required-server-files.json",
    ]
    for root in roots:
        require(root.is_dir(), "storefront_build_output_missing")
        files.extend(p for p in root.rglob("*") if p.is_file())
    for path in sorted(files):
        require(path.resolve(strict=True).is_relative_to(release), "storefront_build_symlink_outside_release")
        result.update(str(path.relative_to(release)).encode() + b"\0")
        result.update(hashlib.sha256(path.read_bytes()).digest())
    return result.hexdigest()


def unpack_release(stream, staging):
    # staging is a new root-private directory. Each ordinary file has a real
    # directory we created as its parent. Publish symlinks only after all file
    # writes, so no archive entry can redirect an extraction through a link.
    require(not any(staging.iterdir()), "storefront_staging_not_empty")
    directories = {Path(".")}
    links = []
    with tarfile.open(fileobj=stream, mode="r:") as archive:
        for member in archive:
            name = Path(member.name)
            require(not name.is_absolute() and ".." not in name.parts, "storefront_archive_path")
            if name == Path("."):
                require(member.isdir(), "storefront_archive_root")
                continue
            require(name.parent in directories, "storefront_archive_parent")
            path = staging / name
            if member.isdir():
                path.mkdir()
                path.chmod(0o755)
                os.utime(path, (member.mtime, member.mtime))
                directories.add(name)
            elif member.type in (tarfile.REGTYPE, tarfile.AREGTYPE) and member.sparse is None:
                with path.open("xb") as output, archive.extractfile(member) as source:
                    shutil.copyfileobj(source, output, 1024 * 1024)
                    mode = member.mode & 0o111 if member.mode & 0o100 else 0
                    os.fchmod(output.fileno(), 0o644 | mode)
                os.utime(path, (member.mtime, member.mtime))
            elif member.issym():
                links.append(member)
            else:
                raise simple.Hold("storefront_special_file")
        for member in links:
            link = tarfile.data_filter(member, staging)
            (staging / link.name).symlink_to(link.linkname)
        for member in links:
            require((staging / member.name).resolve(strict=True).is_relative_to(staging),
                    "storefront_external_dependency_link")


def seal_release(data_dir, staging, user, scratch):
    # The build user owns its working tree. Read it with that account's access,
    # then unpack one immutable stream into a root-private directory.
    with tempfile.TemporaryFile(dir=scratch) as stream:
        with timing.measure("storefront-archive"):
            subprocess.run(
                ["/usr/sbin/runuser", "-u", user, "--", "/usr/bin/prlimit", "--fsize=3221225472", "--",
                 "/usr/bin/tar", "--one-file-system", "--hard-dereference", "-C", str(data_dir), "-cf", "-", "."],
                stdout=stream, stderr=subprocess.DEVNULL, timeout=240, check=True,
            )
        stream.seek(0)
        with timing.measure("storefront-extract"):
            unpack_release(stream, staging)


def unit_fields(name):
    require(UNIT.fullmatch(name), "unexpected_storefront_unit")
    out = host.run(
        [
            "/usr/bin/systemctl",
            "show",
            name,
            "--property=Id,User,ActiveState,WorkingDirectory,FragmentPath,DropInPaths,MainPID",
        ]
    )
    return dict(line.split("=", 1) for line in out.decode().splitlines())


def enrolled_node(binding):
    version = binding["node_version"]
    node = Path(binding["node"])
    require(re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", version)
            and node == Path("/opt/oripa-old-test/node") / version / "bin/node"
            and str(node) == binding["node"], "storefront_node_path_changed")
    for parent in node.parents:
        simple.trusted(parent, directory=True)
    simple.trusted(node)
    require(ref(node) == binding["node_digest"]
            and host.run([str(node), "--version"]).decode().strip() == version,
            "review_storefront_node_update")
    return node


def release_node(spec, identity, manifest):
    binding = spec.get("retained_nodes", {}).get(identity, spec)
    node = enrolled_node(binding)
    require(manifest.get("node") == str(node) and manifest.get("node_version") == binding["node_version"]
            and "sha256:" + str(manifest.get("node_sha256")) == binding["node_digest"],
            "storefront_manifest_node_changed")
    return node


def unit_template(raw, release, node):
    executable = str(node).encode()
    require(raw.splitlines().count(b'ExecStart="' + executable + b'" "' + str(release).encode()
            + b'/node_modules/next/dist/bin/next" "start" "--hostname" "127.0.0.1" "--port" "3241"') == 1,
            "storefront_unit_command_changed")
    return raw.replace(str(release).encode(), b"BOUND_RELEASE").replace(executable, b"BOUND_NODE")


def live(spec):
    pattern = "luxe-pack-storefront-old-test-pr*.service"
    rows = (
        host.run(
            [
                "/usr/bin/systemctl",
                "list-units",
                pattern,
                "--state=running",
                "--no-legend",
                "--plain",
                "--no-pager",
            ]
        )
        .decode()
        .splitlines()
    )
    names = [line.split()[0] for line in rows if line.split() and UNIT.fullmatch(line.split()[0])]
    require(len(names) == 1, "storefront_listener_unit_ambiguous")
    name = names[0]
    unit = unit_fields(name)
    release = Path(unit["WorkingDirectory"])
    require(
        release.is_absolute()
        and release.resolve(strict=True) == release
        and release.parent == Path(spec["parent"])
        and unit["User"] == spec["user"]
        and unit["ActiveState"] == "active"
        and not unit["DropInPaths"],
        "storefront_runtime_binding_changed",
    )
    raw = host.checked_file(Path(unit["FragmentPath"]))
    manifest = release / "artifact-manifest.json"
    info = json.loads(host.checked_file(manifest))
    identity = ref(manifest)
    node = release_node(spec, identity, info)
    require(unit["Id"] == name and re.fullmatch(r"[1-9][0-9]*", unit["MainPID"])
            and (Path("/proc") / unit["MainPID"] / "exe").samefile(node), "storefront_mainpid_node_changed")
    normalized = unit_template(raw, release, node)
    require(
        hashlib.sha256(normalized).hexdigest() == spec["unit_template"],
        "storefront_service_definition_changed",
    )
    simple.storefront_layout(str(release), identity, info["build_id"])
    return name, release, raw


def current(settings):
    spec = settings["storefront"]
    _, release, _ = live(spec)
    return ref(release / "artifact-manifest.json"), spec["unit_template"]


def recipe(plan, settings):
    spec = settings["storefront"]
    return simple.digest(
        [
            plan["sources"][SITE]["sha"],
            plan["contract"],
            spec["node"],
            spec["node_version"],
            spec["node_digest"],
            spec["pnpm_version"],
            spec["public_environment"],
            spec["unit_template"],
        ]
    )


def paths(plan):
    spec = host.config(plan)["storefront"]
    release = release_path(plan, spec)
    return spec, release, "luxe-pack-storefront-old-test-pr" + str(plan["sources"][SITE]["pr"]) + ".service"


def local_asset(plan):
    spec, release, _ = paths(plan)
    if not release.exists():
        return None
    stored = host.cached(plan, "storefront")
    if not stored:
        progress = simple.SESSIONS / plan["session"] / "storefront-build-progress.json"
        state = json.loads(host.checked_file(progress, True)) if progress.exists() else {}
        require(state.get("plan") == simple.digest(plan) and state.get("publication"),
                "storefront_release_requires_provenance")
        # Only the approved build operation may finish this interrupted publication.
        return None
    return verified_release(plan, release, stored)


def verified_release(plan, release, stored):
    manifest = json.loads(host.checked_file(release / "artifact-manifest.json"))
    require(
        manifest["source_sha"] == plan["sources"][SITE]["sha"]
        and manifest["target"] == "old-test"
        and manifest["gtm_enabled"] is False
        and manifest["gtm_id"] is None,
        "storefront_manifest_mismatch",
    )
    simple.storefront_layout(str(release), stored["identity"], manifest["build_id"])
    if "compiled_sha256" in manifest:
        settings = host.config(plan)
        spec = settings["storefront"]
        expected_recipe = plan["recipes"]["storefront"]
        require(manifest.get("contract") == plan["contract"], "storefront_contract_changed")
        if "recipe" in manifest:
            require(manifest["recipe"] == expected_recipe == recipe(plan, settings), "storefront_recipe_changed")
        else:
            canonical = spec["canonical_release"]
            require(stored["identity"] == canonical["identity"] and expected_recipe == canonical["recipe"]
                    and manifest["build_authority"]["sha256"] == canonical["authority_sha256"]
                    and ref(release / "FILE_SHA256SUMS")[7:] == manifest["file_manifest_sha256"],
                    "storefront_canonical_provenance_changed")
        release_node(spec, stored["identity"], manifest)
        require(built_files(release) == manifest["compiled_sha256"], "storefront_compiled_files_changed")
    else:
        require(
            ref(release / "FILE_SHA256SUMS")[7:] == manifest["file_manifest_sha256"],
            "storefront_file_manifest_changed",
        )
    simple.asset(plan, "storefront", stored)
    return stored


@timing.measure("storefront-registration")
def publish_asset(plan, release, item, guard):
    directory = simple.SESSIONS / "assets/storefront"
    with simple.runtime_lock(directory, session_directory=True):
        guard()
        verified_release(plan, release, item)
        existing = host.cached(plan, "storefront")
        require(existing is None or existing == item, "different_asset_already_admitted")
        if existing is None:
            simple.persist(directory / (item["source"] + ".json"), item)


def stage(plan, target, data, guard):
    folder, _ = host.approved(plan, guard)
    require(
        target == "storefront" and target in plan["targets"] and data == ["storefront"],
        "storefront_build_scope",
    )
    spec, release, _ = paths(plan)
    if local_asset(plan):
        return
    source = plan["sources"][SITE]["sha"]
    require(recipe(plan, host.config(plan)) == plan["recipes"]["storefront"], "storefront_recipe_changed")
    repo = Path(spec["repository"])
    node = enrolled_node(spec)
    root = Path(spec["build_root"])
    work = root / plan["session"]
    progress = folder / "storefront-build-progress.json"
    stages = json.loads(host.checked_file(progress, True)) if progress.exists() else {"plan": simple.digest(plan)}
    require(stages["plan"] == simple.digest(plan), "storefront_build_plan_changed")
    if release.exists():
        require(stages.get("publication"), "storefront_release_requires_provenance")
        publish_asset(plan, release, stages["publication"], guard)
        if work.exists():
            simple.trusted(root, directory=True)
            simple.trusted(work, directory=True)
            clean_work(work, root, plan["session"])
        return
    for path in (root, release.parent):
        simple.trusted(path, directory=True)
        require(shutil.disk_usage(path).free >= 3 * 1024**3, "storefront_build_needs_3gib")
    work.mkdir(mode=0o755, exist_ok=True)
    simple.trusted(work, directory=True)
    os.chmod(work, 0o755)
    tree = host.run(["/usr/bin/git", "-C", str(repo), "rev-parse", source + "^{tree}"]).decode().strip()
    require(simple.SHA.fullmatch(tree), "storefront_source_not_cached")
    user = pwd.getpwnam(spec["user"])
    data_dir = work / "source"
    private_store = work / "pnpm-store"
    private_store.mkdir(mode=0o700, exist_ok=True)
    os.chown(private_store, user.pw_uid, user.pw_gid)
    home = work / "home"
    home.mkdir(mode=0o700, exist_ok=True)
    os.chown(home, user.pw_uid, user.pw_gid)
    archive = work / "source.tar"
    if not stages.get("source"):
        require(not data_dir.exists(), "storefront_partial_source_requires_reconciliation")
        data_dir.mkdir(mode=0o755)
        os.chown(data_dir, user.pw_uid, user.pw_gid)
        with timing.measure("storefront-source-archive"), archive.open("xb") as out:
            subprocess.run(["/usr/bin/git", "-C", str(repo), "archive", source], stdout=out, check=True)
        os.chmod(archive, 0o644)
        with timing.measure("storefront-source-extract"):
            host.run(["/usr/sbin/runuser", "-u", user.pw_name, "--", "/usr/bin/tar",
                      "--no-same-owner", "-xf", str(archive), "-C", str(data_dir)])
        stages["source"] = source
        simple.persist(progress, stages)
    require(stages["source"] == source, "storefront_stage_source_mismatch")
    require(not any(p.name != ".env.example" for p in data_dir.glob(".env*")), "unexpected_storefront_env_file")

    def sandbox(operation, cmd, seconds=600, directory=data_dir):
        guard()
        args = [
            "/usr/bin/systemd-run",
            "--quiet",
            "--wait",
            "--pipe",
            "--collect",
            "--service-type=exec",
            "--uid=" + user.pw_name,
            "--working-directory=" + str(directory),
            "--property=PrivateNetwork=yes",
            "--property=ProtectHome=yes",
            "--property=PrivateTmp=yes",
            "--property=NoNewPrivileges=yes",
            "--property=ProtectSystem=strict",
            "--property=ReadWritePaths=" + str(data_dir) + " " + str(private_store) + " " + str(home),
            "--property=RuntimeMaxSec=" + str(seconds),
            "--property=CPUQuota=100%",
            "--property=MemoryMax=2G",
            "--",
            "/usr/bin/env",
            "-i",
            "HOME=" + str(home),
            "NODE_ENV=production",
            "NEXT_TELEMETRY_DISABLED=1",
            "PATH=" + str(node.parent) + ":/usr/local/bin:/usr/bin:/bin",
        ]
        for k, v in spec["public_environment"].items():
            require(k.startswith("NEXT_PUBLIC_") and k != "NEXT_PUBLIC_GTM_ID", "unapproved_storefront_env")
            args.append(k + "=" + v)
        with timing.measure(operation):
            return host.run(args + cmd, timeout=seconds + 30)

    sandbox("storefront-contract", [str(node), "scripts/verify-vendored-artifacts.mjs"])
    pnpm = [str(node), spec["pnpm"]]
    pnpm_version = sandbox("storefront-pnpm-version", pnpm + ["--version"]).decode().strip()
    require(
        pnpm_version == spec["pnpm_version"],
        "storefront_pnpm_changed",
    )
    # pnpm writes index metadata even offline. Give it an independent copy-on-write
    # store; the existing development/storefront cache remains read-only.
    if not stages.get("dependencies"):
        sandbox(
            "storefront-store-copy",
            [
                "/usr/bin/cp",
                "-a",
                "--reflink=auto",
                "--no-preserve=ownership",
                spec["dependency_store"] + "/.",
                str(private_store),
            ],
        )
        sandbox(
            "storefront-install",
            pnpm + [
                "install",
                "--frozen-lockfile",
                "--offline",
                "--prod=false",
                "--store-dir",
                str(private_store),
            ],
        )
        stages["dependencies"] = True
        simple.persist(progress, stages)
    verifier = [str(node), "scripts/verify-old-test-node.mjs", str(node)]
    before = json.loads(sandbox("storefront-node-pre", verifier))
    require(before["node_version"] == spec["node_version"] and before["native_modules"] == "PASS"
            and before["manifest_verified"] is False, "storefront_node_verification_failed")
    if not stages.get("built"):
        require(not stages.get("building"), "storefront_build_status_unknown_inspect_output")
        stages["building"] = True
        simple.persist(progress, stages)
        sandbox("storefront-build", pnpm + ["build"], seconds=1800)
        stages["built"] = True
        simple.persist(progress, stages)
    sandbox("storefront-gtm", [str(node), "scripts/verify-gtm-build.mjs", "observe", ".", "disabled"])
    staging = Path(tempfile.mkdtemp(prefix=".oldtest-release-", dir=release.parent))
    try:
        seal_release(data_dir, staging, user.pw_name, folder)
        build_id = (staging / ".next/BUILD_ID").read_text().strip()
        observation = json.loads((staging / ".next/gtm-build-observation.json").read_bytes())
        require(
            build_id
            and observation["build_id"] == build_id
            and observation["gtm_enabled"] is False
            and observation["gtm_id"] is None,
            "storefront_build_observation_invalid",
        )
        manifest = dict(
            source_sha=source,
            git_tree=tree,
            build_id=build_id,
            contract=plan["contract"],
            target="old-test",
            node=str(node),
            node_sha256=spec["node_digest"][7:],
            node_version=before["node_version"],
            pnpm_version=pnpm_version,
            next_version=before["versions"]["next"],
            client_version=before["versions"]["client"],
            testkit_version=before["versions"]["testkit"],
            gtm_enabled=False,
            gtm_id=None,
            recipe=plan["recipes"]["storefront"],
        )
        manifest["compiled_sha256"] = built_files(staging)
        m = staging / "artifact-manifest.json"
        require(not m.exists() and not m.is_symlink(), "unexpected_source_manifest")
        m.write_text(json.dumps(manifest, sort_keys=True))
        os.chmod(m, 0o644)
        identity = ref(m)
        simple.storefront_layout(str(staging), identity, build_id)
        os.chmod(staging, 0o755)
        after = json.loads(sandbox("storefront-node-post", verifier + [str(m)], directory=staging))
        require(after == {**before, "manifest_verified": True}, "storefront_sealed_toolchain_changed")
        item = dict(target="old-test", role="storefront", repository=SITE, source=source,
                    recipe=plan["recipes"]["storefront"], contract=plan["contract"],
                    identity=identity, verified_local_identity=identity, runtime="next start",
                    dependencies_verified=True, vendored_contract_verified=True)
        guard()
        require(not release.exists(), "storefront_release_already_exists")
        stages["publication"] = item
        simple.persist(progress, stages)
        os.rename(staging, release)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    publish_asset(plan, release, item, guard)
    clean_work(work, root, plan["session"])


def clean_work(work, root, session):
    require(
        work.parent == root
        and work.name == session
        and work.resolve(strict=True) == work,
        "storefront_build_cleanup_binding_changed",
    )
    for scratch in (work / "pnpm-store", work / "home", work / "source"):
        if scratch.is_dir() and not scratch.is_symlink():
            shutil.rmtree(scratch)
    (work / "source.tar").unlink(missing_ok=True)


def serving_plan(identity, spec):
    # The pinned route reader validates the release, actual unit, MainPID,
    # cgroup, proxy and listening socket using its accepted deployment plan.
    for path in simple.SESSIONS.glob("*/journal.json"):
        journal = json.loads(host.checked_file(path, True))
        item = journal.get("assets", {}).get("storefront", {})
        if (item.get("identity") == identity and journal.get("terminal") == "Technical PASS"
                and journal.get("results", {}).get("storefront") == "PASS"):
            previous = json.loads(host.checked_file(path.with_name("plan.json"), True))
            require(journal["plan"] == simple.digest(previous)
                    and simple.asset(previous, "storefront", item) == identity, "serving_plan_changed")
            return previous
    # The route reader needs the admitted source and asset when the previous
    # handover was canonical and has no ordinary deployment journal.
    canonical = spec.get("canonical_release", {})
    require(canonical.get("identity") == identity, "serving_plan_unavailable")
    previous = dict(environment="old-test", targets=["storefront"], session=canonical["session"],
                    sources={SITE: canonical["source"]}, contract=canonical["contract"],
                    recipes={"storefront": canonical["recipe"]})
    require(simple.asset(previous, "storefront", host.cached(previous, "storefront")) == identity,
            "serving_plan_changed")
    return previous


def security_scope(plan, item, deadline):
    return dict(source=item["source"], identity=item["identity"], configuration=plan["configuration"],
                contract=plan["contract"], plan=simple.digest(plan), operation="switch", target="storefront",
                deadline=deadline)


def confirm_pre_handover(plan, folder, identity, guard):
    settings = host.config(plan)
    journal = json.loads(host.checked_file(folder / "journal.json", True))
    item = local_asset(plan)
    require("ordinary_policy" in plan and plan["targets"] == ["storefront"] and not plan["workers"]
            and plan["migration"] == {"files": [], "writers": [], "backup": False}
            and journal.get("completed") == {"prepare-build/storefront": "PASS", "switch/storefront": "STARTED"}
            and journal.get("results") == {"storefront": "FAIL"} and not journal.get("terminal")
            and item is not None and item["identity"] == identity and journal.get("assets") == {"storefront": item},
            "storefront_resume_scope")
    progress = json.loads(host.checked_file(folder / "storefront-build-progress.json", True))
    require(progress["plan"] == journal["plan"] == simple.digest(plan) and progress.get("built") is True
            and progress["source"] == item["source"] and progress["publication"] == item, "storefront_build_changed")
    receipt = json.loads(host.checked_file(folder / "storefront-health.json", True))
    expected = security_scope(plan, item, receipt["binding"]["deadline"])
    measured, expires = receipt["measured"], receipt["expires"]
    require(receipt["result"] == "PASS" and receipt["binding"] == expected
            and 0 < measured <= time.time() and measured < expires <= min(measured + 300, expected["deadline"])
            and receipt["receipt_digest"] == simple.digest([expected, measured])
            and journal["security"]["switch/storefront"] == dict(measured=measured, expires=expires,
                binding=simple.digest(expected), receipt_digest=receipt["receipt_digest"]), "storefront_receipt_changed")
    spec, _, new = paths(plan)
    old, previous, _ = live(spec)
    old_identity = ref(previous / "artifact-manifest.json")
    require(old_identity == plan["previous"]["storefront"] and old_identity != identity and old != new
            and not os.path.lexists(folder / "storefront-fallback.json")
            and not os.path.lexists(Path("/run/systemd/system") / new), "storefront_handover_may_have_started")
    def unit_state(name, fields):
        out = host.run(["/usr/bin/systemctl", "--timestamp=unix", "show", name, "--property=" + fields])
        return dict(line.split("=", 1) for line in out.decode().splitlines())
    state = unit_state(old, "MainPID,ExecMainPID,ExecMainStartTimestamp,ActiveEnterTimestamp,NRestarts")
    plan_second = (folder / "plan.json").stat().st_mtime_ns // 1_000_000_000
    require(state["NRestarts"] == "0" and int(state["MainPID"]) > 1 and state["ExecMainPID"] == state["MainPID"]
            and all(re.fullmatch(r"@[1-9][0-9]*", state[key]) and int(state[key][1:]) < plan_second
                    for key in ("ExecMainStartTimestamp", "ActiveEnterTimestamp")), "serving_unit_restarted")
    target = unit_state(new, "LoadState,ActiveState,SubState,MainPID,FragmentPath")
    require(target == dict(LoadState="not-found", ActiveState="inactive", SubState="dead", MainPID="0",
                           FragmentPath=""), "successor_unit_exists")
    staged = host.run(["/usr/bin/systemctl", "list-units", "--all", "--no-legend", "--plain", "--no-pager",
                       "oldtest-simple-stage-*.service"])
    jobs = host.run(["/usr/bin/systemctl", "list-jobs", "--no-legend", "--plain", "--no-pager"]).split()
    require(not staged.strip() and not any(word in (old.encode(), new.encode())
            or word.startswith(b"oldtest-simple-stage-") for word in jobs)
            and not any(Path("/sys/fs/cgroup/system.slice").glob("oldtest-simple-stage-*.service")),
            "storefront_staging_busy")
    route = host.pinned(settings["routes"])["route"](serving_plan(old_identity, spec), "storefront", None, guard)
    require(simple.health("storefront", simple.http_health("storefront", route)), "serving_route_changed")
    guard()
    return "untouched"


def observe(plan, op, expected, guard):
    folder, _ = host.approved(plan, guard)
    if op == "confirm-pre-handover":
        return confirm_pre_handover(plan, folder, expected, guard)
    if op == "prepare-build":
        if local_asset(plan):
            return "done"
        journal = simple.SESSIONS / plan["session"] / "storefront-build-progress.json"
        return "resumable" if journal.exists() else "ready"
    require(op == "switch", "storefront_observation_scope")
    identity, _ = current(host.config(plan))
    if identity == expected:
        return "done"
    require(identity == plan["previous"]["storefront"], "storefront_runtime_changed")
    return "ready"


def staged_http(proc, unit, node):
    # Keep the proven namespace open across the HTTP read. Looking up the PID
    # again in nsenter could select a different process after an early exit.
    fd = os.open(proc / "ns/net", os.O_RDONLY)
    try:
        groups = (proc / "cgroup").read_text().splitlines()
        require(any(line.split(":", 2)[-1] == "/system.slice/" + unit for line in groups)
                and (proc / "exe").samefile(node)
                and not os.path.samestat(os.fstat(fd), Path("/proc/self/ns/net").stat()),
                "staged_listener_not_isolated")
        result = subprocess.run(["/usr/bin/nsenter", "--net=/proc/self/fd/" + str(fd), "--", "/usr/bin/curl",
                                 "--disable", "--noproxy", "*", "--max-time", "2", "--silent", "--output",
                                 "/dev/null", "--write-out", "%{http_code}", "http://127.0.0.1:3279/"],
                                pass_fds=(fd,), capture_output=True, timeout=5)
        return result.returncode == 0 and result.stdout == b"200"
    finally:
        os.close(fd)


def staged_listener(plan, release, spec, guard):
    import secrets

    unit = "oldtest-simple-stage-" + secrets.token_hex(8) + ".service"
    cli = release / "node_modules/next/dist/bin/next"
    argv = [
        "/usr/bin/systemd-run",
        "--quiet",
        "--collect",
        "--service-type=exec",
        "--unit=" + unit,
        "--uid=" + spec["user"],
        "--working-directory=" + str(release),
        "--property=PrivateNetwork=yes",
        "--property=ProtectSystem=strict",
        "--property=PrivateTmp=yes",
        "--property=ProtectHome=yes",
        "--property=NoNewPrivileges=yes",
        "--property=CPUQuota=50%",
        "--property=MemoryMax=384M",
        "--property=RuntimeMaxSec=90",
        "--setenv=NODE_ENV=production",
        "--setenv=NEXT_TELEMETRY_DISABLED=1",
        spec["node"],
        str(cli),
        "start",
        "--hostname",
        "127.0.0.1",
        "--port",
        "3279",
    ]
    guard()
    host.run(argv)
    try:
        for attempt in range(30):
            guard()
            pid = int(host.run(["/usr/bin/systemctl", "show", unit, "-p", "MainPID", "--value"]).strip() or 0)
            if pid > 1 and staged_http(Path("/proc") / str(pid), unit, spec["node"]):
                return
            time.sleep(0.5)
        raise simple.Hold("storefront_staged_listener_timeout")
    finally:
        if host.run(["/usr/bin/systemctl", "show", unit, "-p", "Transient", "--value"]).strip() == b"yes":
            host.run(["/usr/bin/systemctl", "stop", unit])


def verify(plan, target, data, guard):
    folder, go = host.approved(plan, guard)
    spec, release, _ = paths(plan)
    item = local_asset(plan)
    require(target in plan["targets"] and target == "storefront", "storefront_not_selected")
    expected = security_scope(plan, item, go["expires"])
    require(data == expected, "storefront_outside_approved_scope")
    manifest = json.loads(host.checked_file(release / "artifact-manifest.json"))
    node = release_node(spec, item["identity"], manifest)
    staged_listener(plan, release, dict(spec, node=str(node)), guard)
    now = time.time()
    receipt = dict(
        result="PASS",
        binding=expected,
        measured=now,
        expires=min(now + 300, go["expires"]),
        receipt_digest=simple.digest([expected, now]),
    )
    simple.persist(folder / "storefront-health.json", receipt)
    return receipt


def switch_binding(plan, target, identity, guard):
    folder, go = host.approved(plan, guard)
    spec, release, new = paths(plan)
    old, previous, raw = live(spec)
    item = local_asset(plan)
    receipt = json.loads(host.checked_file(folder / "storefront-health.json", True))
    require(
        target == "storefront"
        and target in plan["targets"]
        and old != new
        and item["identity"] == identity
        and receipt["binding"]["plan"] == simple.digest(plan)
        and receipt["binding"]["identity"] == identity
        and time.time() < receipt["expires"] <= go["expires"],
        "storefront_transition_changed",
    )
    manifest = json.loads(host.checked_file(release / "artifact-manifest.json"))
    definitions = Path("/run/systemd/system")
    fallback_manifest = previous / "artifact-manifest.json"
    fallback_identity = ref(fallback_manifest)
    require(fallback_identity == plan["previous"]["storefront"], "previous_storefront_release_changed")
    fallback_record = folder / "storefront-fallback.json"
    fallback = {
        "unit": old,
        "directory": str(previous),
        "identity": fallback_identity,
        "definition": hashlib.sha256(raw).hexdigest(),
    }
    previous_node = release_node(spec, fallback_identity, json.loads(host.checked_file(fallback_manifest)))
    if not fallback_record.exists():
        staged_listener(plan, previous, dict(spec, node=str(previous_node)), guard)
        simple.persist(fallback_record, fallback)
    require(
        json.loads(host.checked_file(fallback_record, True)) == fallback,
        "storefront_recovery_definition_changed",
    )
    simple.trusted(definitions, directory=True)
    # A transient unit ceases to exist when stopped. Preserve the measured definition
    # as a lower-priority runtime unit before attempting the port handover.
    new_node = release_node(spec, identity, manifest)
    template = unit_template(raw, previous, previous_node)
    definition = template.replace(b"BOUND_RELEASE", str(release).encode()).replace(b"BOUND_NODE", str(new_node).encode())
    require(unit_template(definition, release, new_node) == template, "storefront_successor_definition_changed")
    for name, body in ((old, raw), (new, definition)):
        require(UNIT.fullmatch(name), "storefront_unit_invalid")
        path = definitions / name
        guard()
        if path.exists():
            require(host.checked_file(path) == body, "storefront_unit_collision")
        else:
            with path.open("xb") as stream:
                os.fchmod(stream.fileno(), 0o644)
                stream.write(body)
                stream.flush()
                os.fsync(stream.fileno())
    guard()
    host.run(["/usr/bin/systemctl", "daemon-reload"])
    require(
        unit_fields(old)["WorkingDirectory"] == str(previous)
        and unit_fields(new)["WorkingDirectory"] == str(release),
        "storefront_staged_unit_invalid",
    )
    return dict(
        target=target,
        identity=identity,
        plan=simple.digest(plan),
        environment="old-test",
        old_unit=old,
        new_unit=new,
        release_directory=str(release),
        build_id=manifest["build_id"],
        staged_health=True,
        fallback_start_verified=True,
        fallback_directory=str(previous),
    )
